"""
RAGTIME Domain — Port Hexagonal EthicalGuardrailPort (US-IA-09 & TNR-09)
Définit les contrats d'interception anti-hallucination pré-retrieval (domaine vierge)
et post-retrieval (contexte insuffisant / hors-corpus).
"""

import uuid
from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from app.domain.ports.reranker import RerankedChunk
from sqlalchemy.ext.asyncio import AsyncSession


class GuardrailStatus(StrEnum):
    """Statuts normalisés renvoyés par le guardrail éthique souverain."""
    ALLOWED = "allowed"
    NO_DOCUMENTS_INDEXED = "no_documents_indexed"
    NO_CHUNKS_INDEXED = "no_chunks_indexed"
    NO_RELEVANT_CONTEXT = "no_relevant_context"


class GuardrailAction(StrEnum):
    """Actions correctives prescrites à l'interface appelante."""
    PROCEED = "proceed"
    UPLOAD_REQUIRED = "upload_required"
    INDEXING_IN_PROGRESS = "indexing_in_progress"
    REFINE_QUERY = "refine_query"


@dataclass(frozen=True)
class GuardrailDecision:
    """Décision immuable issue de l'évaluation du guardrail éthique."""
    allowed: bool
    status: GuardrailStatus
    action: GuardrailAction
    error_code: str | None = None
    message_user_safe: str | None = None
    documents_count: int = 0
    chunks_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        """Sérialise la décision au format JSON attendu par les contrôleurs REST/SSE."""
        payload: dict[str, Any] = {
            "allowed": self.allowed,
            "status": str(self.status),
            "action": str(self.action),
            "documents_count": self.documents_count,
            "chunks_count": self.chunks_count,
        }
        if self.error_code:
            payload["error_code"] = self.error_code
        if self.message_user_safe:
            payload["message_user_safe"] = self.message_user_safe
        return payload


class EthicalGuardrailPort(ABC):
    """Port abstrait d'interception anti-hallucination (Interceptor / Fail-Safe Default)."""

    @abstractmethod
    def evaluate_counts(self, doc_count: int, chunk_count: int = 0) -> GuardrailDecision:
        """Évalue purement la maturité d'un domaine à partir de ses compteurs documentaires."""
        raise NotImplementedError

    @abstractmethod
    async def check_domain_readiness(
        self,
        session: AsyncSession,
        tenant_id: uuid.UUID,
    ) -> GuardrailDecision:
        """Vérifie sous isolation RLS PostgreSQL que le domaine possède des documents indexés."""
        raise NotImplementedError

    @abstractmethod
    def check_grounded_context(
        self,
        chunks: Sequence[RerankedChunk | dict[str, Any]],
        min_cosine_score: float = 0.0,
    ) -> GuardrailDecision:
        """Vérifie après le retrieval/reranking qu'un contexte exploitable ancre la génération."""
        raise NotImplementedError
