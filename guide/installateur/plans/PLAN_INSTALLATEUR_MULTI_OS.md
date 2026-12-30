# Plan d’Installation Multi-OS & One-Click — RAGTIME

> **Statut :** cadrage proposé — validation `AGENT_TECH_LEAD` requise
> **Pilote proposé :** `AGENT_INSTALLATEUR`, en collaboration avec `AGENT_DEVOPS_QA`
> **Governance :** `AGENT_TECH_LEAD`
> **Documents Faisant Autorité :**
> - `architecture/01-architecture.md`
> - `architecture/03-backlog-agents.md`
> - `architecture/07-security-model.md`
> - `guide/GUIDE_COLLABORATION_AGENTS.md`
> - `guide/plans/PLAN_DEVOPS_QA.md`
> **Conformité :** TDD, idempotence, CI sans GPU, télémétrie réelle, secrets non exposés, invariants RLS/OpenAPI/SSE préservés

---

## 1. Objectif

Permettre à un développeur de diagnostics puis d’installer RAGTIME sur Windows, macOS et Linux avec :

1. une commande de diagnostic en lecture seule ;
2. une installation idempotente et reproductible ;
3. des profils CPU et GPU explicites ;
4. des contrôles bloquants ou avertissements compréhensibles ;
5. une validation de la stack complète, pas seulement de ses prérequis ;
6. une compatibilité préservée avec la CI sans GPU et le packaging air-gap.

Le one-click ne doit pas masquer les dépendances matérielles. Il doit les mesurer, les expliquer et permettre un repli explicite.

## 2. Invariants à préserver

- Aucun développement ne commence sans cadrage validé et tests écrits avant l’implémentation.
- La CI reste exécutable sans GPU avec le mock Ollama déterministe.
- Les métriques et la télémétrie restent issues de mesures réelles.
- Les invariants RLS, OpenAPI, SSE, citations et immutabilité des presets ne sont pas modifiés par ce chantier.
- Les conteneurs restent non-root et les secrets ne sont ni commités, ni loggés, ni copiés dans les images.
- Les installations air-gap restent possibles ; toute évolution du bundle devra conserver la vérification d’intégrité fail-closed.
- Les scripts d’installation doivent être idempotents et préserver un `.env` existant sauf action explicite de l’utilisateur.

## 3. État des lieux et impacts

| Domaine | Constat actuel | Impact pour la cible |
|---|---|---|
| Scripts | `install/setup.ps1` et `scripts/start_local_stack.ps1` sont Windows-spécifiques | Le chemin d’installation ne peut pas être élargi sans adaptateurs multi-OS |
| Ollama | Les services backend et worker appellent Ollama sur l’hôte via `host.docker.internal` | L’inférence reste une dépendance externe à Docker Compose |
| GPU | `docker-compose.override.yml` réserve NVIDIA automatiquement sur `backend` | Les hôtes sans NVIDIA peuvent être bloqués et le GPU n’est pas rattaché au bon service d’inférence |
| Ressources | Les documents donnent des configurations minimales et serveur différentes | Les seuils doivent être recalculés par profil et par modèles sélectionnés |
| Configuration | Des valeurs par défaut et des ports internes sont publiés | La configuration locale doit être générée et les expositions réseau réduites par défaut |
| Reproductibilité | `npm install`, dépendances Python non verrouillées et tags d’images mutables | Les installations ne sont pas suffisamment reproductibles pour un one-click ou air-gap |
| Tests | Les tests d’installation existent mais dépendent de PowerShell et de l’environnement de la machine | La matrice multi-OS doit être outillée et hermétiquement testée |

## 4. Cibles à valider

La matrice exacte des versions sera arbitrée par le Tech Lead. Elle devra au minimum couvrir :

| Cible | Adaptateur attendu | Docker | Ollama |
|---|---|---|---|
| Windows 10/11 x64 | PowerShell compatibility + CLI Python | Docker Desktop | Natif ou conteneur selon profil validé |
| macOS Intel/ARM | CLI Python | Docker Desktop | Natif avec repli CPU documenté |
| Linux x86_64/ARM64 | CLI Python + shell | Docker Engine | Natif ou conteneur selon profil validé |

Les architectures ARM, le support WSL2 et les versions minimales de Docker, Python, Node et Ollama seront explicitement documentés plutôt que supposés.

## 5. Architecture cible proposée

### 5.1 CLI installateur Python multi-OS

Un CLI Python unique sera proposé pour :

- détecter l’OS, l’architecture, le CPU, la RAM, le disque, le GPU/VRAM, Docker, Node, Python, les ports et Ollama ;
- produire un rapport JSON stable et un résumé lisible ;
- exécuter les actions d’installation via des adaptateurs OS ;
- retourner des codes de sortie distincts pour diagnostic, avertissement et erreur bloquante ;
- ne jamais modifier le système en mode `--check`.

Les commandes Windows spécifiques seront isolées dans des adaptateurs, jamais dispersées dans la logique métier de l’installateur.

### 5.2 Docker Compose et profils

La configuration de base devra être le chemin le plus portable. Les variations seront exprimées par des profils ou fichiers explicites :

- profil de base : PostgreSQL, Redis, backend, worker et frontend ;
- profil développement : hot reload et accès loopback ;
- profil GPU : réservation NVIDIA uniquement sur le service d’inférence concerné ;
- profil air-gap : réutilisation des artefacts existants sans téléchargement runtime.

Le fichier `docker-compose.override.yml` ne doit plus activer implicitement le GPU. Les ports PostgreSQL et Redis ne doivent pas être publiés sur l’hôte lorsque tous les services sont dans Compose.

### 5.3 Stratégie Ollama

Deux options seront comparées avant implémentation :

1. **Ollama natif :** moins de refonte, installation et vérification par adaptateur OS, modèles sur l’hôte ;
2. **Ollama conteneurisé :** orchestration plus uniforme, volumes de modèles et GPU à gérer, macOS et NVIDIA à traiter explicitement.

La recommandation de cadrage est de conserver Ollama natif comme chemin initial, avec un adaptateur dédié, puis d’évaluer le conteneur dans une itération séparée.

### 5.4 Configuration, secrets et réseau

- génération des secrets nécessaires au premier lancement ;
- absence de valeurs secrètes dans `.env.example`, les logs et les images ;
- conservation du `.env` existant par défaut ;
- liaison loopback par défaut pour les services locaux ;
- profil LAN ou VPS uniquement sur décision explicite ;
- validation des variables requises avant tout démarrage.

### 5.5 Diagnostic ressources

Le diagnostic distinguera :

- **Bloquant :** OS non supporté, Docker absent ou injoignable, dépendances impératives absentes, ports impossibles à utiliser, ressources insuffisantes pour démarrer ;
- **Avertissement :** GPU absent, modèle absent, performances CPU dégradées, ressources juste au-dessus du seuil ;
- **Information :** versions détectées, profils disponibles et commandes de vérification.

## 6. Découpage en phases

| Phase | Objectif | Livrable de sortie |
|---|---|---|
| P0 — Cadrage | Valider le plan, la matrice OS, la stratégie Ollama et les profils ressources | Plan validé et décisions arbitrées |
| P1 — Diagnostic | Implémenter la sonde multi-OS en lecture seule et ses tests | Rapport JSON + tests unitaires |
| P2 — Corrections universelles | GPU opt-in, réseau loopback, configuration et scripts multi-OS | Compose et scripts corrigés avec tests |
| P3 — Installateur | Implémenter les commandes check/install et les adaptateurs OS | CLI idempotent et codes de sortie documentés |
| P4 — Ressources et Ollama | Consolider les profils CPU/GPU et la stratégie Ollama | Modèle de ressources validé et profils testés |
| P5 — CI et documentation | Ajouter les tests multi-OS et mettre à jour les guides | Matrice CI et documentation à jour |
| P6 — Validation one-click | Valider le parcours complet sur chaque OS supporté | Preuves d’installation et handover final |

## 7. Modèle de ressources

Les seuils ne seront pas copiés entre `install/install.md` et `architecture/01-architecture.md` sans mesure.

- **Disque :** images Docker + modèles Ollama + volumes PostgreSQL/Redis + dépendances npm/pip + workspace et sauvegardes ;
- **RAM :** OS + Docker + PostgreSQL + Redis + backend/worker + frontend + modèles et contexte Ollama ;
- **VRAM :** poids du modèle + cache de contexte + embeddings + index vectoriel, selon le profil choisi ;
- **CPU :** distinction entre installation, démarrage et inférence soutenue.

Chaque profil devra publier ses hypothèses de calcul et ses marges de sécurité. Les valeurs non mesurées seront marquées « à mesurer », jamais présentés comme des garanties.

## 8. Stratégie de tests

1. Tests unitaires du CLI avec répertoires temporaires et commandes simulées.
2. Tests d’idempotence et de préservation du `.env`.
3. Tests des cas sans Docker, sans Ollama, sans GPU, avec ports occupés et ressources insuffisantes.
4. Validation `docker compose config` pour chaque profil.
5. Tests d’intégration sur Windows, macOS et Linux selon les runners disponibles.
6. Réutilisation des TNR existants : `TNR-SETUP-01`, `TNR-DOCKER-01`, `TNR-DOCKER-02`, `TNR-CI-01` et `TNR-10`.
7. Nouveaux identifiants TNR à numéroter uniquement après validation du backlog.

## 9. Gouvernance

- `AGENT_TECH_LEAD` valide le plan et arbitre les points ouverts ;
- `AGENT_INSTALLATEUR` pilote l’installateur avec `AGENT_DEVOPS_QA` pour l’implémentation et les tests ;
- `AGENT_SECURITE` valide secrets, exposition réseau et compatibilité air-gap ;
- `AGENT_IA_RAG` est consulté pour Ollama, les modèles, le contexte et la VRAM ;
- `AGENT_BACKEND` est consulté pour les migrations et la readiness ;
- `AGENT_FRONTEND` est consulté uniquement si les scripts npm ou le build sont affectés.

## 10. Points ouverts à arbitrer

- matrice exacte des OS, architectures et versions supportées ;
- Ollama natif ou conteneurisé comme chemin initial ;
- conservation ou dépréciation du script PowerShell ;
- profils CPU/GPU et seuils de ressources ;
- périmètre des verrouillages de dépendances et des images ;
- place des VPS et de l’air-gap dans une itération ultérieure.

## 11. Definition of Done du plan

- les points ouverts sont arbitrés ou explicitement reportés ;
- le backlog d’épics est validé ;
- la sélection des agents et le séquencement sont acceptés ;
- les tests avant implémentation sont planifiés ;
- aucun code applicatif n’est modifié par le seul cadrage.
