"""
RAGTIME Service — Gestion du Cycle de Vie des Presets RAG (US-BACK-10)
Applique les patterns Repository & Factory :
- Seeding automatique des 3 presets d'usine souverains
- Commutation atomique du preset par défaut / actif
- Création de révision immuable v+1 (TNR-05)
- Protection stricte d'immutabilité sur domaine alimenté (TNR-18)
- Invariants mathématiques de découpage (TNR-28)
- Gardes de suppression sécurisée
"""

import logging
import uuid
from decimal import Decimal
from typing import Any

from app.models.presets import (
    RagPreset,
    RagPresetCreate,
    RagPresetUpdate,
    RagPresetVersionCreate,
)
from fastapi import HTTPException, status
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

# Définition officielle des 3 presets d'usine souverains
FACTORY_PRESETS: list[dict[str, Any]] = [
    {
        "name": "Équilibré et standard",
        "chunk_size": 512,
        "chunk_overlap": 64,
        "similarity_threshold": Decimal("0.700"),
        "retrieval_top_k": 5,
        "is_active": True,
        "chunking_strategy": "fixed_sliding",
        "rerank_enabled": True,
        "prefix_section_title": True,
        "embedding_model": "nomic-embed-text-v1.5",
        "embedding_dim": 768,
    },
    {
        "name": "Précision & Citations strictes",
        "chunk_size": 384,
        "chunk_overlap": 48,
        "similarity_threshold": Decimal("0.820"),
        "retrieval_top_k": 3,
        "is_active": False,
        "chunking_strategy": "semantic_markdown",
        "rerank_enabled": True,
        "prefix_section_title": True,
        "embedding_model": "nomic-embed-text-v1.5",
        "embedding_dim": 768,
    },
    {
        "name": "Recherche Large & Synthèse",
        "chunk_size": 1024,
        "chunk_overlap": 128,
        "similarity_threshold": Decimal("0.620"),
        "retrieval_top_k": 8,
        "is_active": False,
        "chunking_strategy": "fixed_sliding",
        "rerank_enabled": False,
        "prefix_section_title": True,
        "embedding_model": "nomic-embed-text-v1.5",
        "embedding_dim": 768,
    },
]


class PresetService:
    """Service métier souverain gérant l'intégrité et le cycle de vie des presets RAG."""

    async def seed_factory_presets(self, session: AsyncSession, tenant_id: uuid.UUID) -> list[RagPreset]:
        """Initialise les 3 presets d'usine pour un nouveau tenant, 'Équilibré et standard' actif."""
        seeded = []
        for p_data in FACTORY_PRESETS:
            preset = RagPreset(
                tenant_id=tenant_id,
                name=p_data["name"],
                version=1,
                is_active=p_data["is_active"],
                chunking_strategy=p_data["chunking_strategy"],
                chunk_size=p_data["chunk_size"],
                chunk_overlap=p_data["chunk_overlap"],
                similarity_threshold=p_data["similarity_threshold"],
                retrieval_top_k=p_data["retrieval_top_k"],
                rerank_enabled=p_data["rerank_enabled"],
                prefix_section_title=p_data["prefix_section_title"],
                embedding_model=p_data["embedding_model"],
                embedding_dim=p_data["embedding_dim"],
            )
            session.add(preset)
            seeded.append(preset)
        await session.flush()
        return seeded

    async def list_presets(self, session: AsyncSession, tenant_id: uuid.UUID) -> list[RagPreset]:
        """Liste tous les presets rattachés à un domaine, ordonnés par date de création."""
        stmt = (
            select(RagPreset)
            .where(RagPreset.tenant_id == tenant_id)
            .order_by(RagPreset.created_at.asc())
        )
        result = await session.execute(stmt)
        return list(result.scalars().all())

    async def get_preset(self, session: AsyncSession, tenant_id: uuid.UUID, preset_id: uuid.UUID) -> RagPreset:
        """Récupère un preset spécifique ou lève une 404."""
        preset = await session.get(RagPreset, preset_id)
        if not preset or preset.tenant_id != tenant_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Preset introuvable pour ce domaine.",
            )
        return preset

    async def get_active_preset(self, session: AsyncSession, tenant_id: uuid.UUID) -> RagPreset:
        """Récupère le preset actuellement actif / par défaut pour le tenant."""
        stmt = select(RagPreset).where(
            RagPreset.tenant_id == tenant_id,
            RagPreset.is_active.is_(True),
        )
        res = await session.execute(stmt)
        active = res.scalar_one_or_none()
        if not active:
            # Fallback sur le premier preset si aucun n'est marqué actif
            stmt_any = select(RagPreset).where(RagPreset.tenant_id == tenant_id).order_by(RagPreset.created_at.asc())
            active = (await session.execute(stmt_any)).scalar_one_or_none()

        if not active:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Aucun preset configuré pour ce domaine.",
            )
        return active

    async def create_preset(
        self,
        session: AsyncSession,
        tenant_id: uuid.UUID,
        preset_in: RagPresetCreate,
    ) -> RagPreset:
        """Crée un nouveau preset nommé pour le domaine."""
        # Si le preset est défini comme actif, désactiver les autres
        if preset_in.is_active:
            await session.execute(
                update(RagPreset)
                .where(RagPreset.tenant_id == tenant_id)
                .values(is_active=False)
            )

        new_preset = RagPreset(
            tenant_id=tenant_id,
            name=preset_in.name,
            version=preset_in.version,
            is_active=preset_in.is_active,
            chunking_strategy=preset_in.chunking_strategy,
            chunk_size=preset_in.chunk_size,
            chunk_overlap=preset_in.chunk_overlap,
            similarity_threshold=preset_in.similarity_threshold,
            retrieval_top_k=preset_in.retrieval_top_k,
            rerank_enabled=preset_in.rerank_enabled,
            prefix_section_title=preset_in.prefix_section_title,
            embedding_model=preset_in.embedding_model,
            embedding_dim=preset_in.embedding_dim,
            parent_preset_id=preset_in.parent_preset_id,
        )
        session.add(new_preset)
        await session.flush()
        return new_preset

    async def update_preset(
        self,
        session: AsyncSession,
        tenant_id: uuid.UUID,
        preset_id: uuid.UUID,
        preset_in: RagPresetUpdate,
    ) -> RagPreset:
        """
        Met à jour un preset existant.
        Double barrière TNR-18 : si le domaine contient des chunks, interdit toute modification
        de chunk_size, chunk_overlap ou embedding_model.
        """
        preset = await self.get_preset(session, tenant_id, preset_id)

        # 1. Barrière applicative TNR-18
        chunk_count_stmt = text("SELECT count(*) FROM document_chunks WHERE tenant_id = :t_id")
        chunk_count_res = await session.execute(chunk_count_stmt, {"t_id": str(tenant_id)})
        chunks_count = chunk_count_res.scalar() or 0

        update_data = preset_in.model_dump(exclude_unset=True)
        fundamental_fields = {"chunk_size", "chunk_overlap", "embedding_model", "chunking_strategy"}
        modifies_fundamental = any(f in update_data for f in fundamental_fields)

        if chunks_count > 0 and modifies_fundamental:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "CANNOT_MODIFY_FROZEN_PRESET",
                    "message": (
                        f"Invariant TNR-18 Scellé : Ce domaine possède déjà {chunks_count} chunks indexés. "
                        "Toute modification structurelle (taille, overlap, stratégie ou modèle) in-place est bloquée. "
                        "Veuillez créer une nouvelle version de preset (TNR-05)."
                    ),
                },
            )

        # 2. Validation TNR-28 : overlap < size / 2
        new_size = update_data.get("chunk_size", preset.chunk_size)
        new_overlap = update_data.get("chunk_overlap", preset.chunk_overlap)
        if new_overlap >= (new_size / 2):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Invariant TNR-28 Violé : chunk_overlap ({new_overlap}) doit être inférieur à chunk_size / 2 ({new_size / 2}).",
            )

        for field, value in update_data.items():
            setattr(preset, field, value)

        try:
            session.add(preset)
            await session.flush()
            return preset
        except DBAPIError as err:
            if "CANNOT_MODIFY_FROZEN_PRESET" in str(err):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail={
                        "code": "CANNOT_MODIFY_FROZEN_PRESET",
                        "message": "Blocage SQL (TNR-18) : Espace de travail alimenté. Modification du preset rejetée.",
                    },
                ) from err
            raise

    async def set_default_preset(
        self,
        session: AsyncSession,
        tenant_id: uuid.UUID,
        preset_id: uuid.UUID,
    ) -> RagPreset:
        """Désigne atomiquement ce preset comme actif pour le tenant."""
        preset = await self.get_preset(session, tenant_id, preset_id)

        # Désactiver tous les presets du domaine
        await session.execute(
            update(RagPreset)
            .where(RagPreset.tenant_id == tenant_id)
            .values(is_active=False)
        )

        # Activer le preset sélectionné
        preset.is_active = True
        session.add(preset)
        await session.flush()
        return preset

    async def create_new_version(
        self,
        session: AsyncSession,
        tenant_id: uuid.UUID,
        base_preset_id: uuid.UUID,
        version_data: RagPresetVersionCreate,
    ) -> RagPreset:
        """
        Crée une révision incrémentale v+1 à partir d'un preset scellé (TNR-05).
        Préserve l'ancien preset pour l'intégrité des chunks existants.
        """
        base = await self.get_preset(session, tenant_id, base_preset_id)

        update_dict = version_data.model_dump(exclude_unset=True)
        new_name = update_dict.get("name") or f"{base.name} (v{base.version + 1})"
        new_size = update_dict.get("chunk_size", base.chunk_size)
        new_overlap = update_dict.get("chunk_overlap", base.chunk_overlap)

        if new_overlap >= (new_size / 2):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Invariant TNR-28 Violé : chunk_overlap ({new_overlap}) doit être inférieur à chunk_size / 2 ({new_size / 2}).",
            )

        # La nouvelle version devient le preset actif par défaut
        await session.execute(
            update(RagPreset)
            .where(RagPreset.tenant_id == tenant_id)
            .values(is_active=False)
        )

        new_preset = RagPreset(
            tenant_id=tenant_id,
            name=new_name,
            version=base.version + 1,
            is_active=True,
            chunking_strategy=update_dict.get("chunking_strategy", base.chunking_strategy),
            chunk_size=new_size,
            chunk_overlap=new_overlap,
            similarity_threshold=update_dict.get("similarity_threshold", base.similarity_threshold),
            retrieval_top_k=update_dict.get("retrieval_top_k", base.retrieval_top_k),
            rerank_enabled=update_dict.get("rerank_enabled", base.rerank_enabled),
            prefix_section_title=update_dict.get("prefix_section_title", base.prefix_section_title),
            embedding_model=update_dict.get("embedding_model", base.embedding_model),
            embedding_dim=update_dict.get("embedding_dim", base.embedding_dim),
            parent_preset_id=base.id,
        )
        session.add(new_preset)
        await session.flush()
        return new_preset

    async def delete_preset(
        self,
        session: AsyncSession,
        tenant_id: uuid.UUID,
        preset_id: uuid.UUID,
    ) -> None:
        """Supprime un preset avec gardes de sécurité (non dernier, non actif)."""
        preset = await self.get_preset(session, tenant_id, preset_id)

        count_stmt = select(func.count(RagPreset.id)).where(RagPreset.tenant_id == tenant_id)
        total_presets = (await session.execute(count_stmt)).scalar() or 0
        if total_presets <= 1:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Impossible de supprimer l'unique preset restant pour ce domaine.",
            )

        if preset.is_active:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Impossible de supprimer le preset actif. Veuillez désigner un autre preset par défaut d'abord.",
            )

        await session.delete(preset)
        await session.flush()

    async def reset_to_factory_presets(
        self,
        session: AsyncSession,
        tenant_id: uuid.UUID,
    ) -> list[RagPreset]:
        """Rétablit les 3 presets d'usine pour le domaine."""
        # 1. Vérification si documents indexés
        chunk_count_stmt = text("SELECT count(*) FROM document_chunks WHERE tenant_id = :t_id")
        chunk_res = await session.execute(chunk_count_stmt, {"t_id": str(tenant_id)})
        chunks_count = chunk_res.scalar() or 0
        if chunks_count > 0:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Impossible de réinitialiser les presets aux valeurs d'usine car des documents sont déjà indexés sur ce domaine.",
            )

        # 2. Suppression des presets actuels
        stmt_del = text("DELETE FROM rag_presets WHERE tenant_id = :t_id")
        await session.execute(stmt_del, {"t_id": str(tenant_id)})

        # 3. Réensemencement
        return await self.seed_factory_presets(session, tenant_id)


# Singleton pour injection
default_preset_service = PresetService()
