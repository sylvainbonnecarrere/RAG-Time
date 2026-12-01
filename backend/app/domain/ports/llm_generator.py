"""
RAGTIME Domain — Port de Génération LLM en Streaming & Confinement Grounded (US-BACK-09 & US-IA-07)
Définit l'abstraction pour l'inférence locale souveraine, la construction de prompts ancrés,
le filtrage temps réel sans pensée simulée (TNR-10) et le verrouillage zéro appel externe.
"""

import ipaddress
from abc import ABC, abstractmethod
from collections.abc import AsyncGenerator, Sequence
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

from app.domain.ports.reranker import RerankedChunk

_ALLOWED_LOCAL_SUFFIXES = (".local", ".internal", ".lan", ".svc", ".cluster.local")
_ALLOWED_LOCAL_HOSTS = {"localhost", "ollama", "vllm", "host.docker.internal"}


def validate_sovereign_llm_url(base_url: str) -> str:
    """
    Garantit l'invariant bloquant 'Zéro Appel Externe' :
    Autorise uniquement les adresses locales (localhost/loopback), IP privées (RFC 1918),
    ou noms de services Docker/Kubernetes internes sans accès vers des API cloud externes.
    """
    cleaned = base_url.strip().rstrip("/")
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError(
            f"Violation Souveraineté RAGTIME : URL LLM invalide '{base_url}' (schéma http/https local requis)."
        )

    host = parsed.hostname.lower()

    if host in _ALLOWED_LOCAL_HOSTS or host.startswith("mock-") or host.endswith(_ALLOWED_LOCAL_SUFFIXES):
        return cleaned

    try:
        ip = ipaddress.ip_address(host)
        if ip.is_loopback or ip.is_private or ip.is_link_local:
            return cleaned
        raise ValueError(
            f"Violation Souveraineté RAGTIME : appel LLM externe interdit vers IP publique '{host}'."
        )
    except ValueError as exc:
        if "Violation Souveraineté" in str(exc):
            raise
        # Nom DNS non-IP : autorisé uniquement s'il s'agit d'un service interne mono-label (sans point)
        if "." not in host:
            return cleaned
        raise ValueError(
            f"Violation Souveraineté RAGTIME : appel LLM externe interdit vers le domaine cloud '{host}'."
        ) from exc


class ThinkingTagStreamFilter:
    """
    Machine à états finis (FSM) en streaming temps réel pour l'invariant TNR-10 (Zéro Pensée Simulée).
    Intercepte et purge les blocs <think>...</think> et <thought>...</thought> (insensibles à la casse),
    même lorsqu'ils sont découpés arbitrairement sur plusieurs deltas successifs, tout en préservant
    les comparaisons mathématiques légitimes (ex: p < 0.05).
    """

    _OPEN_TAGS = ("<think>", "<thought>")
    _CLOSE_TAGS = ("</think>", "</thought>")

    def __init__(self) -> None:
        self._buffer: str = ""
        self._in_thinking: bool = False
        self.thinking_chars_stripped: int = 0

    def _longest_tag_prefix_len(self, text: str, tags: tuple[str, ...]) -> int:
        """Retourne la longueur du plus long suffixe de text formant un préfixe d'une balise."""
        last_lt = text.rfind("<")
        if last_lt == -1:
            return 0
        tail = text[last_lt:].lower()
        if any(tag.startswith(tail) for tag in tags):
            return len(tail)
        return 0

    def process_chunk(self, chunk: str) -> str:
        """Traite un fragment entrant et retourne immédiatement la partie visible assainie."""
        if not chunk:
            return ""

        self._buffer += chunk
        output_parts: list[str] = []

        while self._buffer:
            lowered = self._buffer.lower()
            if self._in_thinking:
                earliest_idx = -1
                earliest_len = 0
                for close_tag in self._CLOSE_TAGS:
                    idx = lowered.find(close_tag)
                    if idx != -1 and (earliest_idx == -1 or idx < earliest_idx):
                        earliest_idx = idx
                        earliest_len = len(close_tag)

                if earliest_idx != -1:
                    self.thinking_chars_stripped += earliest_idx
                    self._buffer = self._buffer[earliest_idx + earliest_len :]
                    self._in_thinking = False
                    continue

                keep_len = self._longest_tag_prefix_len(self._buffer, self._CLOSE_TAGS)
                discard_len = len(self._buffer) - keep_len
                self.thinking_chars_stripped += discard_len
                self._buffer = self._buffer[discard_len:]
                break

            earliest_idx = -1
            earliest_len = 0
            for open_tag in self._OPEN_TAGS:
                idx = lowered.find(open_tag)
                if idx != -1 and (earliest_idx == -1 or idx < earliest_idx):
                    earliest_idx = idx
                    earliest_len = len(open_tag)

            if earliest_idx != -1:
                if earliest_idx > 0:
                    output_parts.append(self._buffer[:earliest_idx])
                self._buffer = self._buffer[earliest_idx + earliest_len :]
                self._in_thinking = True
                continue

            keep_len = self._longest_tag_prefix_len(self._buffer, self._OPEN_TAGS)
            emit_len = len(self._buffer) - keep_len
            if emit_len > 0:
                output_parts.append(self._buffer[:emit_len])
            self._buffer = self._buffer[emit_len:]
            break

        return "".join(output_parts)

    def flush(self) -> str:
        """Vide le tampon restant en fin de flux."""
        if self._in_thinking:
            self.thinking_chars_stripped += len(self._buffer)
            self._buffer = ""
            self._in_thinking = False
            return ""
        remaining = self._buffer
        self._buffer = ""
        return remaining


class GroundedPromptBuilder:
    """
    Constructeur déterministe de prompts strictement ancrés (Template Method / Builder Pattern).
    Compose les instructions métier du tenant avec les règles bloquantes RAGTIME.
    """

    DEFAULT_SYSTEM_DIRECTIVE = (
        "Tu es l'assistant IA souverain RAGTIME. Respecte impérativement ces règles :\n"
        "1. Appuie-toi EXCLUSIVEMENT sur les extraits documentaires certifiés fournis dans le contexte.\n"
        "2. Cite systématiquement chaque fait avec la nomenclature exacte [Document, p.X] issue des sources.\n"
        "3. Si l'information demandée ne figure pas explicitement dans le contexte fourni, déclare-le "
        "clairement sans jamais extrapoler ni inventer de faits.\n"
        "4. N'émets aucune balise interne (<think>, <thought>) ni aucune chaîne de pensée simulée."
    )

    def build_system_prompt(self, tenant_system_prompt: str | None = None) -> str:
        """Compose l'instruction système du domaine et les directives strictes de factualité."""
        custom = tenant_system_prompt.strip() if tenant_system_prompt else ""
        if custom:
            return f"{custom}\n\n{self.DEFAULT_SYSTEM_DIRECTIVE}"
        return self.DEFAULT_SYSTEM_DIRECTIVE

    def build_grounded_prompt(
        self,
        query: str,
        chunks: Sequence[RerankedChunk | dict[str, Any]],
    ) -> str:
        """Construit le prompt utilisateur enrichi avec les sources certifiées et leurs labels."""
        clean_query = query.strip()
        if not chunks:
            return (
                "Contexte documentaire certifié : [AUCUN EXTRAIT PERTINENT TROUVÉ]\n\n"
                f"Question de l'utilisateur : {clean_query}"
            )

        context_blocks: list[str] = []
        for chunk in chunks:
            if isinstance(chunk, RerankedChunk):
                label = chunk.citation_label or f"[{chunk.document_name}, p.{chunk.page_number or 1}]"
                content = chunk.content.strip()
            else:
                doc_name = str(chunk.get("document_name", "Document"))
                page = chunk.get("page_number") or 1
                label = str(chunk.get("citation_label") or f"[{doc_name}, p.{page}]")
                content = str(chunk.get("content", "")).strip()
            context_blocks.append(f"Source {label}:\n{content}")

        rag_context = "\n\n---\n\n".join(context_blocks)
        return f"Contexte documentaire certifié :\n{rag_context}\n\nQuestion de l'utilisateur : {clean_query}"

    def estimate_tokens(self, text: str) -> int:
        """Estimation conservatrice du nombre de tokens (ratio ~1.3 tokens/mot)."""
        words = len(text.split())
        return max(1, round(words * 1.3)) if words > 0 else 0


@dataclass
class LLMGenerationMetrics:
    """Métriques MLOps réelles mesurées au cours de la génération du modèle (TNR-10)."""
    ttft_ms: float
    total_duration_ms: float
    tokens_generated: int
    tokens_per_second: float
    model: str = "llama3.2:3b"
    is_fallback: bool = False
    thinking_chars_stripped: int = 0


class LLMGeneratorPort(ABC):
    """Port abstrait de génération LLM en streaming."""

    @abstractmethod
    async def generate_stream(
        self,
        prompt: str,
        system_prompt: str | None = None,
        model: str = "llama3.2:3b",
        temperature: float = 0.2,
    ) -> AsyncGenerator[str, None]:
        """Génère un flux asynchrone de tokens textuels."""
        raise NotImplementedError

    @abstractmethod
    def get_last_metrics(self) -> LLMGenerationMetrics | None:
        """Retourne les métriques de la dernière génération complétée."""
        raise NotImplementedError
