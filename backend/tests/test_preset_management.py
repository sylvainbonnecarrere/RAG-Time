"""
RAGTIME Tests — Suite de Tests Complète du Cycle de Vie des Presets RAG (US-BACK-10 & TNR-31)
Vérifie :
1. Seeding automatique des 3 presets types lors de la création d'un tenant
2. Support des noms libres personnalisés sans restriction de nommage
3. Commutation atomique du preset actif / par défaut (PUT /set-default et POST /activate)
4. Versionnage immuable v+1 (TNR-05) via /version
5. Invariants mathématiques de chunking (TNR-28 : overlap < size / 2)
6. Gardes de sécurité lors de la suppression (interdiction de supprimer l'unique preset ou le preset actif)
7. Rétablissement des presets d'usine (/reset-factory)
8. Compatibilité des routes hiérarchiques (/tenants/{id}/presets) et directes (/presets)
"""

import hashlib
import uuid

import httpx
import pytest
from app.core.database import async_session_factory, reset_tenant_context, set_tenant_context
from app.main import app
from app.models.chunks import DocumentChunk
from app.models.documents import Document, DocumentVersion
from httpx import ASGITransport


async def create_test_tenant(client: httpx.AsyncClient) -> str:
    """Crée un tenant de test actif pour les presets."""
    slug = f"tenant-preset-{uuid.uuid4().hex[:6]}"
    payload = {
        "name": "Domaine Gestion Presets",
        "slug": slug,
        "category": "finance",
        "description": "Validation du cycle de vie des presets RAG",
        "system_prompt": "Assistant financier",
        "is_active": True,
    }
    res = await client.post("/api/v1/tenants", json=payload)
    assert res.status_code == 201
    return res.json()["id"]


@pytest.mark.asyncio
async def test_factory_presets_initialization():
    """
    US-BACK-10 : Vérifie que la création d'un domaine initialise automatiquement
    les 3 presets types d'usine avec 'Équilibré et standard' actif par défaut.
    """
    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        tenant_id = await create_test_tenant(client)

        res = await client.get(f"/api/v1/tenants/{tenant_id}/presets")
        assert res.status_code == 200
        presets = res.json()
        assert len(presets) == 3

        names = [p["name"] for p in presets]
        assert "Équilibré et standard" in names
        assert "Précision & Citations strictes" in names
        assert "Recherche Large & Synthèse" in names

        # Vérification du preset actif unique
        active_presets = [p for p in presets if p["is_active"] is True]
        assert len(active_presets) == 1
        assert active_presets[0]["name"] == "Équilibré et standard"

        # Vérification de l'endpoint direct /presets/active
        active_res = await client.get(f"/api/v1/presets/active?tenant_id={tenant_id}")
        assert active_res.status_code == 200
        assert active_res.json()["name"] == "Équilibré et standard"


@pytest.mark.asyncio
async def test_create_custom_named_preset_free_naming():
    """
    US-BACK-10 : Vérifie qu'un administrateur peut créer un preset avec un nom
    libre personnalisé et des seuils cosinus calibrés.
    """
    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        tenant_id = await create_test_tenant(client)

        payload = {
            "name": "Audit Prudentiel BCE 2026",
            "chunk_size": 400,
            "chunk_overlap": 50,
            "similarity_threshold": 0.850,
            "retrieval_top_k": 6,
            "is_active": False,
            "chunking_strategy": "fixed_sliding",
            "rerank_enabled": True,
            "embedding_model": "nomic-embed-text-v1.5",
        }

        # Création via la route hiérarchique
        res = await client.post(f"/api/v1/tenants/{tenant_id}/presets", json=payload)
        assert res.status_code == 201
        data = res.json()
        assert data["name"] == "Audit Prudentiel BCE 2026"
        assert data["chunk_size"] == 400
        assert data["chunk_overlap"] == 50
        assert float(data["similarity_threshold"]) == 0.850
        assert data["retrieval_top_k"] == 6
        assert data["version"] == 1
        assert data["is_active"] is False


@pytest.mark.asyncio
async def test_set_default_preset_atomic_switch():
    """
    US-BACK-10 : Vérifie la commutation atomique du preset actif par défaut
    via PUT /set-default et via l'alias POST /activate.
    """
    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        tenant_id = await create_test_tenant(client)

        # Récupérer la liste initiale
        list_res = await client.get(f"/api/v1/presets?tenant_id={tenant_id}")
        presets = list_res.json()
        target_preset = next(p for p in presets if p["name"] == "Précision & Citations strictes")
        assert target_preset["is_active"] is False

        # 1. Activation via PUT /tenants/{tenant_id}/presets/{id}/set-default
        set_def_res = await client.put(f"/api/v1/tenants/{tenant_id}/presets/{target_preset['id']}/set-default")
        assert set_def_res.status_code == 200
        assert set_def_res.json()["is_active"] is True

        # Vérifier que le preset actif est bien commuté
        active_res = await client.get(f"/api/v1/tenants/{tenant_id}/presets/active")
        assert active_res.status_code == 200
        assert active_res.json()["id"] == target_preset["id"]

        # 2. Activation d'un autre via POST /presets/{id}/activate (route directe apiClient.ts avec X-Tenant-ID)
        large_preset = next(p for p in presets if p["name"] == "Recherche Large & Synthèse")
        headers = {"X-Tenant-ID": tenant_id}
        activate_res = await client.post(
            f"/api/v1/presets/{large_preset['id']}/activate",
            headers=headers,
        )
        assert activate_res.status_code == 200
        assert activate_res.json()["is_active"] is True

        # Vérifier que l'ancien est désactivé
        old_active_res = await client.get(f"/api/v1/presets/{target_preset['id']}", headers=headers)
        assert old_active_res.status_code == 200
        assert old_active_res.json()["is_active"] is False


@pytest.mark.asyncio
async def test_create_preset_version_v1_tnr_05():
    """
    TNR-05 : Vérifie la création d'une nouvelle version immuable v+1
    avec préservation du parent pour l'intégrité de l'espace vectoriel.
    """
    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        tenant_id = await create_test_tenant(client)
        headers = {"X-Tenant-ID": tenant_id}

        active_res = await client.get(f"/api/v1/presets/active?tenant_id={tenant_id}")
        base_preset = active_res.json()

        version_payload = {
            "name": "Équilibré et standard (Optimisé)",
            "chunk_size": 600,
            "chunk_overlap": 80,
            "similarity_threshold": 0.750,
            "retrieval_top_k": 7,
        }

        # Appel de l'endpoint /version
        v_res = await client.post(
            f"/api/v1/presets/{base_preset['id']}/version",
            json=version_payload,
            headers=headers,
        )
        assert v_res.status_code == 201
        new_version = v_res.json()

        assert new_version["version"] == base_preset["version"] + 1
        assert new_version["name"] == "Équilibré et standard (Optimisé)"
        assert new_version["chunk_size"] == 600
        assert new_version["parent_preset_id"] == base_preset["id"]
        assert new_version["is_active"] is True

        # L'ancien preset doit être désactivé
        old_res = await client.get(f"/api/v1/presets/{base_preset['id']}", headers=headers)
        assert old_res.status_code == 200
        assert old_res.json()["is_active"] is False


@pytest.mark.asyncio
async def test_delete_preset_guards():
    """
    US-BACK-10 : Vérifie les gardes de suppression :
    - Impossible de supprimer le preset actif (HTTP 400)
    - Impossible de supprimer l'unique preset restant (HTTP 400)
    - Suppression réussie des presets inactifs (HTTP 204)
    """
    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        tenant_id = await create_test_tenant(client)
        headers = {"X-Tenant-ID": tenant_id}

        presets = (await client.get(f"/api/v1/tenants/{tenant_id}/presets")).json()
        active_preset = next(p for p in presets if p["is_active"] is True)
        inactive_presets = [p for p in presets if p["is_active"] is False]

        # 1. Tentative de suppression du preset actif -> 400 Bad Request
        del_active = await client.delete(f"/api/v1/presets/{active_preset['id']}", headers=headers)
        assert del_active.status_code == 400
        assert "Impossible de supprimer le preset actif" in del_active.json()["detail"]

        # 2. Suppression des presets inactifs -> 204 No Content
        for inactive_preset in inactive_presets:
            del_inactive = await client.delete(f"/api/v1/presets/{inactive_preset['id']}", headers=headers)
            assert del_inactive.status_code == 204

        # 3. Il ne reste plus qu'un seul preset : suppression bloquée (garde unique preset)
        remaining = (await client.get(f"/api/v1/tenants/{tenant_id}/presets")).json()
        assert len(remaining) == 1
        del_last = await client.delete(f"/api/v1/presets/{remaining[0]['id']}", headers=headers)
        assert del_last.status_code == 400
        assert "unique preset restant" in del_last.json()["detail"]


@pytest.mark.asyncio
async def test_flat_presets_rls_context_required_and_isolated():
    """
    TNR-02 : Vérifie qu'une route directe /api/v1/presets/{id} exige le contexte tenant
    et bloque toute lecture cross-tenant par RLS.
    """
    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        tenant_a = await create_test_tenant(client)
        tenant_b = await create_test_tenant(client)

        presets_a = (await client.get(f"/api/v1/tenants/{tenant_a}/presets")).json()
        preset_a_id = presets_a[0]["id"]

        # 1. Sans X-Tenant-ID ni tenant_id -> 400 Bad Request
        no_ctx_res = await client.get(f"/api/v1/presets/{preset_a_id}")
        assert no_ctx_res.status_code == 400

        # 2. Avec X-Tenant-ID du Tenant B -> 404 (invisible via RLS)
        cross_ctx_res = await client.get(
            f"/api/v1/presets/{preset_a_id}",
            headers={"X-Tenant-ID": tenant_b},
        )
        assert cross_ctx_res.status_code == 404


@pytest.mark.asyncio
async def test_reset_factory_presets():
    """
    US-BACK-10 : Vérifie la réinitialisation aux presets d'usine.
    Autorisé sur domaine vierge, rejeté (HTTP 409) sur domaine avec chunks.
    """
    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        tenant_id_str = await create_test_tenant(client)
        tenant_uuid = uuid.UUID(tenant_id_str)

        # 1. Sur domaine vierge, le reset réussit
        reset_res = await client.post(f"/api/v1/tenants/{tenant_id_str}/presets/reset-factory")
        assert reset_res.status_code == 200
        presets = reset_res.json()
        assert len(presets) == 3

        # 2. Indexer un document et un chunk pour ce domaine
        async with async_session_factory() as session:
            await set_tenant_context(session, tenant_uuid)
            try:
                doc = Document(
                    name="Doc_Test.pdf",
                    file_type="pdf",
                    tenant_id=tenant_uuid,
                    current_version=1,
                    total_chunks=1,
                )
                session.add(doc)
                await session.flush()

                version = DocumentVersion(
                    document_id=doc.id,
                    version_number=1,
                    sha256_checksum=hashlib.sha256(b"content").hexdigest(),
                    file_size_bytes=7,
                    chunks_count=1,
                    storage_path="/path/test.bin",
                )
                session.add(version)
                await session.flush()

                chunk = DocumentChunk(
                    document_id=doc.id,
                    version_id=version.id,
                    tenant_id=tenant_uuid,
                    chunk_index=0,
                    content="Contenu test",
                    sha256_hash=hashlib.sha256(b"content").hexdigest(),
                    token_count=2,
                    embedding=[0.01] * 768,
                    chunk_metadata={},
                )
                session.add(chunk)
                await session.commit()
            finally:
                await reset_tenant_context(session)

        # 3. Sur domaine alimenté, le reset d'usine doit être rejeté (HTTP 409 Conflict)
        blocked_reset = await client.post(f"/api/v1/tenants/{tenant_id_str}/presets/reset-factory")
        assert blocked_reset.status_code == 409
        assert "documents sont déjà indexés" in blocked_reset.json()["detail"]


@pytest.mark.asyncio
async def test_tnr_28_chunk_overlap_validation():
    """
    TNR-28 : Vérifie que le rejet d'un chunk_overlap >= chunk_size / 2
    est strictement appliqué par l'API REST.
    """
    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        tenant_id = await create_test_tenant(client)

        invalid_payload = {
            "name": "Preset Invalide Overlap",
            "chunk_size": 500,
            "chunk_overlap": 250,  # 250 == 500 / 2 -> Violé !
            "similarity_threshold": 0.700,
            "retrieval_top_k": 5,
        }

        res = await client.post(f"/api/v1/tenants/{tenant_id}/presets", json=invalid_payload)
        assert res.status_code == 422
        assert "TNR-28" in res.text
