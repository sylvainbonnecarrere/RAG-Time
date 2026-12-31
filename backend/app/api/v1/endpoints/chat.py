"""
RAGTIME Backend API — Routeur de Streaming SSE Conversationnel (US-BACK-09)
Expose les flux temps réel /api/v1/chat/stream et /api/v1/chat/conversations/{id}/stream
avec support des 8 événements standardisés, citations thermiques et reprise sur Last-Event-ID.
"""

import uuid
from typing import Annotated, Any

from app.services.chat_stream_service import ChatStreamRequest, ChatStreamService
from fastapi import APIRouter, Header, HTTPException, Request, status
from fastapi.responses import StreamingResponse

router = APIRouter(prefix="/chat", tags=["Chat & Streaming SSE"])

# Instance singleton du service de streaming conversationnel
chat_service = ChatStreamService()

_SSE_OPENAPI_RESPONSE: dict[int | str, dict[str, Any]] = {
    200: {
        "description": "Flux SSE émettant les 8 événements normalisés RAGTIME",
        "content": {
            "text/event-stream": {
                "schema": {"$ref": "#/components/schemas/SSEStreamEvent"},
            }
        },
    }
}


def _validate_tenant_header(request: Request, tenant_id: uuid.UUID) -> None:
    header_value = request.headers.get("X-Tenant-ID")
    if not header_value:
        return
    try:
        header_tenant_id = uuid.UUID(header_value)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid tenant UUID in X-Tenant-ID header",
        ) from exc
    if header_tenant_id != tenant_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-tenant request forbidden",
        )


@router.post(
    "/stream",
    summary="Flux SSE Conversationnel Standard (US-BACK-09)",
    response_class=StreamingResponse,
    status_code=status.HTTP_200_OK,
    responses=_SSE_OPENAPI_RESPONSE,
)
async def stream_chat(
    request_data: ChatStreamRequest,
    request: Request,
    last_event_id: Annotated[str | None, Header(alias="Last-Event-ID")] = None,
) -> StreamingResponse:
    """
    Consomme une requête de chat et retourne un flux continu Server-Sent Events (SSE) :
    1. message.started
    2. retrieval.started
    3. retrieval.completed
    4. sources.available (citations normées et statuts thermiques)
    5. generation.started
    6. generation.delta (tokens LLM successifs)
    7. message.completed (métriques réelles MLOps)
    ou message.failed si domaine vierge (TNR-09) ou incident.
    """
    _validate_tenant_header(request, request_data.tenant_id)

    return StreamingResponse(
        chat_service.stream_chat(
            request=request_data,
            last_event_id_header=last_event_id,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post(
    "/conversations/{conversation_id}/stream",
    summary="Flux SSE rattaché à une conversation existante (US-BACK-09)",
    response_class=StreamingResponse,
    status_code=status.HTTP_200_OK,
    responses=_SSE_OPENAPI_RESPONSE,
)
async def stream_conversation_chat(
    conversation_id: uuid.UUID,
    request_data: ChatStreamRequest,
    request: Request,
    last_event_id: Annotated[str | None, Header(alias="Last-Event-ID")] = None,
) -> StreamingResponse:
    """
    Flux SSE spécialisé rattaché à une conversation identifiée.
    """
    _validate_tenant_header(request, request_data.tenant_id)

    # Garantit que la conversation_id du path prévaut
    request_data.conversation_id = conversation_id

    return StreamingResponse(
        chat_service.stream_chat(
            request=request_data,
            last_event_id_header=last_event_id,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
