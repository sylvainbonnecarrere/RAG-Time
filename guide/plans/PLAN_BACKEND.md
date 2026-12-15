# Plan de Création Backend — RAGTIME (2026)

> **Agent Responsable :** Développeur Backend Senior (FastAPI / SQLModel / Alembic / ARQ)  
> **Documents Faisant Autorité :** `architecture/01-architecture.md`, `architecture/03-backlog-agents.md`, `architecture/07-security-model.md`, `guide/GUIDE_COLLABORATION_AGENTS.md`, `architecture/specifications/Recommandations.md`, `architecture/specifications/SPECIFICATION_FONCTIONNELLE_PAR_ECRAN.md`  
> **Conformité & Rigueur :** Principes SOLID, Architecture Hexagonale, Tests Unitaires (Pytest async), BDD/TDD, Row-Level Security (RLS) et Tests de Non-Régression (TNR)

---

## 1. Principes Directeurs & Invariants Backend

1. **Architecture Hexagonale Stricte :** Séparation étanche entre les contrôleurs REST/SSE (Adapters primaires), le domaine métier (Services/Actions), les modèles (SQLModel) et les ports secondaires d'infrastructure (PostgreSQL pgvector, Redis ARQ, Ollama).
2. **Isolation Cryptographique & Multi-Tenant (RLS Native) :**
   - Toute table multi-tenant (`documents`, `document_versions`, `document_chunks`, `audit_logs`, `rag_presets`) est protégée par PostgreSQL Row-Level Security via `current_setting('app.current_tenant_id', true)::uuid = tenant_id`.
   - Zéro requête SQL sans injection préalable du contexte de session du tenant.
   - Encapsulation transactionnelle stricte avec `RESET app.current_tenant_id;` pour neutraliser le risque de fuite de contexte sur le pool de connexions `asyncpg`.
3. **Contrat SSE Standardisé :**
   - L'endpoint `/api/v1/chat/conversations/{id}/stream` émet les 8 événements normalisés (`message.started` à `message.completed`).
   - Prise en charge obligatoire de l'en-tête `Last-Event-ID` pour la reprise sans doublon de token.
4. **Ingestion Asynchrone Découplée (ARQ / Redis) :**
   - Toute opération d'extraction, nettoyage ou chunking lourd est déléguée aux workers ARQ asynchrones sans bloquer l'Event Loop ASGI FastAPI.
5. **Garantie d'Immutabilité TNR-18 (Double Barrière) :**
   - Barrière 1 : Service Pydantic refusant la modification d'un preset si `document_chunks` contient des données pour ce tenant (`409 Conflict`).
   - Barrière 2 : Trigger PostgreSQL `BEFORE UPDATE ON rag_presets` bloquant toute écrasement in-place.

---

## 2. Découpage en User Stories Backend (US-BACK-01 à US-BACK-12)

---

### Jalon BDD & Socle de Sécurité RLS (Priorité 1)

#### US-BACK-01 : Schéma Relationnel Initial, Extensions & Migrations Alembic
- **Contexte & Enjeu :** La persistance relationnelle et vectorielle souveraine de RAGTIME repose sur PostgreSQL 16 avec l'extension `pgvector`. Les structures doivent garantir l'intégrité référentielle, le versioning immuable des documents (TNR-03) et l'indexation HNSW ultra-rapide des vecteurs 768d (nomic-embed-text).
- **Tâche PR :** `feat(db): initialize postgres schema with pgvector extension, sqlmodel models, and deterministic alembic migrations`
- **Pattern & SOLID :** *Single Responsibility Principle*, *Data Mapper / ORM Pattern*, *Repository Pattern*.
- **Contrats & DTOs Pydantic v2 (backend/app/models/) :**
  - `tenants.py` : `Tenant`, `TenantCreate`, `TenantRead`, `TenantUpdate`
  - `documents.py` : `Document`, `DocumentVersion`, `DocumentRead`, `DocumentVersionRead`
  - `chunks.py` : `DocumentChunk`, `DocumentChunkRead`, `ChunkMetadata`
  - `presets.py` : `RagPreset`, `RagPresetCreate`, `RagPresetRead`, `RagPresetUpdate`
  - `audit.py` : `QueryLog`, `QueryLogCreate`, `QueryLogRead`
- **Critères d'Acceptation (Format Gherkin) :**
  ```gherkin
  Fonctionnalité: Initialisation du schéma de données et extensions vectorielles
    Scénario: Application de la migration initiale Alembic
      Étant donné une base de données PostgreSQL 16 vierge
      Quand la migration Alembic upgrade head est exécutée
      Alors les extensions "vector", "uuid-ossp", "pg_trgm" sont activées
      Et les tables "tenants", "documents", "document_versions", "document_chunks", "rag_presets", "query_logs" existent
      Et l'index HNSW "idx_chunks_embedding_hnsw" est créé sur document_chunks(embedding vector_cosine_ops)
      Et l'index GIN "idx_chunks_metadata_gin" est créé sur document_chunks(metadata)
  ```
- **Tests Préalables (TDD - Pytest) :**
  - `backend/tests/test_db_schema.py` : Vérifie la structure des modèles SQLModel, types de colonnes, contraintes CHECK et relations.
  - `backend/tests/test_alembic_migrations.py` : Validation de l'idempotence des commandes `upgrade` et `downgrade` Alembic.

#### US-BACK-02 : Activation et Enrôlement de la Row-Level Security (RLS) Multi-Tenant & Gestion du Pooling
- **Contexte & Enjeu :** L'isolation multi-tenant de RAGTIME doit être inviolable au niveau SQL via Row-Level Security (TNR-02). Dans un pool de connexions asynchrones (`asyncpg`), la variable de session `app.current_tenant_id` risque d'être conservée si la connexion est réutilisée pour un autre tenant. Un protocole d'assainissement absolu (`RESET app.current_tenant_id`) est obligatoire, associé à une notification HTTP `X-Tenant-Session-Reset: true`.
- **Tâche PR :** `feat(security-rls): enforce postgres row-level security policies across all tenant tables with safe connection pool reset`
- **Pattern & SOLID :** *Defense-in-Depth*, *Fail-Safe Default Pattern*, *Unit of Work Pattern*.
- **Contrats & DTOs Pydantic v2 :**
  - `tenant_context.py` : ContextManager `async with tenant_session(tenant_id):`
  - Middleware `TenantContextMiddleware` capturant `X-Tenant-ID` et gérant les en-têtes de réponse.
- **Critères d'Acceptation (Format Gherkin) :**
  ```gherkin
  Fonctionnalité: Étanchéité cryptographique et RLS multi-tenant
    Scénario: Tentative de lecture cross-tenant sous politique RLS
      Étant donné deux tenants "Tenant-Alpha" et "Tenant-Beta" disposant chacun de documents indexés
      Quand une requête SQL SELECT est exécutée sous le contexte "Tenant-Alpha"
      Alors seuls les enregistrements de "Tenant-Alpha" sont renvoyés
      Et zéro chunk ou document de "Tenant-Beta" n'est accessible

    Scénario: Assainissement obligatoire du pool de connexions
      Étant donné une session asynchrone empruntée pour "Tenant-Alpha"
      Quand la session est fermée ou restituée au pool asyncpg
      Alors la commande "RESET app.current_tenant_id" est systématiquement invoquée
      Et toute réutilisation de la connexion sans nouveau tenant_id échoue ou renvoie 0 ligne
  ```
- **Tests Préalables (TDD - Pytest) :**
  - `backend/tests/test_rls_isolation.py` : Insertion croisée de documents et chunks sur deux tenants, vérification de l'étanchéité totale des requêtes `SELECT`.
  - `backend/tests/test_connection_pool_reset.py` : Vérifie que le gestionnaire de session exécute bien le `RESET` et transmet l'en-tête de détection.

#### US-BACK-03 : Trigger SQL et Contrainte d'Immutabilité du Preset (TNR-18)
- **Contexte & Enjeu :** L'invariant mathématique TNR-18 impose qu'un preset de chunking/embedding rattaché à un domaine possédant déjà au moins un document vectorisé soit scellé. Toute tentative de modification in-place des paramètres fondamentaux (`embedding_model`, `chunk_size`, `chunk_overlap`) doit être rejetée de façon déterministe par un trigger PostgreSQL et par la couche applicative.
- **Tâche PR :** `feat(db-trigger): implement postgresql immutability trigger on rag_presets table for TNR-18`
- **Pattern & SOLID :** *Immutability Pattern*, *Database Invariant Enforcement*, *Two-Phase Validation*.
- **Contrats & Exceptions :**
  - Exception SQL PostgreSQL : `CANNOT_MODIFY_FROZEN_PRESET`
  - Exception HTTP FastAPI : `HTTP 409 Conflict` avec code d'erreur `FROZEN_PRESET_VIOLATION`
- **Critères d'Acceptation (Format Gherkin) :**
  ```gherkin
  Fonctionnalité: Scellement immuable des Presets RAG (TNR-18)
    Scénario: Modification d'un preset sur un domaine vierge
      Étant donné un preset sur un tenant sans aucun document vectorisé (COUNT(document_chunks) == 0)
      Quand l'administrateur met à jour chunk_size ou similarity_threshold
      Alors la mise à jour est acceptée et enregistrée

    Scénario: Tentative de modification in-place d'un preset sur domaine alimenté
      Étant donné un preset sur un tenant possédant au moins un document vectorisé (COUNT(document_chunks) > 0)
      Quand l'utilisateur tente de modifier embedding_model, chunk_size ou chunk_overlap
      Alors le trigger SQL trg_freeze_preset_on_ingested_docs lève l'exception "CANNOT_MODIFY_FROZEN_PRESET"
      Et l'API REST FastAPI retourne un code 409 Conflict
  ```
- **Tests Préalables (TDD - Pytest) :**
  - `backend/tests/test_preset_immutability.py` : Test direct du trigger SQL et de la couche service avec domaines vierges vs alimentés.
  - `scripts/tnr_definitions.py` (TNR-18) : Exécution conjointe dans la suite de non-régression globale.

---

### Jalon Ingestion Asynchrone & Workers ARQ (Priorité 2)

#### US-BACK-04 : Endpoint d'Upload Documentaire & File d'Attente Redis / ARQ [STATUT : VALIDÉ (JALON 2)]
- **User Story :** En tant qu'utilisateur téléversant des documents, je veux un endpoint `POST /api/v1/tenants/{tenant_id}/documents/upload` qui réceptionne le fichier multipart, calcule et valide le SHA-256 côté serveur, enregistre le document en statut `pending`, gère le versionnage incrémental immuable v+1 (TNR-03) et enrôle un job d'ingestion dans Redis / ARQ.
- **Tâche PR :** `feat(ingestion-api): multipart upload endpoint with sha256 checksum and ARQ job dispatching`
- **Pattern & SOLID :** *Command Pattern*, *Producer-Consumer Pattern*.
- **Critères d'Acceptation :**
  - Validation des types MIME et extensions autorisées (.pdf, .md, .txt, .sql).
  - Calcul et vérification du checksum SHA-256 serveur/client.
  - Incrémentation automatique de version $v+1$ en cas d'homonymie sans écrasement (`TNR-03`).
  - Enrôlement asynchrone dans Redis / ARQ (`arq:queue`) avec `job_id` UUID v4.
  - Réponse HTTP 202 Accepted avec `DocumentUploadResponse` (`document` et `job`).
- **Tests Préalables & Preuve de Validation :**
  - `backend/tests/test_upload_endpoint.py` : 4 tests validant l'upload nominal 202, le versionnage $v+1$ (TNR-03), le rejet d'extensions non autorisées et le contrôle d'intégrité SHA-256.
  - Implémentation : [backend/app/api/v1/endpoints/documents.py](file:///c:/AITest/RAGTIME/RAG-Time/backend/app/api/v1/endpoints/documents.py), [backend/app/models/documents.py](file:///c:/AITest/RAGTIME/RAG-Time/backend/app/models/documents.py) et [backend/app/core/worker.py](file:///c:/AITest/RAGTIME/RAG-Time/backend/app/core/worker.py).

#### US-BACK-05 : Endpoint d'Ingestion Web & Scraper Trafilatura 2.0 Sécurisé [STATUT : VALIDÉ (JALON 2)]
- **User Story :** En tant qu'utilisateur important un article web, je veux soumettre une URL sur `POST /api/v1/tenants/{tenant_id}/documents/scrape` pour lancer l'extraction Trafilatura avec protection anti-SSRF bloquante immédiate et conversion en Markdown tabulaire.
- **Tâche PR :** `feat(web-scrape): secure Trafilatura extraction endpoint with anti-SSRF filter and markdown table formatting`
- **Pattern & SOLID :** *Adapter Pattern*, *Defensive Programming*.
- **Critères d'Acceptation :**
  - Filtrage anti-SSRF bloquant en entrée d'API : rejet strict de loopback (`127.0.0.1`, `localhost`), plages privées RFC 1918 et cloud metadata (`169.254.169.254`).
  - Création du document `html_url` et version v1 avec hash initial de l'URL.
  - Enrôlement asynchrone dans ARQ avec exécution de la chaîne Trafilatura 2.0 (`favor_precision=True`), assainissement déterministe NFC et découpage.
  - Réponse HTTP 202 Accepted avec `DocumentUploadResponse`.
- **Tests Préalables & Preuve de Validation :**
  - `backend/tests/test_scrape_endpoint.py` : 8 tests validant l'URL externe sûre (HTTP 202) et le blocage formel de 7 vecteurs d'attaques SSRF (HTTP 400).
  - Invariants `TNR-26` et `TNR-27` préservés.
  - Implémentation : [backend/app/api/v1/endpoints/documents.py](file:///c:/AITest/RAGTIME/RAG-Time/backend/app/api/v1/endpoints/documents.py) et [backend/app/core/anti_ssrf.py](file:///c:/AITest/RAGTIME/RAG-Time/backend/app/core/anti_ssrf.py).

#### US-BACK-06 : Worker ARQ d'Ingestion (Extraction, Nettoyage NFC, Chunking & Indexation pgvector)
- **User Story :** En tant que worker asynchrone ARQ, je veux dépiler les tâches d'ingestion et exécuter séquentiellement le nettoyage déterministe (Unicode NFC, éradication d'invisibles), le découpage selon la stratégie du preset actif, le calcul des embeddings nomic-embed et l'insertion par lots dans `document_chunks`.
- **Tâche PR :** `feat(arq-worker): complete ingestion pipeline worker with clean, chunk, embed, and batch insert`
- **Pattern & SOLID :** *Pipeline Pattern*, *Observer Pattern* (mise à jour de progression Redis).
- **Critères d'Acceptation :**
  - Progression mise à jour dans Redis : `extracting` $\to$ `cleaning` $\to$ `chunking` $\to$ `embedding` $\to$ `indexing` $\to$ `completed`.
  - Insertion SQL par lots (batch size de 100 chunks) pour préserver les performances de l'index HNSW.
  - Gestion résiliente des exceptions avec mise à jour du statut `failed` et message d'erreur sécurisé.
- **Tests Préalables (TDD - Pytest) :**
  - `test_arq_worker_pipeline.py` : Exécution complète du worker sur un corpus de test avec vérification du nombre de chunks insérés.
  - `tnr_cleaning_invisibles.py` (TNR-27) : Vérification de l'absence de caractères de contrôle dans les chunks en base.

#### US-BACK-07 : Endpoint de Simulation Dry-Run Pré-Indexation [STATUT : VALIDÉ (JALON 2)]
- **User Story :** En tant qu'analyste RAG, je veux appeler `POST /api/v1/tenants/{tenant_id}/documents/dry-run` pour prévisualiser en direct le nombre de chunks, l'estimation de tokens et l'empreinte VRAM pgvector sans persistance en base de données.
- **Tâche PR :** `feat(dry-run-api): in-memory pre-indexing dry run simulation endpoint`
- **Pattern & SOLID :** *Command Pattern* (idempotence sans effet de bord).
- **Critères d'Acceptation :**
  - Exécution du pipeline en mémoire vive pure sans appel SQL `INSERT` (`TNR-29`).
  - Calcul de l'estimation mémoire VRAM : $\text{raw\_bytes} = \text{chunks} \times 768 \times 4$ octets, $\text{hnsw\_bytes} = \text{round}(\text{raw\_bytes} \times 1.5)$, $\text{total\_vram} = \text{raw\_bytes} + \text{hnsw\_bytes}$.
  - Validation bloquante de l'invariant `chunk_overlap < chunk_size / 2` (`TNR-28`).
  - Restitution paginée des 3 premiers chunks générés (`DryRunChunkPreviewDTO`).
- **Tests Préalables & Preuve de Validation :**
  - `backend/tests/test_dry_run_endpoint.py` : 3 tests validant la structure nominale 200 OK, l'absence absolue de persistance en base (COUNT(document_chunks) == 0 et COUNT(documents) == 0 - TNR-29), et le rejet d'overlap non conforme (TNR-28).
  - Invariants `TNR-28` et `TNR-29` validés à 100%.
  - Implémentation : [backend/app/api/v1/endpoints/documents.py](file:///c:/AITest/RAGTIME/RAG-Time/backend/app/api/v1/endpoints/documents.py) et [backend/app/models/documents.py](file:///c:/AITest/RAGTIME/RAG-Time/backend/app/models/documents.py).

---

### Jalon API REST, Recherche Hybride & Streaming SSE (Priorité 3)

#### US-BACK-08 : Moteur de Recherche Hybride PostgreSQL (Full-Text BM25 + pgvector Cosine RRF)
- **User Story :** En tant qu'utilisateur posant une question, je veux que le backend exécute conjointement la recherche vectorielle dense HNSW et la recherche textuelle plein texte PostgreSQL (`tsvector`), puis fusionne les rangs selon l'algorithme RRF ($k=60$) pour remonter les chunks les plus pertinents.
- **Tâche PR :** `feat(retrieval): hybrid search engine with pgvector dense cosine and full-text BM25 RRF fusion`
- **Pattern & SOLID :** *Strategy Pattern*, *Composite Pattern*.
- **Critères d'Acceptation :**
  - Requête vectorielle dense : `SELECT id, content, embedding <=> :query_vec AS cosine_dist FROM document_chunks ORDER BY cosine_dist LIMIT :top_k*2;`
  - Requête lexicale sparse : `SELECT id, ts_rank(to_tsvector('french', content), plainto_tsquery('french', :query)) AS rank_sparse FROM document_chunks ...;`
  - Calcul déterministe de la formule : $RRF(d) = \frac{1}{60 + r_{dense}} + \frac{1}{60 + r_{sparse}}$.
  - Élimination des doublons et réordonnancement Top-K certifié.
- **Tests Préalables (TDD - Pytest) :**
  - `test_rrf_fusion.py` : Vérification mathématique de la fusion des rangs et du repêchage de termes rares.
  - `tnr_rrf_consistency.py` (TNR-07) : Test de non-régression sur la formule mathématique.

#### US-BACK-09 : Contrôleur de Streaming SSE Réel (`/api/v1/chat/conversations/{id}/stream`) [VALIDÉ]
- **User Story :** En tant qu'interface conversationnelle, je veux consommer un flux Server-Sent Events (SSE) émettant les 8 événements normalisés avec transport des citations thermiques, métriques TTFT et tolérance aux micro-coupures via `Last-Event-ID`.
- **Tâche PR :** `feat(sse-streaming): production SSE controller with 8 standardized events and reconnection support`
- **Pattern & SOLID :** *Observer / Reactive Stream Pattern*, *FSM*.
- **Critères d'Acceptation :**
  - Émission ordonnée : `message.started` $\to$ `retrieval.started` $\to$ `retrieval.completed` $\to$ `sources.available` $\to$ `generation.started` $\to$ `generation.delta` $\to$ `message.completed`.
  - Prise en charge de `Last-Event-ID` pour reprise de flux sans duplication de mots.
  - Calcul et transmission des métriques d'inférence réelles (`ttft_ms`, `tokens_per_second`).
  - Annulation propre du stream en cas de déconnexion client (`asyncio.CancelledError`).
  - Garde éthique anti-hallucination sur domaine vierge `doc_count == 0` (TNR-09 : `message.failed` avec `ERR_EMPTY_DOMAIN`).
  - Persistance automatique de la télémétrie dans `query_logs` sous RLS active.
- **Tests Préalables (TDD - Pytest) :**
  - `backend/tests/test_sse_stream.py` : Validation des 4 tests nominaux, garde éthique, reconnexion Last-Event-ID et endpoint conversationnel (4/4 PASS).
  - Non-régression globale : 135/135 tests Pytest PASS (100%), 31/31 TNRs validés (100%).

#### US-BACK-10 : CRUD des Presets Nommés par Domaine & Sélecteur par Défaut (TNR-31) [VALIDÉ]
- **User Story :** En tant qu'administrateur de domaine, je veux créer, consulter, nommer librement mes presets de retrieval (Top-K, seuil cosinus, Cross-Encoder), désigner le preset par défaut et récupérer les 3 presets d'usine lors de la création d'un domaine.
- **Tâche PR :** `feat(presets-api): named preset lifecycle management, default preset selection, and factory presets seeding`
- **Pattern & SOLID :** *Repository Pattern*, *Factory Pattern*, *Service Pattern* (`backend/app/services/preset_service.py`).
- **Critères d'Acceptation :**
  - Initialisation automatique des 3 presets types lors de la création d'un tenant (« Équilibré et standard » actif par défaut).
  - Endpoints hiérarchiques `/api/v1/tenants/{id}/presets/*` (`PUT .../set-default`, `POST .../version`, `POST .../reset-factory`) et endpoints directs compatibles frontend `/api/v1/presets/*` avec isolation RLS stricte (`X-Tenant-ID` ou `?tenant_id=`).
  - Support de noms libres personnalisés sans suffixe de versioning rigide, versionnage immuable v+1 (TNR-05), double barrière TNR-18, validation TNR-28 (`overlap < size / 2`) et gardes de suppression (preset actif / unique preset).
- **Tests Préalables (TDD - Pytest) :**
  - `backend/tests/test_preset_management.py` : 8/8 scénarios validés (seeding usine, noms libres, commutation atomique, révision v+1 TNR-05, gardes de suppression, isolation RLS routes directes TNR-02, reset usine, validation TNR-28).
  - Non-régression globale : 143/143 tests Pytest PASS (100%), `ruff` & `mypy` 0 erreur, 31/31 TNRs validés (100%).

#### US-BACK-11 : Endpoints de Gestion & Purge des Conversations Antérieures
- **User Story :** En tant qu'utilisateur du chat, je veux lister, récupérer, exporter et purger mes conversations antérieures de façon sécurisée par domaine via l'API.
- **Tâche PR :** `feat(conversations-api): conversation sessions management, search, restore, and bulk purge endpoints`
- **Pattern & SOLID :** *Unit of Work Pattern*, *Audit Logger*.
- **Critères d'Acceptation :**
  - `GET /api/v1/chat/conversations` (filtrage par tenant, recherche mot-clé).
  - `DELETE /api/v1/chat/conversations/{id}` et `DELETE /api/v1/chat/conversations/purge-all`.
  - Purge en cascade des messages et des citations rattachées.
- **Tests Préalables (TDD - Pytest) :**
  - `test_conversations_api.py` : Vérification du cycle de vie et de la purge sécurisée.
  - `tnr_saved_conversations.py` (TNR-21) : Validation de l'intégrité de restauration.

#### US-BACK-12 : Cycle de Vie Sécurisé du Tenant & Guard de Dernier Domaine (TNR-10)
- **User Story :** En tant qu'administrateur, je veux créer, configurer et supprimer un domaine obsolète avec purge en cascade immédiate de tous ses documents et vecteurs pgvector, tout en étant bloqué si je tente de supprimer l'unique domaine restant.
- **Tâche PR :** `feat(tenants-lifecycle): domain management with cascade purge and last-tenant safety guard`
- **Pattern & SOLID :** *Fail-Safe Guard Pattern*, *Unit of Work*.
- **Critères d'Acceptation :**
  - Rejet avec code `400 Bad Request` et code `CANNOT_DELETE_LAST_TENANT` si `tenants.length <= 1`.
  - Purge complète des `documents`, `document_chunks` (libération mémoire HNSW) et `rag_presets` lors d'une suppression validée.
- **Tests Préalables (TDD - Pytest) :**
  - `test_tenant_delete_guard.py` : Tentative de suppression du dernier domaine levant une erreur 400.
  - `tnr_domain_delete_guard.py` (TNR-10) : Non-régression sur le blocage de sécurité.

#### US-BACK-OPENAPI (Jalon 4) : Export Officiel du Contrat `/openapi.json` & Garde CI `TNR-01` [VALIDÉ]
- **User Story :** En tant qu'architecture Frontend/Backend contract-first, je veux exporter un schéma `/openapi.json` officiel déterministe typant 100 % des endpoints REST et des 8 trames d'événements SSE, vérifié automatiquement contre toute dérive binaire (`TNR-01`).
- **Tâche PR :** `feat(openapi): export official /openapi.json contract with typed SSE/auth/health schemas and TNR-01 drift check`
- **Pattern & SOLID :** *Single Source of Truth*, *Contract-First Testing*.
- **Livrables :**
  - [backend/app/models/chat.py](file:///c:/AITest/RAGTIME/RAG-Time/backend/app/models/chat.py) (`SSEEventType`, `ChunkMetadataDTO`, `MessageSourceDTO`, 8 payloads SSE, `SSEStreamEvent`, `StructuredErrorDTO`).
  - [backend/app/main.py](file:///c:/AITest/RAGTIME/RAG-Time/backend/app/main.py) (`RootStatusResponse`, `HealthCheckResponse`, `generate_openapi_schema()`) et [backend/app/api/v1/endpoints/auth.py](file:///c:/AITest/RAGTIME/RAG-Time/backend/app/api/v1/endpoints/auth.py) (`LogoutResponse`, `CurrentUserResponse`).
  - [scripts/export_openapi.py](file:///c:/AITest/RAGTIME/RAG-Time/scripts/export_openapi.py) (export hors-ligne canonique et mode `--check` pour CI) $\to$ [openapi.json](file:///c:/AITest/RAGTIME/RAG-Time/openapi.json) (`26` routes, `40` schémas).
  - [backend/tests/test_openapi_contract.py](file:///c:/AITest/RAGTIME/RAG-Time/backend/tests/test_openapi_contract.py) : 5/5 tests PASS (`159/159` Pytest global, `ruff` & `mypy` 0 erreur sur 80 fichiers, `31/31` TNRs).

---

## 3. Matrice de Couverture des Tests de Non-Régression (TNR Backend)

| ID TNR | Périmètre Backend | Règle d'Or Bloquante |
|---|---|---|
| **TNR-01** | Schéma OpenAPI | Rétrocompatibilité binaire des DTOs Pydantic |
| **TNR-02** | RLS Multi-Tenant | Zéro fuite SQL inter-tenants avec politique RLS active |
| **TNR-03** | Versionnage Documentaire | Incrémentation immuable en version $v+1$ sans écrasement |
| **TNR-06** | Résilience SSE | Reprise fluide du streaming avec `Last-Event-ID` |
| **TNR-07** | Fusion Hybride RRF | Application exacte de la formule $1/(60+r)$ |
| **TNR-08** | Garde Dernier Domaine | Interdiction de suppression du dernier espace de travail |
| **TNR-09** | Anti-Hallucination | Rejet formel d'inférence si `doc_count == 0` |
| **TNR-10** | Vérité Télémétrique | Métriques instrumentées réelles (TTFT, tokens/s, VRAM) |
| **TNR-18** | Immutabilité Presets | Verrouillage scellé (Pydantic + Trigger SQL) si documents indexés |
| **TNR-26** | Extraction Trafilatura | Élimination intégrale du boilerplate web en mode Précision |
| **TNR-27** | Nettoyage Déterministe | Éradication des caractères invisibles et normalisation NFC |
| **TNR-28** | Invariants Chunking | Ratio overlap < size / 2 validé par schéma |
| **TNR-29** | Dry-Run Pré-Indexation | Zéro persistance en base lors de la simulation |
| **TNR-31** | Presets Nommés | Synchronisation et affectation de preset par défaut par tenant |

---

## 4. Synthèse des Jalons Backend & État d'Avancement

| Jalon Backend | Périmètre Métier & Sécurité | User Stories Couvertes | Statut |
|---|---|---|---|
| **Jalon 1 (Priorité 1)** | **Persistance Relationnelle & Vectorielle, RLS Multi-Tenant, Trigger TNR-18 & Socle API REST** | **US-BACK-01, US-BACK-02, US-BACK-03, US-BACK-10 (socle), US-BACK-12 (TNR-08)** | **Terminé & Validé** |
| **Jalon 2 (Priorité 2)** | **Pipeline d'Ingestion Documentaire, Trafilatura & Workers ARQ** | **US-BACK-04, US-BACK-05, US-BACK-06, US-BACK-07** | **Terminé & Validé** |
| **Jalon 3 (Priorité 3)** | **Moteur de Recherche Hybride RRF, Re-ranking, Streaming SSE & Presets** | **US-BACK-08, US-BACK-09, US-BACK-10** | **Terminé & Validé** |
| **Jalon 4 (Étape 1)** | **Export Officiel `/openapi.json` & Non-Régression TNR-01** | **US-BACK-OPENAPI (26 routes, 40 schémas SSE/REST)** | **Terminé & Validé (159/159 Pytest OK, 31/31 TNR OK)** |

