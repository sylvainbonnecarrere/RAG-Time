# Handover Technique — Agent Backend vers Agent Frontend (Jalon 4)
## Livraison du Schéma Officiel `/openapi.json` & Préparation à la Régénération des Types (`npm run generate:api`)

> **Date :** 15 Décembre 2026  
> **Émetteur :** Agent Développeur Backend Senior  
> **Destinataire :** Agent Développeur Frontend Senior & QA  
> **Statut Global :** **159/159 tests Pytest validés (100%)**, **31/31 TNRs au vert (100%)**, `export_openapi.py --check` au vert, `ruff` 0 erreur, `mypy` 0 erreur sur 80 fichiers.

---

### 1. Livrables Fournis pour l'Étape 1 du Jalon 4

1. **Schéma Officiel Exporté :** [openapi.json](file:///c:/AITest/RAGTIME/RAG-Time/openapi.json) (à la racine du dépôt, également servi en HTTP sur `GET /openapi.json`).
   - **Standard :** OpenAPI `3.1.0` (`RAGTIME API v1.0.0`).
   - **Couverture :** **26 routes** et **40 schémas Pydantic v2** triés de manière déterministe.
2. **Script Autonome d'Export & Garde CI `TNR-01` :** [scripts/export_openapi.py](file:///c:/AITest/RAGTIME/RAG-Time/scripts/export_openapi.py)
   - `python scripts/export_openapi.py` régénère `/openapi.json` hors-ligne (sans PostgreSQL ni Ollama).
   - `python scripts/export_openapi.py --check` échoue immédiatement si le contrat sur disque diverge de FastAPI (**TNR-01**).
3. **Modèles SSE & Erreurs Typés :** [backend/app/models/chat.py](file:///c:/AITest/RAGTIME/RAG-Time/backend/app/models/chat.py)
   - `SSEStreamEvent` (union typée des 8 événements : `MessageStartedPayload`, `RetrievalStartedPayload`, `RetrievalCompletedPayload`, `GenerationStartedPayload`, `GenerationDeltaPayload`, `SourcesAvailablePayload`, `MessageCompletedPayload`, `MessageFailedPayload`).
   - `MessageSourceDTO` & `ChunkMetadataDTO` (scores cosinus/BM25/Cross-Encoder, `thermal_status`, `delta_top1`, `sha256_hash`).
   - `StructuredErrorDTO` (`code`, `message_user_safe`, `correlation_id`).
4. **Endpoints Utilitaires Désormais Typés :**
   - `GET /` $\to$ `RootStatusResponse`, `GET /health` $\to$ `HealthCheckResponse` ([backend/app/main.py](file:///c:/AITest/RAGTIME/RAG-Time/backend/app/main.py)).
   - `POST /api/v1/auth/logout` $\to$ `LogoutResponse`, `GET /api/v1/auth/me` $\to$ `CurrentUserResponse` ([backend/app/api/v1/endpoints/auth.py](file:///c:/AITest/RAGTIME/RAG-Time/backend/app/api/v1/endpoints/auth.py)).
5. **Tests de Contrat (`TNR-01`) :** [backend/tests/test_openapi_contract.py](file:///c:/AITest/RAGTIME/RAG-Time/backend/tests/test_openapi_contract.py) (5 tests PASS).

---

### 2. Guide & Points d'Attention pour l'Agent Frontend (`npm run generate:api`)

1. **Régénération des Types (`package.json` à compléter) :**
   - Ajouter `openapi-typescript` en `devDependencies` et le script `"generate:api": "openapi-typescript ./openapi.json -o ./src/contracts/openapi-generated.ts"` dans [package.json](file:///c:/AITest/RAGTIME/RAG-Time/package.json), puis conserver la façade [src/contracts/api-types.ts](file:///c:/AITest/RAGTIME/RAG-Time/src/contracts/api-types.ts) alignée sans casser les imports UI.
2. **Harmonisation des Champs Pydantic vs Prototypes `FetchApiClient` :**
   - Lors du raccordement réel de [src/services/apiClient.ts](file:///c:/AITest/RAGTIME/RAG-Time/src/services/apiClient.ts) :
     - **Login :** le backend attend `{"username", "password"}` sur `POST /api/v1/auth/login` (cookie HTTP-Only `TNR-13`), alors que le prototype front envoie `{ email, password }`.
     - **Création Tenant :** le backend attend `{ name, slug, category, system_prompt, ... }` sur `POST /api/v1/tenants`.
     - **Upload Document :** le backend expose `POST /api/v1/tenants/{tenant_id}/documents/upload` en **`multipart/form-data`** (`file`, `sha256`, `description`) — adapter `FetchApiClient.uploadDocument` (qui envoyait du JSON sur `/documents/upload`).
     - **Documents & Presets :** les routes documentaires sont sous `/api/v1/tenants/{tenant_id}/documents/*` ; les presets supportent à la fois `/api/v1/tenants/{tenant_id}/presets/*` et `/api/v1/presets/*` (avec header `X-Tenant-ID` obligatoire sous RLS).
3. **Endpoints Pas Encore Exposés par le Backend (à planifier si requis par l'UI complète) :**
   - Les routes suivantes appelées dans `FetchApiClient` ne figurent pas encore dans `/openapi.json` :
     - `GET /api/v1/chat/conversations` / `DELETE /api/v1/chat/conversations/*` (US-BACK-11)
     - `GET /api/v1/telemetry/cluster`
     - `GET /api/v1/tenants/{tenant_id}/export`
     - `GET /api/v1/documents/grouped-by-domain`, `GET /api/v1/jobs/{job_id}`, `GET /api/v1/chunks/{chunk_id}`.
   - Les endpoints actuellement prêts et contractuellement verrouillés sont ceux des 26 routes listées dans [openapi.json](file:///c:/AITest/RAGTIME/RAG-Time/openapi.json).
