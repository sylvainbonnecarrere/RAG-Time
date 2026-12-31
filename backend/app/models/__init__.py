"""
RAGTIME Backend — Modèles Relationnels & DTOs Pydantic v2
"""

from app.models.audit import QueryLog, QueryLogCreate, QueryLogRead
from app.models.chat import (
    ChunkMetadataDTO,
    GenerationDeltaPayload,
    GenerationStartedPayload,
    MessageCompletedPayload,
    MessageFailedPayload,
    MessageSourceDTO,
    MessageStartedPayload,
    RetrievalCompletedPayload,
    RetrievalStartedPayload,
    SourcesAvailablePayload,
    SSEEventType,
    SSEStreamEvent,
    StructuredErrorDTO,
)
from app.models.chunks import ChunkMetadata, DocumentChunk, DocumentChunkRead
from app.models.documents import Document, DocumentRead, DocumentVersion, DocumentVersionRead
from app.models.presets import RagPreset, RagPresetCreate, RagPresetRead, RagPresetUpdate
from app.models.security import AppUser, Conversation, TenantMembership
from app.models.tenants import Tenant, TenantCreate, TenantRead, TenantUpdate

__all__ = [
    "AppUser",
    "ChunkMetadata",
    "ChunkMetadataDTO",
    "Conversation",
    "Document",
    "DocumentChunk",
    "DocumentChunkRead",
    "DocumentRead",
    "DocumentVersion",
    "DocumentVersionRead",
    "GenerationDeltaPayload",
    "GenerationStartedPayload",
    "MessageCompletedPayload",
    "MessageFailedPayload",
    "MessageSourceDTO",
    "MessageStartedPayload",
    "QueryLog",
    "QueryLogCreate",
    "QueryLogRead",
    "RagPreset",
    "RagPresetCreate",
    "RagPresetRead",
    "RagPresetUpdate",
    "RetrievalCompletedPayload",
    "RetrievalStartedPayload",
    "SSEEventType",
    "SSEStreamEvent",
    "SourcesAvailablePayload",
    "StructuredErrorDTO",
    "Tenant",
    "TenantCreate",
    "TenantMembership",
    "TenantRead",
    "TenantUpdate",
]
