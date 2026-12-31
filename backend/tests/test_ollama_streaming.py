"""
RAGTIME Tests — Suite de Tests TDD du Connecteur LLM Local Ollama (US-IA-07 & TNR-10)
Vérifie avant implémentation :
1. GroundedPromptBuilder : injection du system_prompt métier du tenant + confinement strict aux sources [Document, p.X]
2. ThinkingTagStreamFilter : neutralisation en streaming des balises de pensée simulée (<think>, <thought>) même fragmentées
3. Garde de souveraineté URL : rejet formel de tout appel vers des API cloud externes
4. Streaming Ollama réel (via httpx.MockTransport) avec calcul TTFT, eval_count/tokens_per_sec et mise à jour Prometheus
5. Fallback déterministe sans GPU citant les sources réelles [Document, p.X] sans pensée simulée
6. Raccordement bout-en-bout du Tenant.system_prompt dans ChatStreamService
"""

import json
import uuid

import httpx
import pytest
from app.core.metrics import TOKENS_PER_SECOND_GAUGE, TTFT_HISTOGRAM
from app.domain.ports.llm_generator import (
    GroundedPromptBuilder,
    ThinkingTagStreamFilter,
    validate_sovereign_llm_url,
)
from app.domain.ports.reranker import RerankedChunk
from app.infrastructure.rag.ollama_llm import OllamaLLMStreamingAdapter
from app.main import app
from httpx import ASGITransport
from tests.auth_utils import authenticated_client, select_tenant


def test_grounded_prompt_builder_injects_tenant_prompt_and_citations():
    """
    US-IA-07 : Vérifie que GroundedPromptBuilder compose le system_prompt du tenant
    avec les garde-fous anti-hallucination et formate les sources [Document, p.X].
    """
    builder = GroundedPromptBuilder()
    sys_prompt = builder.build_system_prompt(
        tenant_system_prompt="Tu es l'auditeur prudentiel Bâle III de la banque."
    )

    assert "auditeur prudentiel Bâle III" in sys_prompt
    assert "exclusivement" in sys_prompt.lower() or "uniquement" in sys_prompt.lower()
    assert "[Document, p.X]" in sys_prompt
    assert "<think>" in sys_prompt or "pensée" in sys_prompt.lower()

    chunks = [
        RerankedChunk(
            id=uuid.uuid4(),
            document_id=uuid.uuid4(),
            version_id=uuid.uuid4(),
            chunk_index=0,
            content="Le ratio CET1 s'établit à 14,8 % au 31 décembre 2025.",
            document_name="Rapport_Bale3.pdf",
            page_number=14,
            cosine_score=0.91,
            rerank_score=0.94,
            delta_top1=0.0,
            thermal_status="emerald",
            citation_label="[Rapport_Bale3.pdf, p.14]",
        )
    ]

    user_prompt = builder.build_grounded_prompt(
        query="Quel est le ratio CET1 ?",
        chunks=chunks,
    )
    assert "[Rapport_Bale3.pdf, p.14]" in user_prompt
    assert "14,8 %" in user_prompt
    assert "Quel est le ratio CET1 ?" in user_prompt
    assert builder.estimate_tokens(user_prompt) > 0


def test_thinking_tag_stream_filter_strips_fragmented_cot_tnr_10():
    """
    TNR-10 : Vérifie que le filtre FSM en streaming supprime intégralement les balises
    <think>...</think> et <thought>...</thought> même découpées entre plusieurs tokens,
    tout en préservant les comparaisons mathématiques légitimes (ex: p < 0.05).
    """
    stream_filter = ThinkingTagStreamFilter()
    fragmented_tokens = [
        "<thi",
        "nk>Je dois réfléchir",
        " silencieusement...</th",
        "ink>",
        "Voici ",
        "la règle ",
        "(p < 0.05) ",
        "<THOUGHT>fausse piste interne</thought>",
        "certifiée.",
    ]

    visible_parts = [stream_filter.process_chunk(tok) for tok in fragmented_tokens]
    visible_parts.append(stream_filter.flush())
    final_output = "".join(visible_parts)

    assert "<think>" not in final_output.lower()
    assert "<thought>" not in final_output.lower()
    assert "réfléchir silencieusement" not in final_output
    assert "fausse piste interne" not in final_output
    assert final_output == "Voici la règle (p < 0.05) certifiée."
    assert stream_filter.thinking_chars_stripped > 0


def test_validate_sovereign_llm_url_blocks_external_cloud():
    """
    Invariant Souveraineté : Accepte uniquement les hôtes locaux/privés,
    rejette formellement tout endpoint LLM cloud externe.
    """
    assert validate_sovereign_llm_url("http://localhost:11434") == "http://localhost:11434"
    assert validate_sovereign_llm_url("http://127.0.0.1:11434/") == "http://127.0.0.1:11434"
    assert validate_sovereign_llm_url("http://ollama:11434") == "http://ollama:11434"
    assert validate_sovereign_llm_url("http://192.168.10.25:11434") == "http://192.168.10.25:11434"

    forbidden_urls = [
        "https://api.openai.com/v1",
        "https://api.anthropic.com/v1",
        "https://api-inference.huggingface.co/models",
        "https://generativelanguage.googleapis.com",
    ]
    for url in forbidden_urls:
        with pytest.raises(ValueError, match="Souveraineté"):
            validate_sovereign_llm_url(url)

    with pytest.raises(ValueError, match="Souveraineté"):
        OllamaLLMStreamingAdapter(base_url="https://api.openai.com")


@pytest.mark.asyncio
async def test_ollama_streaming_real_ndjson_metrics_and_prometheus() -> None:
    """
    US-IA-07 & TNR-10 : Valide le streaming NDJSON depuis Ollama via MockTransport,
    la suppression en direct des balises <think>, le calcul des métriques TTFT/eval_count,
    et l'alimentation des jauges Prometheus.
    """
    captured_requests: list[dict] = []

    def mock_handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/generate"
        payload = json.loads(request.content.decode("utf-8"))
        captured_requests.append(payload)

        ndjson_lines = [
            json.dumps({"response": "<think>raisonnement interne</think>", "done": False}),
            json.dumps({"response": "Le ratio ", "done": False}),
            json.dumps({"response": "CET1 est ", "done": False}),
            json.dumps({"response": "de 14,8 % [Rapport_Bale3.pdf, p.14].", "done": False}),
            json.dumps({
                "response": "",
                "done": True,
                "eval_count": 12,
                "eval_duration": 240_000_000,  # 240 ms -> 50.0 tok/s
                "prompt_eval_count": 48,
            }),
        ]
        body = ("\n".join(ndjson_lines) + "\n").encode("utf-8")
        return httpx.Response(status_code=200, content=body)

    transport = httpx.MockTransport(mock_handler)
    adapter = OllamaLLMStreamingAdapter(
        base_url="http://localhost:11434",
        default_model="llama3.2:3b",
        transport=transport,
    )

    tokens: list[str] = []
    async for tok in adapter.generate_stream(
        prompt="Source [Rapport_Bale3.pdf, p.14]: CET1 = 14,8 %\nQuestion: CET1 ?",
        system_prompt="Assistant bancaire souverain",
        model="llama3.2:3b",
        temperature=0.1,
    ):
        tokens.append(tok)

    full_text = "".join(tokens)
    assert "<think>" not in full_text
    assert "raisonnement interne" not in full_text
    assert full_text == "Le ratio CET1 est de 14,8 % [Rapport_Bale3.pdf, p.14]."

    # Vérification du payload envoyé à Ollama
    assert len(captured_requests) == 1
    assert captured_requests[0]["model"] == "llama3.2:3b"
    assert captured_requests[0]["stream"] is True
    assert captured_requests[0]["system"] == "Assistant bancaire souverain"

    # Vérification des métriques instrumentées (TNR-10)
    metrics = adapter.get_last_metrics()
    assert metrics is not None
    assert metrics.is_fallback is False
    assert metrics.ttft_ms > 0
    assert metrics.tokens_generated == 12
    assert metrics.tokens_per_second == 50.0
    assert metrics.thinking_chars_stripped > 0

    # Vérification Prometheus
    assert TOKENS_PER_SECOND_GAUGE._value.get() == 50.0
    assert TTFT_HISTOGRAM._sum.get() > 0


@pytest.mark.asyncio
async def test_ollama_fallback_deterministic_grounded_citations() -> None:
    """
    US-IA-07 : Vérifie que lorsque Ollama est injoignable, le fallback déterministe
    ancre sa synthèse sur les citations [Document, p.X] du prompt sans aucune pensée simulée.
    """
    def failing_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Ollama daemon offline in CI", request=request)

    adapter = OllamaLLMStreamingAdapter(
        base_url="http://localhost:11434",
        transport=httpx.MockTransport(failing_handler),
    )

    prompt = (
        "Contexte documentaire certifié :\n"
        "Source [Doctrine_SecOps.pdf, p.9]:\n"
        "Les clés Argon2id doivent respecter RFC 9106.\n\n"
        "Question de l'utilisateur : Quelles exigences s'appliquent à Argon2id ?"
    )

    tokens = [tok async for tok in adapter.generate_stream(prompt=prompt)]
    text = "".join(tokens)

    assert "[Doctrine_SecOps.pdf, p.9]" in text
    assert "<think>" not in text
    metrics = adapter.get_last_metrics()
    assert metrics is not None
    assert metrics.is_fallback is True
    assert metrics.tokens_generated > 0
    assert metrics.tokens_per_second > 0


@pytest.mark.asyncio
async def test_chat_stream_service_injects_tenant_system_prompt() -> None:
    """
    US-IA-07 : Vérifie que ChatStreamService charge le Tenant.system_prompt
    depuis PostgreSQL et le transmet effectivement au générateur LLM.
    """
    from app.api.v1.endpoints import chat as chat_ep
    from app.services.chat_stream_service import ChatStreamService

    custom_tenant_prompt = "CONSIGNE_METIER_TENANT_ALPHA_STRICT"
    captured_sys_prompts: list[str | None] = []

    class SpyLLM(OllamaLLMStreamingAdapter):
        async def generate_stream(
            self,
            prompt: str,
            system_prompt: str | None = None,
            model: str = "llama3.2:3b",
            temperature: float = 0.2,
        ):
            captured_sys_prompts.append(system_prompt)
            async for t in super()._fallback_deterministic_stream(prompt=prompt):
                yield t

    spy_llm = SpyLLM(base_url="http://localhost:11434")

    # Rebrancher le singleton utilisé par le router chat
    original_service = chat_ep.chat_service
    chat_ep.chat_service = ChatStreamService(llm_generator=spy_llm)

    try:
        transport = ASGITransport(app=app)
        async with authenticated_client(transport) as client:
            slug = f"tenant-sys-{uuid.uuid4().hex[:6]}"
            t_res = await client.post(
                "/api/v1/tenants",
                json={
                    "name": "Domaine Prompt Métier",
                    "slug": slug,
                    "category": "finance",
                    "system_prompt": custom_tenant_prompt,
                    "is_active": True,
                },
            )
            assert t_res.status_code == 201
            tenant_id = t_res.json()["id"]
            await select_tenant(client, tenant_id)

            # Indexer 1 document pour franchir TNR-09
            from tests.test_sse_stream import index_test_document_and_chunk
            await index_test_document_and_chunk(
                uuid.UUID(tenant_id),
                "Le plafond réglementaire est fixé à 10,5 %.",
                "Reglement_2026.pdf",
            )

            res = await client.post(
                "/api/v1/chat/stream",
                json={"query": "Quel est le plafond ?", "tenant_id": tenant_id},
            )
            assert res.status_code == 200
            assert len(captured_sys_prompts) == 1
            assert captured_sys_prompts[0] is not None
            assert custom_tenant_prompt in captured_sys_prompts[0]
    finally:
        chat_ep.chat_service = original_service
