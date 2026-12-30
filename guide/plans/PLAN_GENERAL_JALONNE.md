JALON 1 : SOCLE BDD, MIGRATIONS & ISOLATION MULTI-TENANT RLS (Semaine 1)
├── DevOps : Script setup.ps1 Windows + docker-compose.dev.yml (Postgres pgvector + Redis)
├── Backend : Schéma SQLModel, extensions vector/pgcrypto, migrations Alembic (US-BACK-01)
├── Sécurité : Politiques RLS PostgreSQL (US-SEC-01) + Hachage Argon2id (US-SEC-02)
└── Backend : Trigger d'immutabilité vectorielle TNR-18 (US-BACK-03)
    └── JALON DE VALIDATION : Tests Pytest RLS & TNR-02 / TNR-18 au vert.

JALON 2 : PIPELINE D'INGESTION, TRAFILATURA & WORKERS ARQ (Semaine 2)
├── Sécurité : Filtre de validation anti-SSRF déterministe (US-SEC-04)
├── IA/RAG : Extraction Trafilatura 2.0 (US-IA-01) + Nettoyage NFC & invisibles (US-IA-02)
├── IA/RAG : Chunker multi-stratégies avec overlap < size/2 et fil d'Ariane (US-IA-03)
├── Backend : Endpoints Upload & Web-Scrape + Queue Redis/ARQ (US-BACK-04, 05)
└── IA/Backend : Simulateur Dry-Run en mémoire sans persistance (US-BACK-07, US-IA-08)
    └── JALON DE VALIDATION : Tests TNR-26, TNR-27, TNR-28, TNR-29 au vert.

JALON 3 : MOTEUR VECTORIEL HYBRIDE RRF & STREAMING SSE FASTAPI (Semaine 3) [VALIDÉ]
├── IA/RAG : Indexation pgvector HNSW 768d nomic-embed (US-IA-04) [VALIDÉ]
├── IA/RAG : Recherche hybride Dense/Sparse BM25 + Algorithme RRF k=60 (US-IA-05) [VALIDÉ]
├── IA/RAG : Re-ranking Cross-Encoder bge-reranker et calcul Δ Top-1 (US-IA-06) [VALIDÉ]
├── Backend : Contrôleur SSE /stream avec 8 événements et Last-Event-ID (US-BACK-09) [VALIDÉ]
├── Backend : Presets nommés par domaine et initialisation usine (US-BACK-10) [VALIDÉ]
└── IA/RAG : Inférence locale Ollama Llama 3.2:3B sans pensée simulée & Guardrail Éthique (US-IA-07 [VALIDÉ], US-IA-09 [VALIDÉ])
    └── JALON DE VALIDATION : Tests TNR-04, TNR-06, TNR-07, TNR-09, TNR-10, TNR-25, TNR-31 au vert (154/154 Pytest, 31/31 TNR).

JALON 4 : RACCORDEMENT FRONTEND RÉEL & VALIDATION IN-APP (Semaine 4) [VALIDÉ]
├── Backend : Export du schéma officiel /openapi.json [VALIDÉ]
├── Frontend : Régénération des types TypeScript (npm run generate:api) [VALIDÉ]
├── Frontend : Raccordement direct d'apiClient.ts et useSSEStream.ts aux endpoints réels [VALIDÉ]
├── Backend (AGENT_BACKEND) : Extraction texte PDF réelle via PyMuPDF (fitz) à l'ingestion & correctif CleaningResult ARQ (US-BACK-13) [VALIDÉ]
├── DevOps (AGENT_DEVOPS_QA) : Configuration .env réel (VITE_API_MODE=real, /api/v1) & script de démarrage local unifié FastAPI + ARQ + Vite (US-DEVOPS-11) [VALIDÉ]
├── Frontend (AGENT_FRONTEND) : Suivi polling ARQ post-upload, transmission presetId SSE, sync TenantContext & comptes démo backend (US-FRONT-36) [VALIDÉ]
└── Frontend/QA : Exécution des 32 tests sur LiveTestConsole.tsx & validation E2E locale réelle (Upload -> ARQ/pgvector -> Chat sourcé) [VALIDÉ]
    └── JALON DE VALIDATION : 100% des tests validés (32/32 in-app, 31/31 TNR) + flux E2E réel vérifié sur PostgreSQL/pgvector, Redis/ARQ et Ollama.

JALON 5 : INDUSTRIALISATION AIR-GAP, TÉLÉMÉTRIE MLOPS & CI/CD (Semaine 5)
├── DevOps : Workflow GitHub Actions avec tests CI sans GPU (US-DEVOPS-03, 04)
├── DevOps : Scraper Prometheus /metrics (TTFT, tokens/s, VRAM) et Alertes (US-DEVOPS-06, 07)
├── Sécurité : Scans statiques SAST (Bandit, Trivy, TruffleHog) (US-SEC-10)
└── DevOps : Bundle Air-Gap hors-ligne (tarballs Docker + modèles GGUF) (US-DEVOPS-08, 10)
    └── JALON FINAL : Déploiement souverain validé sur serveur isolé.

---

### Instruction d'Exécution & User Stories d'Activation Locale (Clôture Jalon 4)

> **Instruction pour l'Agent Responsable :**
> Pour clore le **Jalon 4**, l'agent en charge (rôle combiné **Backend / Frontend / DevOps**, sous contrôle `AGENT_BACKEND`, `AGENT_FRONTEND` et `AGENT_DEVOPS_QA`) doit garantir qu'un utilisateur démarrant l'application localement dispose d'un pipeline **100% réel de bout en bout** (sans réponse fixture mockée) : téléversement d'un document dans un domaine $\rightarrow$ découpage et vectorisation asynchrone ARQ/pgvector $\rightarrow$ interrogation du Chat RAG sourcé avec citations issues exclusivement de ce document.
> Toutes les modifications doivent respecter l'approche TDD (tests Pytest / unitaires / TNR au vert), conserver un mode démo explicite (`npm run dev:mock`), puis mettre à jour documentation et suite de tests après validation.

#### US-BACK-13 : Extraction Texte PDF Réelle (`PyMuPDF` / `fitz`) à l'Ingestion Multipart
- **Agent Responsable :** `AGENT_BACKEND` (`guide/agents/AGENT_BACKEND.md`)
- **Objectif :** Éviter le décodage binaire `latin-1` brut sur les fichiers `.pdf` dans `POST /api/v1/tenants/{tenant_id}/documents/upload` (`backend/app/api/v1/endpoints/documents.py`).
- **Critères d'Acceptation :**
  - Détection de l'extension `.pdf` et extraction structurée du texte page par page via `fitz` (PyMuPDF), avec préservation de repères de pagination `[Page N]`.
  - Fallback propre et erreur 422/400 explicite si le PDF est corrompu ou chiffré sans texte extractible.
  - Test unitaire Pytest validant l'extraction d'un vrai PDF généré en mémoire vers des chunks textuels exploitables.

#### US-DEVOPS-11 : Environnement Local Unifié (`VITE_API_MODE=real`) & Lanceur Full-Stack
- **Agent Responsable :** `AGENT_DEVOPS_QA` (`guide/agents/AGENT_DEVOPS_QA.md`)
- **Objectif :** Éliminer toute bascule involontaire sur `MemoryApiClient` en local et démarrer en une commande l'ensemble API + Worker + Frontend.
- **Critères d'Acceptation :**
  - `.env` (et `.env.example`) configurés avec `VITE_API_MODE=real` et `VITE_API_BASE_URL=/api/v1` (acheminé par le proxy Vite `/api` $\rightarrow$ `http://localhost:8000` avec cookies HTTP-Only same-origin).
  - Script `scripts/start_local_stack.ps1` (et scripts npm `dev:mock` / `dev:real`) vérifiant Postgres/Redis/Ollama, exécutant `alembic upgrade head`, puis lançant `uvicorn app.main:app`, `arq app.core.worker.WorkerSettings` et Vite (`:3000`).

#### US-FRONT-36 : Confort E2E Réel (Polling ARQ, `presetId` SSE & Comptes Démo Backend)
- **Agent Responsable :** `AGENT_FRONTEND` (`guide/agents/AGENT_FRONTEND.md`)
- **Objectif :** Synchroniser l'état visuel d'indexation documentaire, les paramètres RAG du chat et les identifiants de test rapides avec le backend réel.
- **Critères d'Acceptation :**
  - `useDocumentUploader.ts` rafraîchit périodiquement `getDocuments(tenantId)` en mode `real` après un `202 Accepted` jusqu'au passage effectif du document à `indexed` (`total_chunks > 0`).
  - `SourcedChatView.tsx` transmet `{ presetId: activePreset?.id }` à `startStream(...)` afin que la requête `/api/v1/chat/stream` applique bien le `top_k` et `similarity_threshold` du preset sélectionné.
  - `AuthLoginView.tsx` propose en 1 clic les comptes réellement reconnus par `backend/app/api/v1/endpoints/auth.py` (`admin@ragtime.local`, `auditeur@ragtime.local` avec mot de passe pré-rempli en dev local).
