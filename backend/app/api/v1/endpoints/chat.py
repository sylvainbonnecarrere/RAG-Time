"""Routes SSE protégées par principal, tenant et propriété de conversation."""

import uuid
from typing import Annotated, Any

from app.api.deps import authorize_tenant, get_current_principal
from app.services.chat_stream_service import ChatStreamRequest, ChatStreamService
from app.services.principal_service import Principal, PrincipalError, get_principal_store
from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from fastapi.responses import StreamingResponse

router = APIRouter(prefix="/chat", tags=["Chat & Streaming SSE"])
chat_service = ChatStreamService()

_SSE_OPENAPI_RESPONSE: dict[int | str, dict[str, Any]] = {
    200: {
        "description": "Flux SSE émettant les 8 événements normalisés RAGTIME",
        "content": {"text/event-stream": {"schema": {"$ref": "#/components/schemas/SSEStreamEvent"}}},
    }
}


async def _prepare_chat(
    request: Request,
    request_data: ChatStreamRequest,
    principal: Principal,
    conversation_id: uuid.UUID | None = None,
) -> Principal:
    """Autorise le tenant et la conversation avant tout appel au service SQL."""
    try:
        authorized = await authorize_tenant(request, principal, request_data.tenant_id)
        if authorized.tenant_id is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Tenant non sélectionné")
        store = get_principal_store()
        selected_conversation_id = conversation_id or request_data.conversation_id
        if selected_conversation_id is None:
            selected_conversation_id = uuid.uuid4()
            await store.create_conversation(selected_conversation_id, authorized)
        else:
            await store.get_conversation(selected_conversation_id, authorized)
        request_data.tenant_id = authorized.tenant_id
        request_data.conversation_id = selected_conversation_id
        return authorized
    except PrincipalError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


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
    principal: Principal = Depends(get_current_principal),
) -> StreamingResponse:
    authorized = await _prepare_chat(request, request_data, principal)
    return StreamingResponse(
        chat_service.stream_chat(
            request=request_data,
            last_event_id_header=last_event_id,
            principal=authorized,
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
    principal: Principal = Depends(get_current_principal),
) -> StreamingResponse:
    if request_data.conversation_id is not None and request_data.conversation_id != conversation_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Conversation path/payload mismatch",
        )
    authorized = await _prepare_chat(request, request_data, principal, conversation_id)
    return StreamingResponse(
        chat_service.stream_chat(
            request=request_data,
            last_event_id_header=last_event_id,
            principal=authorized,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
