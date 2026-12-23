# Handover J4-2 -> J4-3 : Contrats OpenAPI TypeScript & Adaptateurs Vers Raccordement Réel

> **Émetteur :** Agent Développeur Frontend UX/UI (`US-FRONT-01` / J4-2)  
> **Destinataire :** Agent Développeur Frontend UX/UI (`J4-3` — Raccordement réel `apiClient.ts` & `useSSEStream.ts`)  
> **Jalon :** Jalon 4 — Étape 2 -> Étape 3 (`guide/plans/PLAN_GENERAL_JALONNE.md`)  
> **Références :** [openapi.json](../../openapi.json) • [openapi-generated.ts](../../src/contracts/openapi-generated.ts) • [api-types.ts](../../src/contracts/api-types.ts) • [adapters.ts](../../src/contracts/adapters.ts)

---

## 1. Livrables Validés en J4-2 (`US-FRONT-01`)

1. **Outillage OpenAPI & Script NPM :**
   - `openapi-typescript` installé dans `devDependencies` (`package.json`).
   - Commande `"generate:api": "openapi-typescript ./openapi.json -o ./src/contracts/openapi-generated.ts"` opérationnelle.
2. **Source de Vérité Unique (`src/contracts/openapi-generated.ts`) :**
   - Générée directement depuis `./openapi.json` (26 routes, 40 schémas Pydantic v2 exportés par le Backend FastAPI).
3. **Types Dérivés (`src/contracts/api-types.ts`) :**
   - Exporte `OpenApiPaths`, `OpenApiSchemas` et les alias `OpenApi*` (`OpenApiTenantRead`, `OpenApiTenantCreate`, `OpenApiTenantUpdate`, `OpenApiRagPresetRead`, `OpenApiRagPresetCreate`, `OpenApiRagPresetUpdate`, `OpenApiRagPresetVersionCreate`, `OpenApiDocumentRead`, `OpenApiDocumentVersionRead`, `OpenApiDocumentUploadResponse`, `OpenApiDocumentScrapeRequest`, `OpenApiIngestionJobRead`, `OpenApiDryRunSimulationRequest`, `OpenApiDryRunSimulationResponse`, `OpenApiMessageSourceDTO`, `OpenApiChunkMetadataDTO`, `OpenApiSSEStreamEvent`, `ChatStreamRequest`, `StructuredErrorDTO`, `RootStatusResponse`, `HealthCheckResponse`, `LogoutResponse`, `CurrentUserResponse`).
   - `SSEEventType` et les 8 interfaces `*Payload` (`MessageStartedPayload` .. `MessageFailedPayload`) sont désormais directement dérivés de `OpenApiSchemas`.
4. **Adaptateurs Bidirectionnels Typés (`src/contracts/adapters.ts`) :**
   - `mapOpenApiTenantToDTO` / `mapTenantInputToCreate`
   - `mapOpenApiPresetToDTO` / `mapPresetInputToCreate` (inclut la conversion `fixed_sliding <-> sliding_window`, `semantic_markdown <-> markdown_sections`, parsing `Number(similarity_threshold)` et résolution `embedding_dim`)
   - `mapOpenApiDocumentToDTO`
   - `mapOpenApiSourceToDTO`
5. **Tests & UI Plans et Tests :**
   - `src/__tests__/contracts.test.ts` (5/5 validés)
   - `src/testing/inAppTestRunner.ts` (31/31 avec ajout du test `TNR-01`)
   - `src/components/FrontendProposalView.tsx`, `README.md`, `guide/plans/PLAN_FRONTEND.md`, `guide/plans/PLAN_GENERAL_JALONNE.md` mis à jour.

---

## 2. Points d'Attention pour J4-3 (`apiClient.ts` & `useSSEStream.ts`)

Lors du raccordement de `FetchApiClient` (`src/services/apiClient.ts`) et de `src/hooks/useSSEStream.ts` aux endpoints FastAPI réels :

1. **Auth (`POST /api/v1/auth/login`) :**
   - Utiliser `LoginRequest` (`{ username, password, tenant_id? }`) au lieu de `{ email, password }`.
2. **En-tête Multi-Tenant (`X-Tenant-ID`) :**
   - Routes `/api/v1/presets/*` et routes tenant-scoped : injecter systématiquement `X-Tenant-ID` ou utiliser les routes `/api/v1/tenants/{tenant_id}/...` listées dans `OpenApiPaths`.
3. **Tenants & Presets via `adapters.ts` :**
   - Utiliser `mapTenantInputToCreate` / `mapOpenApiTenantToDTO` et `mapPresetInputToCreate` / `mapOpenApiPresetToDTO` pour convertir entre les DTOs FastAPI stricts et les états React sans duplication de types.
4. **Upload Documentaire (`POST /api/v1/tenants/{tenant_id}/documents/upload`) :**
   - Utiliser `FormData` (`multipart/form-data`) au lieu de JSON, puis convertir la réponse `OpenApiDocumentUploadResponse` via `mapOpenApiDocumentToDTO`.
5. **Streaming SSE (`POST /api/v1/chat/stream`) :**
   - Envoyer `ChatStreamRequest` typé, supporter `Last-Event-ID`, et décoder les 8 événements `SSEEventType` + `StructuredErrorDTO` sur erreur HTTP/réseau.

---

## 3. Commandes de Vérification

```powershell
npm run generate:api
npm run lint
npm run build
python scripts/run_tnr_suite.py
```
