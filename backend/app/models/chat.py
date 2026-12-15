"""
RAGTIME Backend — DTOs Pydantic v2 des Flux SSE, Sources Thermiques & Erreurs (Jalon 4 / TNR-01)
Assure l'export complet des schémas conversationnels dans /openapi.json pour openapi-typescript.
"""

import uuid
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field


class SSEEventType(StrEnum):
    """Les 8 types canoniques d'événements Server-Sent Events émis par /api/v1/chat/*/stream."""
    MESSAGE_STARTED = "message.started"
    RETRIEVAL_STARTED = "retrieval.started"
    RETRIEVAL_COMPLETED = "retrieval.completed"
    GENERATION_STARTED = "generation.started"
    GENERATION_DELTA = "generation.delta"
    SOURCES_AVAILABLE = "sources.available"
    MESSAGE_COMPLETED = "message.completed"
    MESSAGE_FAILED = "message.failed"


class ChunkMetadataDTO(BaseModel):
    """Métadonnées certifiées JSONB et télémétrie thermique d'un chunk (TNR-04, TNR-25, TNR-31)."""
    page_number: int | None = None
    section: str | None = None
    embedding_model: str = Field(default="nomic-embed-text-v1.5")
    chunk_index: int = 0
    tokens_count: int = 0
    thermal_status: Literal["emerald", "cyan", "amber", "rose"] = "rose"
    delta_top1: float = 0.0
    sha256_hash: str = ""


class MessageSourceDTO(BaseModel):
    """Source documentaire citée avec scores cosinus/BM25/Cross-Encoder (TNR-14, TNR-31)."""
    id: uuid.UUID
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_name: str
    document_type: str = "pdf"
    page_number: int | None = None
    location: str = Field(description="Étiquette normalisée [Document, p.X] (TNR-14)")
    similarity_score: float = Field(ge=0.0, le=1.0, description="Score de similarité cosinus [0.0 - 1.0]")
    lexical_score: float | None = None
    rerank_score: float | None = None
    excerpt: str
    metadata: ChunkMetadataDTO


class MessageStartedPayload(BaseModel):
    message_id: uuid.UUID
    conversation_id: uuid.UUID
    timestamp: str


class RetrievalStartedPayload(BaseModel):
    query: str
    top_k: int
    similarity_threshold: float


class RetrievalCompletedPayload(BaseModel):
    chunks_found: int
    candidates_evaluated: int
    latency_ms: float


class GenerationStartedPayload(BaseModel):
    model: str
    system_prompt_tokens: int


class GenerationDeltaPayload(BaseModel):
    text_delta: str
    index: int


class SourcesAvailablePayload(BaseModel):
    sources: list[MessageSourceDTO]


class MessageCompletedPayload(BaseModel):
    message_id: uuid.UUID
    total_tokens: int
    time_to_first_token_ms: float
    tokens_per_second: float
    total_duration_ms: float


class MessageFailedPayload(BaseModel):
    error_code: str
    message_user_safe: str
    correlation_id: str
    status: str | None = None
    action: str | None = None


class SSEStreamEvent(BaseModel):
    """Enveloppe canonique d'une trame Server-Sent Events RAGTIME (compatibilité Last-Event-ID TNR-06)."""
    id: str = Field(description="Identifiant séquentiel evt-N pour reprise via Last-Event-ID")
    event: SSEEventType
    data: (
        MessageStartedPayload
        | RetrievalStartedPayload
        | RetrievalCompletedPayload
        | GenerationStartedPayload
        | GenerationDeltaPayload
        | SourcesAvailablePayload
        | MessageCompletedPayload
        | MessageFailedPayload
    )


class StructuredErrorDTO(BaseModel):
    """Format d'erreur structurée sécurisée sans exposition de stacktrace."""
    code: str
    message_user_safe: str
    correlation_id: str
