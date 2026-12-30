# Installateur RAGTIME — Cadrage

> **Statut :** cadrage révisé après réserves du Tech Lead
> **Objet :** organiser l’évolution de RAGTIME vers une installation multi-OS, diagnostiquée et one-click
> **Périmètre initial :** Windows 11 x64/WSL2 et Linux x86_64, installation locale et développement
> **Hors périmètre initial :** VPS, production et Ollama conteneurisé avant US architecture séparée
> **Air-gap :** durcissement fail-closed et bundle complet inclus en P0/P1

## Documents du cadrage

| Document | Rôle |
|---|---|
| [Plan multi-OS et one-click](plans/PLAN_INSTALLATEUR_MULTI_OS.md) | Décisions Tech Lead, architecture, phases, diagnostics et gouvernance |
| [Backlog de cadrage](plans/BACKLOG_INSTALLATEUR.md) | Épics, dépendances, priorités et readiness |
| [User stories détaillées](plans/USER_STORIES_INSTALLATEUR.md) | Criticité, impacts, fichiers/comportements et tests par US |
| [Sélection des agents](agents/SELECTION_AGENTS_INSTALLATEUR.md) | RACI unique par livrable et statut Studio |
| [Agent Installateur](agents/AGENT_INSTALLATEUR.md) | Fiche de rôle diagnostic/CLI, sans enregistrement Studio |
| [Handover de cadrage](handovers/HANDOVER_INSTALLATEUR_CADRAGE.md) | Relais vers les responsables uniques |

## Documents de référence

- [`architecture/01-architecture.md`](../../architecture/01-architecture.md)
- [`architecture/03-backlog-agents.md`](../../architecture/03-backlog-agents.md)
- [`architecture/07-security-model.md`](../../architecture/07-security-model.md)
- [`guide/GUIDE_COLLABORATION_AGENTS.md`](../GUIDE_COLLABORATION_AGENTS.md)
- [`guide/plans/PLAN_DEVOPS_QA.md`](../plans/PLAN_DEVOPS_QA.md)

## Règle de lecture

Le backlog reste au niveau des épics. Les user stories détaillées sont dans [USER_STORIES_INSTALLATEUR.md](plans/USER_STORIES_INSTALLATEUR.md). La fiche `AGENT_INSTALLATEUR` est une définition de rôle Markdown ; elle ne crée pas un agent Studio exécutable.
