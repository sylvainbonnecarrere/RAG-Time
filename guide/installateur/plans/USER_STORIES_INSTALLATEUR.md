# User Stories Détaillées — Installateur RAGTIME

> **Statut :** propositions révisées après réserves du Tech Lead
> **Pilote diagnostic/CLI :** `AGENT_INSTALLATEUR`
> **Compose/CI/TNR :** `AGENT_DEVOPS_QA`
> **Réseau/secrets/air-gap :** `AGENT_SECURITE`
> **Lecture :** chaque US indique criticité, impact, fichiers/comportements à surveiller et tests associés

---

## Niveaux de Criticité

- **P0 — Bloquante :** risque de sécurité, de perte de données ou d’installation impossible.
- **P1 — Majeure :** nécessaire pour un one-click fiable et multi-OS.
- **P2 — Importante :** nécessaire pour l’industrialisation et la validation finale.

## US-INST-00 — Cadrage et Arbitrages

- **Criticité :** P0 — bloquante pour tous les autres chantiers.
- **Impact :** sans arbitrage, les agents peuvent implémenter des choix incompatibles sur l’OS, Ollama, l’air-gap ou le RACI.
- **Agent responsable :** `AGENT_TECH_LEAD`, avec `AGENT_INSTALLATEUR` et `AGENT_DEVOPS_QA`.
- **Fichiers / comportements à surveiller :** `guide/installateur/`, matrice OS initiale, Ollama natif, RACI et priorité air-gap.
- **Tests proposés :** revue de cohérence, vérification des liens et validation explicite des décisions Tech Lead.
- **Critères d’acceptation :** Windows 11 x64/WSL2 et Linux x86_64 initial, macOS ultérieur, Ollama natif, RACI unique et air-gap P0.
- **Dépendances :** aucune.
- **Livrable :** recommandations et propositions d’arbitrage consignées dans le plan validé.

## US-INST-01 — Sonde Diagnostic Multi-OS

- **Criticité :** P0 — bloquante pour une installation sûre.
- **Impact :** un diagnostic incomplet peut provoquer des échecs tardifs, des installations partielles ou des modifications inutiles.
- **Agent responsable :** `AGENT_INSTALLATEUR`, avec consultation `AGENT_IA_RAG`.
- **Fichiers / comportements à surveiller :** futures sondes dans `install/`, adaptateurs OS, rapport JSON, codes de sortie et absence d’écriture en mode check.
- **Tests proposés :** mocks et répertoires temporaires, OS simulés, Docker/Ollama absents, ports occupés, ressources insuffisantes, GPU absent et marqueurs Windows.
- **Tests fonctionnels/non-régression :** le mode check ne modifie aucun tenant ou document et ne dégrade aucun parcours existant.
- **Critères d’acceptation :** rapport JSON stable, lecture seule garantie et aucun test dépendant de `powershell.exe` ou d’un `.env` présent.
- **Dépendances :** US-INST-00.
- **Livrable :** recommandations et propositions sur les prérequis et les blocages détectés.

## US-INST-02 — Réseau, Secrets, Configuration et Reproductibilité

- **Criticité :** P0 — bloquante pour la sécurité et la reproductibilité.
- **Impact :** une exposition sur toutes les interfaces, des secrets par défaut ou des dépendances non verrouillées peuvent exposer ou bloquer les installations.
- **Agent responsable :** `AGENT_SECURITE` pour réseau/secrets ; `AGENT_DEVOPS_QA` pour Compose.
- **Fichiers / comportements à surveiller :** `docker-compose.yml`, `docker-compose.override.yml`, `.env.example`, `package.json`, scripts npm, `--host=0.0.0.0`, publication PostgreSQL/Redis et génération des secrets.
- **Tests proposés :** liaison `127.0.0.1`, absence de publication hôte PostgreSQL/Redis sans profil, absence de secrets par défaut ou dans les logs, `npm ci`, verrouillage Python et `docker compose config`.
- **Tests fonctionnels/non-régression :** les parcours tenant/domaine, upload/chunk et chat restent isolés et fonctionnels après durcissement réseau.
- **Critères d’acceptation :** réseau et secrets en P0, reproductibilité concrète et GPU conditionnel à la décision Ollama de US-INST-00/US-INST-04.
- **Dépendances :** US-INST-00 ; US-INST-04 pour la partie GPU uniquement.
- **Livrable :** recommandations et propositions sur les profils réseau sécurisés et la gestion des secrets.

## US-INST-03 — CLI Installateur Multi-OS

- **Criticité :** P1 — majeure pour le one-click.
- **Impact :** sans CLI unifié, chaque OS conserve un parcours manuel différent et les codes de sortie peuvent être trompeurs.
- **Agent responsable :** `AGENT_INSTALLATEUR`, avec consultation `AGENT_DEVOPS_QA`.
- **Fichiers / comportements à surveiller :** `install/`, adaptateurs Windows/WSL2 et Linux x86_64, commandes check/install, idempotence et readiness complète.
- **Tests proposés :** installation répétée, préservation du `.env` avec mocks, dépendances manquantes, codes de sortie et tests sur la matrice initiale.
- **Tests fonctionnels/non-régression :** le parcours tenant → upload/chunk → chat est validé après installation.
- **Critères d’acceptation :** une commande de diagnostic et une commande d’installation documentées, avec stack complète validée sur Windows 11 x64/WSL2 et Linux x86_64.
- **Dépendances :** US-INST-01 et US-INST-02.
- **Livrable :** recommandations et propositions sur l’ergonomie et la fiabilité du CLI.

## US-INST-04 — Profils Ressources et Ollama

- **Criticité :** P1 — majeure pour éviter les installations non utilisables.
- **Impact :** des seuils mal calculés peuvent causer des OOM, des téléchargements impossibles ou de mauvaises performances.
- **Agent responsable :** `AGENT_INSTALLATEUR`, avec expertise `AGENT_IA_RAG`.
- **Fichiers / comportements à surveiller :** `install/install.md`, `architecture/01-architecture.md`, configuration Ollama, `scripts/verify_backend_readiness.py`, profils CPU/GPU et métriques réelles.
- **Tests proposés :** calcul disque/RAM/VRAM avec modèle, contexte, concurrence et marge, modèle absent, repli CPU, GPU présent/absent et cohérence avec TNR-10.
- **Critères d’acceptation :** profil CPU de base, GPU optionnel, Ollama natif initial et aucune valeur inventée ; aucune télémétrie mockée n’est présentée comme réelle.
- **Dépendances :** US-INST-00 et US-INST-01.
- **Livrable :** recommandations et propositions sur les profils de ressources et la stratégie Ollama.

## US-INST-05 — CI Multi-OS et Qualité

- **Criticité :** P1 — majeure pour éviter les régressions multi-OS.
- **Impact :** sans matrice de tests, les corrections Windows-only peuvent réapparaître sans être détectées.
- **Agent responsable :** `AGENT_DEVOPS_QA`, avec consultation `AGENT_INSTALLATEUR`.
- **Fichiers / comportements à surveiller :** `.github/workflows/ci.yml`, `.github/workflows/test.yml`, tests d’installateur et disponibilité Docker par runner.
- **Tests proposés :** actionlint, jobs sur la matrice initiale, Compose config, mock Ollama sans GPU et marqueurs Windows explicites.
- **Tests fonctionnels/non-régression :** la CI exécute réellement les tests et échoue sur toute régression.
- **Critères d’acceptation :** tests portables avec mocks/répertoires temporaires et aucun test dépendant implicitement d’un GPU.
- **Dépendances :** US-INST-03.
- **Livrable :** recommandations et propositions sur la couverture CI et les tests manquants.

## US-INST-06 — Documentation et Handovers

- **Criticité :** P2 — importante pour la maintenabilité.
- **Impact :** une documentation obsolète peut faire réutiliser de mauvais prérequis ou contourner les invariants.
- **Agent responsable :** `AGENT_TECH_LEAD`, avec `AGENT_INSTALLATEUR` et `AGENT_DEVOPS_QA`.
- **Fichiers / comportements à surveiller :** `install/install.md`, `guide/installateur/`, `guide/handovers/`, liens relatifs et commandes pytest portables.
- **Tests proposés :** vérification automatique des liens, revue croisée et contrôle des marqueurs Windows dans les commandes documentées.
- **Critères d’acceptation :** guides à jour à chaque US, RACI clair et aucune affirmation non vérifiée présentée comme validée.
- **Dépendances :** aucune pour la mise à jour continue ; consolidation finale après US-INST-03, US-INST-04 et US-INST-05.
- **Livrable :** recommandations et propositions de documentation et de handovers.

## US-INST-07 — Validation One-Click Finale

- **Criticité :** P2 — importante pour la promotion.
- **Impact :** une validation prématurée peut masquer des failles air-gap ou des régressions multi-OS.
- **Agent responsable :** `AGENT_DEVOPS_QA`, avec revue `AGENT_SECURITE`.
- **Fichiers / comportements à surveiller :** parcours complet, healthchecks, documentation finale et preuves multi-OS.
- **Tests proposés :** installation de bout en bout sur la matrice initiale et non-régression TNR après US-INST-08.
- **Critères d’acceptation :** parcours one-click prouvé après durcissement air-gap, sans régression.
- **Dépendances :** US-INST-06 et US-INST-08.
- **Livrable :** recommandations et propositions avant promotion.

## US-INST-08 — Durcissement Air-Gap Fail-Closed

- **Criticité :** P0 — bloquante pour toute promotion air-gap. Planifiée immédiatement après INST-00 et avant INST-03/INST-07.
- **Impact :** l’absence de manifeste ou d’images complètes peut permettre une installation hors ligne invalide ou nécessiter des téléchargements impossibles.
- **Agent responsable :** `AGENT_SECURITE`, avec implémentation `AGENT_DEVOPS_QA`.
- **Fichiers / comportements à surveiller :** `artifacts/dist-airgap-test/install_airgap.sh`, `scripts/package_airgap.py`, `manifest.sha256`, images PostgreSQL/Redis/backend/frontend et digests.
- **Tests proposés :** manifeste absent ou corrompu bloquant, images incomplètes bloquantes, digests épinglés, installation hors ligne et absence de téléchargement runtime.
- **Tests fonctionnels/non-régression :** installation hors ligne sans téléchargement, puis parcours tenant → upload/chunk → chat sans régression.
- **Critères d’acceptation :** fail-closed sur manifeste et images, bundle complet avec digests et preuve d’installation hors ligne.
- **Dépendances :** US-INST-00 ; doit être terminée avant US-INST-03 et US-INST-07.
- **Livrable :** recommandations et propositions sur le durcissement air-gap et les améliorations des bundles.
- **Implémentation réalisée :** bundle complet avec images backend/worker/frontend, modèles Ollama, `init.sql`, manifeste SHA-256 trié et installation sans build ni pull ; `.env` et modèles sont obligatoires.
- **Recommandations restantes :** épingler les digests des images, valider les secrets non par défaut avec INST-02 et produire une preuve d’installation hors ligne réelle sur la matrice cible avec INST-07.
