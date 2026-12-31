# Backlog de Cadrage — Installateur RAGTIME

> **Statut :** épics révisés après réserves du Tech Lead
> **Pilote diagnostic/CLI :** `AGENT_INSTALLATEUR`
> **Compose/CI/TNR :** `AGENT_DEVOPS_QA`
> **Réseau/secrets/air-gap :** `AGENT_SECURITE`
> **Validation :** `AGENT_TECH_LEAD`

---

## 1. Épics

| ID | Priorité | Épice | Responsable unique par livrable | Dépendances | Résultat attendu |
|---|---|---|---|---|---|
| INST-00 | P0 | Cadrage et arbitrages | `AGENT_TECH_LEAD` | Aucun | Plan validé, OS initial, Ollama natif et RACI décidés |
| INST-08 | P0 | Durcissement air-gap | `AGENT_SECURITE`, avec `AGENT_DEVOPS_QA` | INST-00 | Manifest fail-closed, images complètes et digests |
| INST-01 | P0 | Sonde diagnostic multi-OS | `AGENT_INSTALLATEUR` | INST-00 | Rapport JSON en lecture seule et tests isolés |
| INST-02 | P0 | Réseau, secrets et configuration | `AGENT_SECURITE` pour réseau/secrets ; `AGENT_DEVOPS_QA` pour Compose | INST-00 ; INST-04 pour la partie GPU | Loopback, secrets générés, reproductibilité et GPU conditionnel |
| INST-03 | P1 | CLI installateur multi-OS | `AGENT_INSTALLATEUR` | INST-01, INST-02 | Commandes check/install idempotentes avec codes de sortie fiables |
| INST-04 | P1 | Profils ressources et Ollama | `AGENT_INSTALLATEUR`, avec `AGENT_IA_RAG` | INST-00, INST-01 | CPU de base, GPU optionnel et Ollama natif validé |
| INST-05 | P1 | CI multi-OS et qualité | `AGENT_DEVOPS_QA` | INST-03 | Tests avec mocks, répertoires temporaires et marqueurs Windows |
| INST-06 | P2 | Documentation et handovers | `AGENT_TECH_LEAD` | Mise à jour continue ; consolidation après INST-03, INST-04 et INST-05 | Guides et relais à jour |
| INST-07 | P2 | Validation one-click finale | `AGENT_DEVOPS_QA`, avec `AGENT_SECURITE` | INST-06, INST-08 | Preuves de bout en bout sans régression |

`INST-08` est planifié **immédiatement après INST-00** et **avant INST-03/INST-07** pour durcir l'air-gap avant toute implémentation dépendante. La partie GPU de `INST-02` dépend de la décision Ollama de `INST-00` et `INST-04`. La documentation (INST-06) est mise à jour à chaque US et sert de consolidation finale uniquement.

## 2. Agents et User Stories

- Diagnostic/CLI : [AGENT_INSTALLATEUR](../agents/AGENT_INSTALLATEUR.md)
- Compose/CI/TNR : [AGENT_DEVOPS_QA](../../agents/AGENT_DEVOPS_QA.md)
- Réseau/secrets/air-gap : `AGENT_SECURITE`
- Gouvernance : [AGENT_TECH_LEAD](../../agents/AGENT_TECH_LEAD.md)
- US détaillées : [USER_STORIES_INSTALLATEUR.md](USER_STORIES_INSTALLATEUR.md)

## 3. Ordre d’exécution

```text
INST-00
  ├── INST-08 (P0, avant tout développement dépendant)
  ├── INST-01 ──┐
  ├── INST-02 ──┤
  │              ├── INST-03 ── INST-05 ── INST-06 ── INST-07
  └── INST-04 ───┘
```

## 4. Critères de readiness des épics

- **INST-00 :** décisions et RACI validés par le Tech Lead.
- **INST-01 :** tests avec mocks et répertoires temporaires ; rapport en lecture seule.
- **INST-02 :** tests réseau, secrets, `npm ci`, verrouillage Python et GPU conditionnel.
- **INST-03 :** tests d’idempotence, de préservation du `.env` et de codes de sortie.
- **INST-04 :** profils CPU/GPU avec hypothèses mesurées, sans seuil inventé.
- **INST-05 :** marqueurs Windows et tests portables validés.
- **INST-06 :** documentation mise à jour à chaque US et consolidation finale relue par les agents concernés.
- **INST-07 :** preuves finales après INST-08.
- **INST-08 :** manifeste absent/corrompu bloquant, images complètes, digests et installation hors ligne testés.

## 5. Hors périmètre de ce backlog initial

- refonte du modèle RAG, de RLS, des contrats OpenAPI ou du streaming SSE ;
- déploiement VPS ou production ;
- Ollama conteneurisé avant une US architecture séparée ;
- enregistrement de l’agent dans Studio sans approbation et documentation SDK.

## 6. Definition of Ready commune

Chaque epic ne pourra passer en implémentation que si :

1. son périmètre et ses dépendances sont validés ;
2. la responsabilité unique du livrable est nommée ;
3. les tests avant code sont définis ;
4. les invariants de sécurité et de non-régression sont identifiés ;
5. les livrables, les recommandations en fin d’US et le handover attendu sont explicites ;
6. la documentation concernée est mise à jour dans la même US.
