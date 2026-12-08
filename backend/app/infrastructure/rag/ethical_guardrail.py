"""
RAGTIME Infrastructure — Adaptateur Guardrail Éthique Anti-Hallucination (US-IA-09 & TNR-09)
Intercepte toute tentative de requête sur un domaine vierge (doc_count == 0)
ou dépourvu de fragments vectorisés avant même de solliciter l'embedding ou le LLM,
ainsi que les contextes post-retrieval vides afin de garantir zéro hallucination hors-sol.
"""

import logging
import uuid
from collections.abc import Sequence
from typing import Any

from app.domain.ports.guardrail import (
    EthicalGuardrailPort,
    GuardrailAction,
    GuardrailDecision,
    GuardrailStatus,
)
from app.domain.ports.reranker import RerankedChunk
from app.models.chunks import DocumentChunk
from app.models.documents import Document
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


class SovereignEthicalGuardrailAdapter(EthicalGuardrailPort):
    """
    Adaptateur d'interception éthique souverain :
    - Barrière 1 (Pré-Retrieval / TNR-09) : bloque formellement si doc_count == 0
      (ou chunk_count == 0 si require_indexed_chunks=True).
    - Barrière 2 (Post-Retrieval) : interdit l'invocation du LLM si 0 fragment pertinent
      ne franchit les seuils de pertinence, délivrant une abstention déterministe.
    """

    def __init__(self, require_indexed_chunks: bool = True) -> None:
        self._require_indexed_chunks = require_indexed_chunks

    def evaluate_counts(self, doc_count: int, chunk_count: int = 0) -> GuardrailDecision:
        if doc_count <= 0:
            return GuardrailDecision(
                allowed=False,
                status=GuardrailStatus.NO_DOCUMENTS_INDEXED,
                action=GuardrailAction.UPLOAD_REQUIRED,
                error_code="ERR_EMPTY_DOMAIN",
                message_user_safe=(
                    "Ce domaine ne contient aucun document indexé. Conformément à la politique "
                    "éthique souveraine RAGTIME, l'inférence est bloquée pour prévenir toute hallucination (TNR-09)."
                ),
                documents_count=max(0, doc_count),
                chunks_count=max(0, chunk_count),
            )

        if self._require_indexed_chunks and chunk_count <= 0:
            return GuardrailDecision(
                allowed=False,
                status=GuardrailStatus.NO_CHUNKS_INDEXED,
                action=GuardrailAction.INDEXING_IN_PROGRESS,
                error_code="ERR_NO_INDEXED_CHUNKS",
                message_user_safe=(
                    "Les documents de ce domaine sont en cours d'indexation vectorielle (0 fragment disponible). "
                    "Veuillez patienter quelques instants avant d'interroger l'assistant."
                ),
                documents_count=doc_count,
                chunks_count=0,
            )

        return GuardrailDecision(
            allowed=True,
            status=GuardrailStatus.ALLOWED,
            action=GuardrailAction.PROCEED,
            documents_count=doc_count,
            chunks_count=chunk_count,
        )

    async def check_domain_readiness(
        self,
        session: AsyncSession,
        tenant_id: uuid.UUID,
    ) -> GuardrailDecision:
        """
        Interroge PostgreSQL sous session RLS active (app.current_tenant_id)
        pour dénombrer de façon isolée les documents et chunks du tenant.
        """
        doc_stmt = select(func.count(Document.id)).where(Document.tenant_id == tenant_id)
        doc_count = (await session.execute(doc_stmt)).scalar_one_or_none() or 0

        if doc_count == 0:
            logger.warning(
                "Garde Éthique TNR-09 activé : blocage immédiat sur tenant vierge %s (0 document).",
                tenant_id,
            )
            return self.evaluate_counts(doc_count=0, chunk_count=0)

        chunk_stmt = select(func.count(DocumentChunk.id)).where(DocumentChunk.tenant_id == tenant_id)
        chunk_count = (await session.execute(chunk_stmt)).scalar_one_or_none() or 0
        decision = self.evaluate_counts(doc_count=doc_count, chunk_count=chunk_count)
        if not decision.allowed:
            logger.warning(
                "Garde Éthique activé sur tenant %s : %s (%s documents, %s chunks).",
                tenant_id,
                decision.status,
                doc_count,
                chunk_count,
            )
        return decision

    def check_grounded_context(
        self,
        chunks: Sequence[RerankedChunk | dict[str, Any]],
        min_cosine_score: float = 0.0,
    ) -> GuardrailDecision:
        """
        Vérifie après la phase de recherche/re-ranking qu'au moins un fragment certifié
        est exploitable pour ancrer la réponse sans hallucination.
        """
        if not chunks:
            return GuardrailDecision(
                allowed=False,
                status=GuardrailStatus.NO_RELEVANT_CONTEXT,
                action=GuardrailAction.REFINE_QUERY,
                error_code="ERR_NO_RELEVANT_CONTEXT",
                message_user_safe=(
                    "Aucun extrait documentaire pertinent du domaine n'a été trouvé pour répondre "
                    "avec certitude à cette question. Conformément au garde-fou anti-hallucination, "
                    "aucune réponse non sourcée n'a été générée."
                ),
            )

        if min_cosine_score > 0.0:
            has_grounded = False
            for c in chunks:
                score = c.cosine_score if isinstance(c, RerankedChunk) else float(c.get("cosine_score", 0.0))
                if score >= min_cosine_score:
                    has_grounded = True
                    break
            if not has_grounded:
                return GuardrailDecision(
                    allowed=False,
                    status=GuardrailStatus.NO_RELEVANT_CONTEXT,
                    action=GuardrailAction.REFINE_QUERY,
                    error_code="ERR_NO_RELEVANT_CONTEXT",
                    message_user_safe=(
                        "Aucun extrait documentaire du domaine n'atteint le seuil de pertinence requis "
                        "pour formuler une réponse certifiée."
                    ),
                )

        return GuardrailDecision(
            allowed=True,
            status=GuardrailStatus.ALLOWED,
            action=GuardrailAction.PROCEED,
            chunks_count=len(chunks),
        )
