# Handover Technique — Clôture du Jalon 3 (IA/RAG & Backend) vers Jalon 4 (Raccordement Frontend & OpenAPI)

> **Date :** 8 Décembre 2026  
> **Émetteur :** Agent Ingénieur IA & RAG Souverain (en relais avec l'Agent Backend)  
> **Destinataires :** Agent Backend (Export `/openapi.json`) & Agent Frontend / QA (Jalon 4)  
> **Statut Global :** **154/154 tests Pytest validés (100%)**, **31/31 TNRs au vert (100%)**, `ruff` 0 erreur, `mypy` 0 erreur sur 78 fichiers sources.

---

### 1. Synthèse des Derniers Livrables de Clôture du Jalon 3 (US-IA-07 & US-IA-09)

Avec la validation de l'**US-IA-07** et de l'**US-IA-09**, la totalité du **Jalon 3** (vectorisation pgvector HNSW, recherche hybride BM25 + RRF $k=60$, re-ranking Cross-Encoder `bge-reranker-base`, streaming SSE W3C, CRUD Presets nommés, inférence Ollama Llama 3.2:3B et guardrails éthiques) est opérationnelle de bout en bout.

#### A. US-IA-07 : Connecteur LLM Local Ollama sans Pensée Simulée (`TNR-10`)
* **Contrats du domaine :** [backend/app/domain/ports/llm_generator.py](file:///c:/AITest/RAGTIME/RAG-Time/backend/app/domain/ports/llm_generator.py)
  - `GroundedPromptBuilder` : compose le `Tenant.system_prompt` métier stocké en base avec la directive RAGTIME d'ancrage strict (`[Document, p.X]`, consigne de silence hors contexte).
  - `ThinkingTagStreamFilter` : automate à états finis (FSM) en streaming supprimant à la volée `<think>...</think>` et `<thought>...</thought>` (y compris fragmentés entre deltas), tout en préservant les expressions mathématiques légitimes (`p < 0.05`).
  - `validate_sovereign_llm_url` : verrouillage *Zéro Appel Externe* rejetant tout domaine cloud tiers.
* **Adaptateur Ollama & Métriques :** [backend/app/infrastructure/rag/ollama_llm.py](file:///c:/AITest/RAGTIME/RAG-Time/backend/app/infrastructure/rag/ollama_llm.py)
  - Streaming NDJSON (`/api/generate`), mesure réelle du TTFT (`perf_counter`), exploitation des compteurs natifs (`eval_count`, `eval_duration`), alimentation directe des sondes Prometheus (`record_ttft`, `record_tokens_per_sec`, `update_service_health`).
  - Fallback déterministe CI/Air-Gap sans GPU ancré dynamiquement sur les citations `[Document, p.X]` du prompt.
* **Banc d'essai TDD :** [backend/tests/test_ollama_streaming.py](file:///c:/AITest/RAGTIME/RAG-Time/backend/tests/test_ollama_streaming.py) (6 tests PASS).

#### B. US-IA-09 : Guardrail Éthique Anti-Hallucination (`TNR-09`)
* **Contrats du domaine :** [backend/app/domain/ports/guardrail.py](file:///c:/AITest/RAGTIME/RAG-Time/backend/app/domain/ports/guardrail.py)
  - `EthicalGuardrailPort`, `GuardrailStatus`, `GuardrailAction`, `GuardrailDecision`.
* **Adaptateur Guardrail :** [backend/app/infrastructure/rag/ethical_guardrail.py](file:///c:/AITest/RAGTIME/RAG-Time/backend/app/infrastructure/rag/ethical_guardrail.py) (`SovereignEthicalGuardrailAdapter`)
  - **Barrière Pré-Retrieval (`check_domain_readiness`) :** vérifie sous isolation RLS (`app.current_tenant_id`) les compteurs `documents` et `document_chunks`. Bloque immédiatement si `doc_count == 0` avant toute vectorisation ou appel LLM avec `{"status": "no_documents_indexed", "action": "upload_required", "error_code": "ERR_EMPTY_DOMAIN"}` (ou `no_chunks_indexed` / `indexing_in_progress` si l'ingestion ARQ est encore en cours).
  - **Barrière Post-Retrieval (`check_grounded_context`) :** si 0 fragment pertinent ne ressort du retrieval hybride + reranker, court-circuite l'appel LLM et délivre une abstention factuelle déterministe.
* **Orchestrateur SSE :** [backend/app/services/chat_stream_service.py](file:///c:/AITest/RAGTIME/RAG-Time/backend/app/services/chat_stream_service.py)
* **Banc d'essai TDD :** [backend/tests/test_empty_domain_guard.py](file:///c:/AITest/RAGTIME/RAG-Time/backend/tests/test_empty_domain_guard.py) (5 tests PASS).

---

### 2. Insights & Points Critiques pour le Jalon 4 (Raccordement Frontend Réel)

1. **Consommation réelle du flux SSE dans `src/hooks/useSSEStream.ts` :**
   - Les endpoints backend `POST /api/v1/chat/stream` et `POST /api/v1/chat/conversations/{conversation_id}/stream` émettent des trames W3C exactes (`id: evt-N`, `event: <name>`, `data: <json>`).
   - Lors de la reconnexion réseau, transmettre l'en-tête HTTP `Last-Event-ID: evt-N` pour reprendre au-delà de l'index `N` sans duplication (`TNR-06`).
   - Sur `event: message.failed`, exploiter désormais `data.error_code` (`ERR_EMPTY_DOMAIN` / `ERR_NO_INDEXED_CHUNKS`), `data.status` (`no_documents_indexed` / `no_chunks_indexed`) et `data.action` (`upload_required` / `indexing_in_progress`) pour guider l'utilisateur vers l'écran d'ingestion (`TNR-09`).
   - Lorsqu'un domaine est alimenté (`doc_count > 0`) mais qu'une requête est hors-corpus (`chunks_found == 0`), le backend n'appelle pas le LLM et streame une abstention certifiée via `generation.delta` + `message.completed` (prévoir un affichage fluide même quand `sources` est vide).

2. **Isolation RLS sur les routes directes `/api/v1/presets/*` (Rappel TNR-02) :**
   - La base PostgreSQL applique strictement `FORCE ROW LEVEL SECURITY` avec le rôle applicatif `ragtime_app` (`NOBYPASSRLS`).
   - Toutes les routes directes `/api/v1/presets/{id}...` exigent impérativement le contexte tenant via le header **`X-Tenant-ID`** (déjà injecté par `FetchApiClient.getHeaders()`) ou `?tenant_id=<uuid>`. Sans contexte tenant, l'API retourne `400 Bad Request` ; avec un `X-Tenant-ID` d'un autre domaine, la RLS retourne `404 Not Found`.

3. **Synchronisation des Contrats OpenAPI (Première action du Jalon 4) :**
   - Avant le branchement complet de `FetchApiClient`, exporter `/openapi.json` depuis l'application FastAPI et vérifier la correspondance exacte des champs entre `ChatStreamRequest`, `RagPresetRead` / `RagPresetVersionCreate`, `SourcesAvailablePayload` (`metadata.thermal_status`, `metadata.delta_top1`, `metadata.sha256_hash`) et `src/contracts/api-types.ts`.

4. **Observabilité & Télémétrie (`TNR-10`) :**
   - Les métriques réelles `ragtime_ttft_seconds`, `ragtime_tokens_per_second`, `ragtime_tenant_queries_total{tenant_id,status}` et `ragtime_service_health{service}` sont désormais alimentées dynamiquement à chaque requête sur `/metrics`.
