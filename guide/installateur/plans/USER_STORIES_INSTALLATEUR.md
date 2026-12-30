# User Stories Détaillées — Installateur RAGTIME

> **Statut :** propositions détaillées à valider par `AGENT_TECH_LEAD`
> **Pilote :** `AGENT_INSTALLATEUR`, en collaboration avec `AGENT_DEVOPS_QA`
> **Lecture :** chaque US indique criticité, impact, fichiers/comportements à surveiller et tests associés

---

## Niveaux de Criticité

- **P0 — Bloquante :** risque de sécurité, de perte de données ou d’installation impossible ; à traiter en premier.
- **P1 — Majeure :** nécessaire pour un one-click fiable et multi-OS.
- **P2 — Importante :** nécessaire pour l’industrialisation, la documentation et la validation finale.

## US-INST-00 — Cadrage et Arbitrages

- **Criticité :** P0 — bloquante pour tous les autres chantiers.
- **Impact :** sans arbitrage, les agents peuvent implémenter des choix incompatibles sur l’OS, Ollama ou les ressources.
- **Agent responsable :** `AGENT_TECH_LEAD`, avec `AGENT_INSTALLATEUR` et `AGENT_DEVOPS_QA`.
- **Fichiers / comportements à surveiller :** `guide/installateur/plans/`, `guide/installateur/agents/`, décisions sur la matrice OS, Ollama et les profils.
- **Tests proposés :** revue de cohérence des documents, vérification des liens, validation explicite des décisions et absence de code avant validation.
- **Critères d’acceptation :** plan validé, épics acceptés, agents nommés et points ouverts arbitrés ou reportés.
- **Dépendances :** aucune.

## US-INST-01 — Sonde Diagnostic Multi-OS

- **Criticité :** P0 — bloquante pour une installation sûre.
- **Impact :** un diagnostic incomplet peut provoquer des échecs tardifs, des installations partielles ou des modifications inutiles.
- **Agent responsable :** `AGENT_INSTALLATEUR`, avec consultation `AGENT_IA_RAG`.
- **Fichiers / comportements à surveiller :** futures sondes dans `install/`, adaptateurs OS, rapport JSON, codes de sortie et absence d’écriture en mode check.
- **Tests proposés :** tests unitaires avec OS simulés, Docker/Ollama absents, ports occupés, RAM/disque insuffisants, GPU absent et répétition du diagnostic.
- **Critères d’acceptation :** rapport JSON stable, lecture seule garantie, erreurs bloquantes distinguées des avertissements.
- **Dépendances :** US-INST-00.

## US-INST-02 — Corrections Universelles Compose et Configuration

- **Criticité :** P0 — bloquante pour la sécurité et la reproductibilité.
- **Impact :** une réservation GPU automatique ou une exposition réseau incorrecte peut bloquer des postes ou exposer des services.
- **Agent responsable :** `AGENT_INSTALLATEUR` et `AGENT_DEVOPS_QA`, avec revue `AGENT_SECURITE`.
- **Fichiers / comportements à surveiller :** `docker-compose.yml`, `docker-compose.override.yml`, `.env.example`, `package.json`, scripts npm et génération du `.env`.
- **Tests proposés :** `docker compose config`, démarrage sans GPU, préservation du `.env`, ports loopback, absence de secrets dans les logs et validation des scripts npm.
- **Critères d’acceptation :** GPU opt-in, configuration loopback par défaut, secrets générés sans exposition et configuration existante conservée.
- **Dépendances :** US-INST-00.

## US-INST-03 — CLI Installateur Multi-OS

- **Criticité :** P1 — majeure pour le one-click.
- **Impact :** sans CLI unifié, chaque OS conserve un parcours manuel différent et les codes de sortie peuvent être trompeurs.
- **Agent responsable :** `AGENT_INSTALLATEUR`, avec `AGENT_DEVOPS_QA` et consultations Backend/Frontend si nécessaire.
- **Fichiers / comportements à surveiller :** `install/`, `scripts/`, adaptateurs Windows/macOS/Linux, commandes check/install, idempotence et readiness complète.
- **Tests proposés :** installation répétée, préservation du `.env`, dépendances manquantes, échecs de téléchargement, codes de sortie et tests sur chaque OS supporté.
- **Critères d’acceptation :** une commande de diagnostic et une commande d’installation documentées, avec stack complète validée.
- **Dépendances :** US-INST-01 et US-INST-02.

## US-INST-04 — Profils Ressources et Ollama

- **Criticité :** P1 — majeure pour éviter les installations non utilisables.
- **Impact :** des seuils mal calculés peuvent causer des OOM, des téléchargements impossibles ou de mauvaises performances.
- **Agent responsable :** `AGENT_INSTALLATEUR` et `AGENT_DEVOPS_QA`, avec expertise `AGENT_IA_RAG`.
- **Fichiers / comportements à surveiller :** `install/install.md`, `architecture/01-architecture.md`, configuration Ollama, `scripts/verify_backend_readiness.py`, profils CPU/GPU et métriques réelles.
- **Tests proposés :** calcul disque/RAM/VRAM, modèle absent, repli CPU, GPU présent/absent, cohérence des métriques avec TNR-10.
- **Critères d’acceptation :** profils et hypothèses documentés, seuils mesurés ou marqués à mesurer, aucun faux seuil présenté comme une garantie.
- **Dépendances :** US-INST-00 et US-INST-01.

## US-INST-05 — CI Multi-OS et Qualité

- **Criticité :** P1 — majeure pour éviter les régressions multi-OS.
- **Impact :** sans matrice de tests, les corrections Windows-only peuvent réapparaître sans être détectées.
- **Agent responsable :** `AGENT_DEVOPS_QA`, avec `AGENT_INSTALLATEUR` et consultations Backend/Frontend.
- **Fichiers / comportements à surveiller :** `.github/workflows/ci.yml`, `.github/workflows/test.yml`, tests d’installateur et disponibilité Docker par runner.
- **Tests proposés :** actionlint, jobs multi-OS, Compose config, mock Ollama sans GPU et réutilisation des TNR existants.
- **Critères d’acceptation :** matrice documentée, tests d’installateur exécutés sur les runners disponibles et aucun test dépendant implicitement d’un GPU.
- **Dépendances :** US-INST-03.

## US-INST-06 — Documentation et Handovers

- **Criticité :** P2 — importante pour la maintenabilité.
- **Impact :** une documentation obsolète peut faire réutiliser de mauvais prérequis ou contourner les invariants.
- **Agent responsable :** `AGENT_INSTALLATEUR` et `AGENT_DEVOPS_QA`, validation `AGENT_TECH_LEAD`.
- **Fichiers / comportements à surveiller :** `install/install.md`, `guide/installateur/`, `guide/handovers/`, liens relatifs et cohérence avec le code.
- **Tests proposés :** vérification automatique des liens, revue croisée avec les agents concernés et contrôle des handovers.
- **Critères d’acceptation :** guides à jour, agents et relais explicites, aucune affirmation non vérifiée présentée comme validée.
- **Dépendances :** US-INST-03, US-INST-04 et US-INST-05.

## US-INST-07 — Validation One-Click et Compatibilité Air-Gap

- **Criticité :** P2 — importante pour la promotion.
- **Impact :** une installation en ligne peut masquer une incompatibilité avec les environnements isolés.
- **Agent responsable :** `AGENT_INSTALLATEUR` et `AGENT_DEVOPS_QA`, avec revue `AGENT_SECURITE`.
- **Fichiers / comportements à surveiller :** `artifacts/dist-airgap-test/`, `scripts/package_airgap.py`, bundle images/modèles, manifestes SHA-256 et installation hors ligne.
- **Tests proposés :** bundle complet, manifeste absent ou corrompu, installation hors ligne, healthchecks et non-régression TNR.
- **Critères d’acceptation :** parcours one-click prouvé sur les OS supportés et compatibilité air-gap vérifiée sans régression.
- **Dépendances :** US-INST-06.
