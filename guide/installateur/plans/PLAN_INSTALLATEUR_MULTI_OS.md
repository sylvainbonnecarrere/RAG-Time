# Plan d’Installation Multi-OS & One-Click — RAGTIME

> **Statut :** cadrage révisé après réserves du Tech Lead — validation requise
> **Pilote :** `AGENT_INSTALLATEUR` pour le diagnostic et le CLI
> **Governance :** `AGENT_TECH_LEAD`
> **Documents Faisant Autorité :** `architecture/01-architecture.md`, `architecture/03-backlog-agents.md`, `architecture/07-security-model.md`, `guide/GUIDE_COLLABORATION_AGENTS.md`, `guide/plans/PLAN_DEVOPS_QA.md`
> **Conformité :** TDD, idempotence, CI sans GPU, télémétrie réelle, secrets non exposés, invariants RLS/OpenAPI/SSE préservés

---

## 1. Objectif

Permettre une installation locale diagnostiquée et one-click avec :

1. une commande de diagnostic en lecture seule ;
2. une installation idempotente et reproductible ;
3. des profils CPU de base et GPU optionnel ;
4. des contrôles bloquants ou avertissements compréhensibles ;
5. une validation de la stack complète ;
6. un durcissement air-gap fail-closed avant toute promotion.

Le one-click ne doit pas masquer les dépendances matérielles. Il doit les mesurer, les expliquer et permettre un repli explicite.

## 2. Décisions du Tech Lead à appliquer

- Phase initiale : **Windows 11 x64/WSL2 et Linux x86_64**.
- macOS ARM64 sera traité dans une phase suivante après validation d’Ollama et de Compose.
- Windows 10, macOS Intel et ARM ne sont pas promis comme support initial.
- **Ollama natif** est le chemin initial, avec adaptateur OS et repli CPU.
- Ollama conteneurisé fait l’objet d’une US architecture séparée.
- La fiche Markdown `AGENT_INSTALLATEUR` définit un rôle ; elle ne crée pas un agent Studio exécutable.

## 3. Invariants à préserver

- Aucun développement ne commence sans cadrage validé et tests écrits avant l’implémentation.
- La CI reste exécutable sans GPU avec le mock Ollama déterministe.
- Les métriques restent issues de mesures réelles ; aucune télémétrie mockée n’est présentée comme réelle.
- Les invariants RLS, OpenAPI, SSE, citations et immutabilité des presets ne sont pas modifiés par ce chantier.
- Les conteneurs restent non-root et les secrets ne sont ni commités, ni loggés, ni copiés dans les images.
- Les scripts d’installation sont idempotents et préservent un `.env` existant sauf action explicite.
- Le bundle air-gap actuel est fail-open et incomplet ; son durcissement est traité en P0/P1, pas reporté après la documentation.

## 4. État des lieux et impacts

| Domaine | Constat actuel | Impact pour la cible |
|---|---|---|
| Scripts | `install/setup.ps1` et `scripts/start_local_stack.ps1` sont Windows-spécifiques | Des adaptateurs OS sont nécessaires, avec tests isolés |
| Ollama | Backend et worker appellent Ollama sur l’hôte via `host.docker.internal` | En mode natif, aucune réservation GPU Compose n’est pertinente |
| GPU | `docker-compose.override.yml` réserve NVIDIA automatiquement sur `backend` | La réservation doit être supprimée en natif ; un service dédié est requis en mode conteneurisé |
| Air-gap | `install_airgap.sh` continue sans `manifest.sha256` et le bundle ne contient pas toutes les images | Correction P0/P1 : fail-closed, images complètes et digests |
| Réseau | PostgreSQL, Redis, backend et frontend peuvent être publiés sur toutes les interfaces ; les scripts utilisent `--host=0.0.0.0` | Correction P0 : loopback par défaut et profils explicites |
| Secrets | Des valeurs par défaut existent et la génération peut exposer des valeurs | Correction P0 : génération complète sans défaut ni logs |
| Ressources | Les documents donnent des configurations différentes | Profils CPU/GPU mesurés avec modèle, contexte, concurrence et marge |
| Reproductibilité | `npm install`, dépendances Python non verrouillées et tags mutables | `npm ci`, verrouillage Python et digests pour l’air-gap |
| Tests Windows | `tests/scripts/test_setup_ps1.py` appelle `powershell.exe` et suppose un `.env` | Mocks, répertoires temporaires et marqueurs Windows explicites |

## 5. Cibles initiales

| Cible | Statut | Adaptateur et runtime |
|---|---|---|
| Windows 11 x64/WSL2 | Phase initiale | CLI Python + adaptateur Windows/WSL2, Docker Desktop, Ollama natif avec repli CPU |
| Linux x86_64 | Phase initiale | CLI Python + adaptateur Linux, Docker Engine, Ollama natif avec repli CPU |
| macOS ARM64 | Phase suivante | À valider après Ollama et Compose ; aucun support initial promis |

## 6. Architecture cible proposée

### 6.1 CLI installateur Python

Le CLI couvre le diagnostic et l’installation :

- détection OS, architecture, CPU, RAM, disque, GPU/VRAM, Docker, Node, Python, ports et Ollama ;
- rapport JSON stable et résumé lisible ;
- adaptateurs OS isolés ;
- codes de sortie distincts pour diagnostic, avertissement et erreur bloquante ;
- aucune modification en mode `--check`.

### 6.2 Docker Compose et GPU

- `AGENT_DEVOPS_QA` est responsable unique de Compose, CI et TNR.
- En Ollama natif, `docker-compose.override.yml` ne doit plus réserver de GPU.
- En Ollama conteneurisé, une US architecture séparée créera un service Ollama dédié avec réservation GPU optionnelle.
- La partie GPU de `US-INST-02` dépend donc de `US-INST-00` et `US-INST-04`.

### 6.3 Réseau et secrets — P0

- liaison `127.0.0.1` par défaut ;
- aucune publication hôte PostgreSQL/Redis sans profil explicite ;
- génération de tous les secrets requis, sans valeurs par défaut ni logs ;
- conservation du `.env` existant par défaut ;
- profil LAN ou VPS uniquement sur décision explicite.

### 6.4 Reproductibilité

- `npm ci` pour les dépendances JavaScript ;
- dépendances Python verrouillées avec un fichier de constraints ou lock adapté ;
- images épinglées par digest pour l’air-gap ;
- validation des versions Node, Python, Docker et Ollama dans la matrice supportée.

### 6.5 Ressources

- profil CPU de base pour la CI et les petites machines ;
- profil GPU optionnel ;
- seuils calculés avec modèle, contexte, concurrence et marge ;
- aucune valeur inventée et aucune télémétrie mockée n’est présentée comme réelle.

## 7. Découpage en phases

| Phase | Objectif | Livrable de sortie |
|---|---|---|
| P0 — Cadrage | Appliquer les décisions Tech Lead et valider le RACI | Plan validé et responsabilités uniques |
| P0 — Durcissement air-gap | **INST-08** — Manifest fail-closed, images complètes et digests. **Planifiée immédiatement après INST-00 et avant INST-03/INST-07** | Bundle air-gap validé et sécurisé |
| P0 — Diagnostic | Sonde multi-OS en lecture seule avec tests isolés | Rapport JSON + tests unitaires |
| P0 — Réseau, secrets | Corriger exposition, secrets, fail-open | Corrections P0 avec tests de sécurité |
| P1 — Installateur | Commandes check/install et adaptateurs OS | CLI idempotent et codes de sortie documentés |
| P1 — Ressources et Ollama | Profils CPU/GPU et chemin Ollama natif | Modèle de ressources validé |
| P1 — CI | Tests multi-OS avec marqueurs Windows | Matrice CI et tests portables |
| P2 — Documentation | **Mise à jour à chaque US** — Guides et handovers | Documentation consolidée (INST-06 comme consolidation finale uniquement) |
| P2 — Validation | Validation one-click finale | Preuves d’installation et relais final |

## 8. Stratégie de tests

1. Tests unitaires avec mocks et répertoires temporaires.
2. Tests d’idempotence et de préservation du `.env`.
3. Marqueurs Windows explicites ; aucun test ne suppose `powershell.exe` ou un `.env` présent sur tous les OS.
4. Commandes portables : `python -m pytest tests/scripts -q -m "not windows"` ; commande Windows séparée avec `-m windows`.
5. Tests sans Docker, sans Ollama, sans GPU, avec ports occupés et ressources insuffisantes.
6. Validation `docker compose config` pour chaque profil.
7. Tests air-gap : manifeste absent ou corrompu, images incomplètes, installation hors ligne et digests.
8. Réutilisation des TNR existants et nouveau numérotage validé par le Tech Lead.
9. Tests fonctionnels de non-régression sur les parcours tenant/domaine, upload/chunk et chat.
10. Livrable de recommandations et propositions en fin de chaque US, avec mise à jour de la documentation concernée.

## 9. Gouvernance et RACI par livrable

- `AGENT_INSTALLATEUR` : diagnostic et CLI uniquement.
- `AGENT_DEVOPS_QA` : Compose, CI et TNR uniquement.
- `AGENT_SECURITE` : réseau, secrets et air-gap.
- `AGENT_TECH_LEAD` : plan, backlog, arbitrages et handovers.
- `AGENT_IA_RAG` : consultation Ollama, modèles, contexte et VRAM.
- `AGENT_BACKEND` et `AGENT_FRONTEND` : consultation si leurs contrats sont impactés.

## 10. Points encore ouverts

- versions exactes de Windows 11, WSL2, Linux, Docker, Python, Node et Ollama ;
- seuils de ressources à mesurer avec modèle, contexte, concurrence et marge ;
- US architecture pour Ollama conteneurisé ;
- enregistrement de l’agent dans Studio, qui reste une prerequisite séparée ;
- VPS et production, hors périmètre initial.

## 11. Definition of Done du plan

- les réserves bloquantes du Tech Lead sont traitées dans le cadrage ;
- le RACI est unique par livrable ;
- les US détaillées incluent criticité, impacts, fichiers/comportements, tests et recommandations en fin d’US ;
- la documentation est mise à jour à chaque US et consolidée dans INST-06 ;
- l’enregistrement Studio n’est pas présenté comme déjà réalisé ;
- aucun code applicatif n’est modifié par le seul cadrage.
