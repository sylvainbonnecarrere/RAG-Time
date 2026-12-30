# Handover J4-3 -> J4-4 : Raccordement Réel `apiClient.ts` & `useSSEStream.ts` Vers Validation In-App

> **Émetteur :** Agent Développeur Frontend UX/UI (J4-3)  
> **Destinataire :** Agent Frontend / QA (J4-4 — Exécution des 32 tests sur `LiveTestConsole.tsx`)  
> **Jalon :** Jalon 4 — Étape 3 -> Étape 4 (`guide/plans/PLAN_GENERAL_JALONNE.md`)  
> **Références :** [apiClient.ts](../../src/services/apiClient.ts) • [sseParser.ts](../../src/contracts/sseParser.ts) • [useSSEStream.ts](../../src/hooks/useSSEStream.ts) • [vite.config.ts](../../vite.config.ts)

---

## 1. Livrables Validés en J4-3

1. **Parseur SSE W3C dédié ([src/contracts/sseParser.ts](../../src/contracts/sseParser.ts)) :**
   - `SseStreamParser` + `readSseResponseStream` reconstruisent les trames `id:` / `event:` / `data:` fragmentées (LF/CRLF) et valident les 8 événements `SSEEventType` d'OpenAPI.
2. **Client HTTP & SSE Production ([src/services/apiClient.ts](../../src/services/apiClient.ts)) :**
   - Factory `createApiClient()` pilotée par `VITE_API_MODE=real|memory` (`memory` par défaut, `real` -> `FetchApiClient(VITE_API_BASE_URL || '/api/v1')`).
   - `FetchApiClient` raccordé aux routes exactes de `/openapi.json` avec `credentials: 'include'` (cookies HTTP-Only `TNR-13`), injection systématique de `X-Tenant-ID`, parsing d'erreurs `StructuredErrorDTO` :
     - Auth : `POST /auth/login` (`LoginRequest` `{ username, password }`), `POST /auth/logout`, `GET /auth/me`
     - Tenants : `GET/POST /tenants`, `PUT/DELETE /tenants/{id}`
     - Presets : `/tenants/{id}/presets*`, `PUT .../set-default`, `POST .../version`, `POST .../reset-factory`
     - Documents : `GET /tenants/{id}/documents`, `POST /tenants/{id}/documents/upload` en **`FormData` multipart**, `POST .../scrape`, `POST .../dry-run`, `DELETE .../documents/{id}`
     - Chat SSE : `POST /chat/stream` et `POST /chat/conversations/{id}/stream` avec `ChatStreamRequest`, `Last-Event-ID`, `AbortSignal` et lecture native `ReadableStream`.
3. **Hooks & Contextes Branchés :**
   - [useSSEStream.ts](../../src/hooks/useSSEStream.ts) unifie la FSM sur le réducteur des 8 événements OpenAPI, délègue à `apiClient.streamChat` en mode `real`, convertit `sources.available` via `mapOpenApiSourceToDTO` et gère `message.failed`.
   - [AuthContext.tsx](../../src/context/AuthContext.tsx) transmet le mot de passe à `login`, restaure la session `/auth/me` en mode `real` et appelle `logout()`.
   - [useDocumentUploader.ts](../../src/hooks/useDocumentUploader.ts) transmet `rawFile: file` pour l'upload multipart réel.
   - [vite.config.ts](../../vite.config.ts) configure le proxy `/api` et `/health` vers `VITE_BACKEND_ORIGIN || http://localhost:8000`.
4. **Tests Validés :**
   - Unitaires J4 (`contracts.test.ts` + `sseParser.test.ts` + `fetchApiClient.test.ts`) : **12/12 PASS**
   - Harnais In-App (`src/testing/inAppTestRunner.ts`) : **32/32 PASS** (ajout `TNR-06-WIRE`)
   - Suite TNR Python (`scripts/run_tnr_suite.py`) : **31/31 PASS**

---

## 2. Points pour J4-4 (`LiveTestConsole.tsx` & Vérification UI)

- Démarrer le frontend et ouvrir l'onglet **Plans et Tests** pour exécuter `LiveTestConsole.tsx` (`32/32` tests attendus au vert).
- Note sur les endpoints V1.2 non encore présents dans `/openapi.json` (`getJobStatus`, `deleteDocumentVersion`, `getClusterTelemetry`, `exportTenantSovereign`, `getChunkDetail`, `getTenantChunks`) : `FetchApiClient` retourne soit un repli sûr (`null`/`[]`), soit une erreur explicite indiquant le jalon backend requis (Jalon 5 / `US-BACK-11`).
