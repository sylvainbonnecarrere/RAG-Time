# Installateur RAGTIME — Cadrage

> **Statut :** proposition de cadrage, à valider par `AGENT_TECH_LEAD`
> **Objet :** organiser l’évolution de RAGTIME vers une installation multi-OS, diagnostiquée et one-click
> **Périmètre initial :** installation locale et environnement de développement
> **Hors périmètre initial :** VPS, production et refonte air-gap, dont la compatibilité doit seulement être préservée

## Documents du cadrage

| Document | Rôle |
|---|---|
| [Plan multi-OS et one-click](plans/PLAN_INSTALLATEUR_MULTI_OS.md) | Architecture cible, phases, diagnostics ressources, tests et gouvernance |
| [Backlog de cadrage](plans/BACKLOG_INSTALLATEUR.md) | Épics, dépendances, agents et critères de readiness |
| [User stories détaillées](plans/USER_STORIES_INSTALLATEUR.md) | Criticité, impacts, fichiers/comportements à surveiller et tests par US |
| [Sélection des agents](agents/SELECTION_AGENTS_INSTALLATEUR.md) | Agents à mobiliser, dont `AGENT_INSTALLATEUR`, et leur séquencement |
| [Agent Installateur](agents/AGENT_INSTALLATEUR.md) | Fiche de rôle de l’agent dédié à l’installateur |
| [Handover de cadrage](handovers/HANDOVER_INSTALLATEUR_CADRAGE.md) | Relais vers le Tech Lead puis vers l’implémentation |

## Documents de référence

- [`architecture/01-architecture.md`](../../architecture/01-architecture.md)
- [`architecture/03-backlog-agents.md`](../../architecture/03-backlog-agents.md)
- [`architecture/07-security-model.md`](../../architecture/07-security-model.md)
- [`guide/GUIDE_COLLABORATION_AGENTS.md`](../GUIDE_COLLABORATION_AGENTS.md)
- [`guide/plans/PLAN_DEVOPS_QA.md`](../plans/PLAN_DEVOPS_QA.md)

## Règle de lecture

Le backlog reste au niveau des épics. Les user stories détaillées sont présentées dans [USER_STORIES_INSTALLATEUR.md](plans/USER_STORIES_INSTALLATEUR.md). Les critères Gherkin et les identifiants TNR définitifs seront validés après arbitrage du plan.
