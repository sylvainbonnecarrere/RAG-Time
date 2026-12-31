"""Tests du parcours critique RAG de bout en bout."""

import hashlib
import io
import json
import uuid

import httpx
import pytest
from app.core.worker import IngestionQueueService, process_document_ingestion
from app.infrastructure.rag.ollama_embedding import OllamaEmbeddingAdapter
from app.main import app
from httpx import ASGITransport
from tests.auth_utils import authenticated_client, select_tenant


async def create_test_tenant(client: httpx.AsyncClient) -> str:
    slug = f"tenant-qa-{uuid.uuid4().hex[:6]}"
    payload = {
        "name": "Tenant QA RAG Journey",
        "slug": slug,
        "category": "qa",
        "description": "Test US-QA-04 bout en bout",
        "system_prompt": "Assistant de test QA.",
        "is_active": True,
    }
    res = await client.post("/api/v1/tenants", json=payload)
    assert res.status_code == 201
    tenant_id = res.json()["id"]
    await select_tenant(client, tenant_id)
    return tenant_id


def parse_sse_events(raw_sse_text: str) -> list[dict]:
    events = []
    for block in raw_sse_text.strip().split("\n\n"):
        if not block.strip():
            continue
        event_dict: dict = {"id": None, "event": None, "data": None}
        for line in block.strip().split("\n"):
            if line.startswith("id:"):
                event_dict["id"] = line[3:].strip()
            elif line.startswith("event:"):
                event_dict["event"] = line[6:].strip()
            elif line.startswith("data:"):
                data_str = line[5:].strip()
                try:
                    event_dict["data"] = json.loads(data_str)
                except json.JSONDecodeError:
                    event_dict["data"] = data_str
        if event_dict["event"] or event_dict["data"]:
            events.append(event_dict)
    return events


@pytest.mark.asyncio
async def test_critical_rag_journey_end_to_end(monkeypatch):
    doc_name = "test_rag_journey.md"
    content = b"# Documentation RAGTIME\n\nCe document sert de reference pour le test US-QA-04."
    sha256_checksum = hashlib.sha256(content).hexdigest()

    async def fake_enqueue(**kwargs):
        return uuid.uuid4()

    async def fake_embed_batch(self, texts):
        return [[0.01] * 768 for _ in texts]

    monkeypatch.setattr(IngestionQueueService, "enqueue_ingestion", fake_enqueue)
    monkeypatch.setattr(OllamaEmbeddingAdapter, "embed_batch", fake_embed_batch)

    transport = ASGITransport(app=app)
    async with authenticated_client(transport) as client:
        tenant_id = await create_test_tenant(client)
        files = {"file": (doc_name, io.BytesIO(content), "text/markdown")}
        data = {"sha256": sha256_checksum, "description": "Document de test US-QA-04"}
        upload_res = await client.post(
            f"/api/v1/tenants/{tenant_id}/documents/upload",
            files=files,
            data=data,
        )
        assert upload_res.status_code == 202
        upload_payload = upload_res.json()
        doc_id = upload_payload["document"]["id"]
        version_id = upload_payload["document"]["versions"][0]["id"]

        worker_result = await process_document_ingestion(
            ctx={},
            document_id=doc_id,
            version_id=version_id,
            tenant_id=tenant_id,
            raw_content=content.decode("utf-8"),
        )
        assert worker_result["status"] == "completed"
        assert worker_result["chunks_count"] >= 1

        chat_res = await client.post(
            "/api/v1/chat/stream",
            json={"query": "Quelle est la reference pour US-QA-04 ?", "tenant_id": tenant_id},
        )
        assert chat_res.status_code == 200
        assert "text/event-stream" in chat_res.headers["content-type"]

        events = parse_sse_events(chat_res.text)
        event_names = [event["event"] for event in events]
        assert "message.started" in event_names
        assert "sources.available" in event_names
        assert "message.completed" in event_names

        sources_event = next(event for event in events if event["event"] == "sources.available")
        sources = sources_event["data"]["sources"]
        assert sources
        assert doc_name in [source["document_name"] for source in sources]

        completed_event = next(event for event in events if event["event"] == "message.completed")
        assert completed_event["data"]["time_to_first_token_ms"] > 0
        assert completed_event["data"]["total_tokens"] > 0
