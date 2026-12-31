"""
RAGTIME Tests — Suite de Tests TDD du Guardrail Éthique Anti-Hallucination (US-IA-09 & TNR-09)
Vérifie avant implémentation :
1. Contrôle pur pré-retrieval : doc_count == 0 -> {"status": "no_documents_indexed", "action": "upload_required"}
2. Blocage sous PostgreSQL + RLS : un tenant A vierge reste bloqué même si un tenant B possède des documents (TNR-02 + TNR-09)
3. Blocage post-retrieval (contexte vide / hors-corpus) empêchant toute hallucination sans appeler le LLM
4. Espion sur ChatStreamService : 0 appel LLM et 0 appel embedding sur domaine vierge, avec SSE message.failed (ERR_EMPTY_DOMAIN)
"""

import uuid

import pytest
from app.core.database import async_session_factory, reset_tenant_context, set_tenant_context
from app.domain.ports.guardrail import GuardrailAction, GuardrailStatus
from app.domain.ports.reranker import RerankedChunk
from app.infrastructure.rag.ethical_guardrail import SovereignEthicalGuardrailAdapter
from app.infrastructure.rag.ollama_llm import OllamaLLMStreamingAdapter
from app.main import app
from httpx import ASGITransport
from tests.auth_utils import authenticated_client, select_tenant


def test_guardrail_pure_empty_domain_contract() -> None:
    """
    TNR-09 : Vérifie que le guardrail retourne le contrat explicite
    {"status": "no_documents_indexed", "action": "upload_required"} dès que doc_count == 0.
    """
    guardrail = SovereignEthicalGuardrailAdapter()

    decision = guardrail.evaluate_counts(doc_count=0, chunk_count=0)
    assert decision.allowed is False
    assert decision.status == GuardrailStatus.NO_DOCUMENTS_INDEXED
    assert decision.action == GuardrailAction.UPLOAD_REQUIRED
    assert decision.error_code == "ERR_EMPTY_DOMAIN"

    payload = decision.to_dict()
    assert payload["status"] == "no_documents_indexed"
    assert payload["action"] == "upload_required"
    assert payload["allowed"] is False


def test_guardrail_allows_populated_domain_and_guards_empty_context() -> None:
    """
    US-IA-09 : Vérifie :
    - Domaine alimenté (doc_count >= 1, chunk_count >= 1) autorisé au pré-retrieval
    - Domaine avec documents non encore vectorisés (chunk_count == 0) intercepté
    - Garde post-retrieval bloquant la génération si aucun chunk pertinent n'est trouvé
    """
    guardrail = SovereignEthicalGuardrailAdapter(require_indexed_chunks=True)

    # 1. Domaine avec documents mais 0 chunk indexé -> bloqué
    pending_decision = guardrail.evaluate_counts(doc_count=2, chunk_count=0)
    assert pending_decision.allowed is False
    assert pending_decision.status == GuardrailStatus.NO_CHUNKS_INDEXED
    assert pending_decision.action == GuardrailAction.INDEXING_IN_PROGRESS

    # 2. Domaine pleinement indexé -> autorisé
    ready_decision = guardrail.evaluate_counts(doc_count=2, chunk_count=12)
    assert ready_decision.allowed is True
    assert ready_decision.status == GuardrailStatus.ALLOWED
    assert ready_decision.action == GuardrailAction.PROCEED

    # 3. Garde post-retrieval sur contexte vide
    empty_ctx = guardrail.check_grounded_context(chunks=[], min_cosine_score=0.5)
    assert empty_ctx.allowed is False
    assert empty_ctx.status == GuardrailStatus.NO_RELEVANT_CONTEXT
    assert empty_ctx.action == GuardrailAction.REFINE_QUERY

    # 4. Garde post-retrieval avec chunk certifié au-dessus du seuil
    valid_chunk = RerankedChunk(
        id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        version_id=uuid.uuid4(),
        chunk_index=0,
        content="Extrait certifié conforme.",
        document_name="Audit.pdf",
        page_number=2,
        cosine_score=0.84,
        rerank_score=0.88,
        delta_top1=0.0,
        thermal_status="cyan",
        citation_label="[Audit.pdf, p.2]",
    )
    ok_ctx = guardrail.check_grounded_context(chunks=[valid_chunk], min_cosine_score=0.5)
    assert ok_ctx.allowed is True
    assert ok_ctx.status == GuardrailStatus.ALLOWED


@pytest.mark.asyncio
async def test_guardrail_rls_isolation_between_tenants_tnr_02_tnr_09() -> None:
    """
    TNR-02 + TNR-09 : Vérifie sous PostgreSQL + RLS qu'un Tenant A vierge
    reste strictement bloqué même si un Tenant B voisin possède des documents indexés.
    """
    from tests.test_sse_stream import index_test_document_and_chunk

    transport = ASGITransport(app=app)
    async with authenticated_client(transport) as client:
        res_a = await client.post(
            "/api/v1/tenants",
            json={
                "name": "Tenant A Vierge",
                "slug": f"guard-a-{uuid.uuid4().hex[:6]}",
                "system_prompt": "Assistant A",
            },
        )
        res_b = await client.post(
            "/api/v1/tenants",
            json={
                "name": "Tenant B Alimenté",
                "slug": f"guard-b-{uuid.uuid4().hex[:6]}",
                "system_prompt": "Assistant B",
            },
        )
        assert res_a.status_code == 201 and res_b.status_code == 201
        tenant_a = uuid.UUID(res_a.json()["id"])
        tenant_b = uuid.UUID(res_b.json()["id"])

        await index_test_document_and_chunk(tenant_b, "Document confidentiel Tenant B.")

        guardrail = SovereignEthicalGuardrailAdapter()

        # Tenant B prêt
        async with async_session_factory() as sess_b:
            await set_tenant_context(sess_b, tenant_b)
            try:
                dec_b = await guardrail.check_domain_readiness(sess_b, tenant_b)
                assert dec_b.allowed is True
                assert dec_b.documents_count >= 1
                assert dec_b.chunks_count >= 1
            finally:
                await reset_tenant_context(sess_b)

        # Tenant A bloqué malgré les données de B
        async with async_session_factory() as sess_a:
            await set_tenant_context(sess_a, tenant_a)
            try:
                dec_a = await guardrail.check_domain_readiness(sess_a, tenant_a)
                assert dec_a.allowed is False
                assert dec_a.status == GuardrailStatus.NO_DOCUMENTS_INDEXED
                assert dec_a.action == GuardrailAction.UPLOAD_REQUIRED
                assert dec_a.documents_count == 0
            finally:
                await reset_tenant_context(sess_a)


@pytest.mark.asyncio
async def test_sse_empty_domain_never_calls_llm_and_returns_guardrail_status() -> None:
    """
    US-IA-09 & TNR-09 : Vérifie via un LLM espion que /api/v1/chat/stream sur un domaine
    vierge n'invoque JAMAIS generate_stream() et émet message.failed avec status/action explicites.
    """
    from app.api.v1.endpoints import chat as chat_ep
    from app.services.chat_stream_service import ChatStreamService

    llm_calls: list[str] = []

    class SpyLLM(OllamaLLMStreamingAdapter):
        async def generate_stream(
            self,
            prompt: str,
            system_prompt: str | None = None,
            model: str = "llama3.2:3b",
            temperature: float = 0.2,
        ):
            llm_calls.append(prompt)
            yield "NE DOIT JAMAIS ÊTRE APPELÉ"

    original_service = chat_ep.chat_service
    chat_ep.chat_service = ChatStreamService(llm_generator=SpyLLM(base_url="http://localhost:11434"))

    try:
        transport = ASGITransport(app=app)
        async with authenticated_client(transport) as client:
            t_res = await client.post(
                "/api/v1/tenants",
                json={
                    "name": "Domaine Vide Guardrail",
                    "slug": f"empty-sse-{uuid.uuid4().hex[:6]}",
                    "system_prompt": "Assistant test",
                },
            )
            assert t_res.status_code == 201
            tenant_id = t_res.json()["id"]
            await select_tenant(client, tenant_id)

            res = await client.post(
                "/api/v1/chat/stream",
                json={"query": "Quelle est la politique secrète ?", "tenant_id": tenant_id},
            )
            assert res.status_code == 200

            # Aucune invocation LLM tolérée !
            assert llm_calls == []

            # Vérification du payload SSE message.failed
            from tests.test_sse_stream import parse_sse_events
            events = parse_sse_events(res.text)
            failed_evt = next(e for e in events if e["event"] == "message.failed")
            assert failed_evt["data"]["error_code"] == "ERR_EMPTY_DOMAIN"
            assert failed_evt["data"]["status"] == "no_documents_indexed"
            assert failed_evt["data"]["action"] == "upload_required"
    finally:
        chat_ep.chat_service = original_service


@pytest.mark.asyncio
async def test_sse_populated_domain_with_zero_grounded_chunks_abstains_without_llm() -> None:
    """
    US-IA-09 : Vérifie que même sur un domaine alimenté, si le retrieval ne trouve
    aucun chunk pertinent au-dessus du seuil, le guardrail post-retrieval bloque
    l'appel au LLM et délivre une abstention factuelle déterministe.
    """
    from app.api.v1.endpoints import chat as chat_ep
    from app.services.chat_stream_service import ChatStreamService
    from tests.test_sse_stream import index_test_document_and_chunk, parse_sse_events

    llm_calls: list[str] = []

    class SpyLLM(OllamaLLMStreamingAdapter):
        async def generate_stream(
            self,
            prompt: str,
            system_prompt: str | None = None,
            model: str = "llama3.2:3b",
            temperature: float = 0.2,
        ):
            llm_calls.append(prompt)
            yield "NE DOIT PAS HALLUCINER"

    class EmptyRetriever:
        async def search_hybrid(self, **kwargs):
            return []

    spy_service = ChatStreamService(llm_generator=SpyLLM(base_url="http://localhost:11434"))
    spy_service._hybrid_retriever = EmptyRetriever()  # type: ignore[assignment]

    original_service = chat_ep.chat_service
    chat_ep.chat_service = spy_service

    try:
        transport = ASGITransport(app=app)
        async with authenticated_client(transport) as client:
            t_res = await client.post(
                "/api/v1/tenants",
                json={
                    "name": "Domaine Hors Sujet",
                    "slug": f"empty-ctx-{uuid.uuid4().hex[:6]}",
                    "system_prompt": "Assistant strict",
                },
            )
            assert t_res.status_code == 201
            tenant_id = t_res.json()["id"]
            await select_tenant(client, tenant_id)

            await index_test_document_and_chunk(uuid.UUID(tenant_id), "Contenu finance interne.")

            res = await client.post(
                "/api/v1/chat/stream",
                json={"query": "Recette de cuisine totalement hors sujet", "tenant_id": tenant_id},
            )
            assert res.status_code == 200
            assert llm_calls == []

            events = parse_sse_events(res.text)
            deltas = [e["data"]["text_delta"] for e in events if e["event"] == "generation.delta"]
            full_text = "".join(deltas)
            assert "Aucun extrait documentaire pertinent" in full_text
            assert any(e["event"] == "message.completed" for e in events)
    finally:
        chat_ep.chat_service = original_service
