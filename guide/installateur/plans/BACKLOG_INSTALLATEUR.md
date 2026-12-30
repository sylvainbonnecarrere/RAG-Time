# Backlog de Cadrage — Installateur RAGTIME

> **Statut :** épics de cadrage avec lien vers les user stories détaillées
> **Pilote :** `AGENT_INSTALLATEUR`, en collaboration avec `AGENT_DEVOPS_QA`
> **Validation :** `AGENT_TECH_LEAD`

---

## 1. Épics

| ID | Priorité | Épice | Agents principaux | Dépendances | Résultat attendu |
|---|---|---|---|---|---|
| INST-00 | P0 | Cadrage et arbitrages | `AGENT_TECH_LEAD`, `AGENT_INSTALLATEUR`, `AGENT_DEVOPS_QA` | Aucun | Plan validé, matrice OS et stratégie Ollama décidées |
| INST-01 | P0 | Sonde diagnostic multi-OS | `AGENT_INSTALLATEUR`, `AGENT_DEVOPS_QA` | INST-00 | Rapport JSON en lecture seule et tests unitaires |
| INST-02 | P0 | Corrections universelles Compose et configuration | `AGENT_INSTALLATEUR`, `AGENT_DEVOPS_QA`, `AGENT_SECURITE` | INST-00 | GPU opt-in, réseau loopback, configuration préservée et scripts corrigés |
| INST-03 | P1 | CLI installateur multi-OS | `AGENT_INSTALLATEUR`, `AGENT_DEVOPS_QA` | INST-01, INST-02 | Commandes check/install idempotentes avec codes de sortie fiables |
| INST-04 | P1 | Profils ressources et Ollama | `AGENT_INSTALLATEUR`, `AGENT_IA_RAG` | INST-00, INST-01 | Profils CPU/GPU, calcul des ressources et stratégie Ollama validés |
| INST-05 | P1 | CI multi-OS et qualité | `AGENT_DEVOPS_QA`, `AGENT_INSTALLATEUR` | INST-03 | Tests d’installateur et profils Compose exécutés dans la matrice disponible |
| INST-06 | P2 | Documentation et handovers | `AGENT_TECH_LEAD`, `AGENT_INSTALLATEUR`, `AGENT_DEVOPS_QA` | INST-03, INST-04, INST-05 | Guides d’installation et relais inter-agents à jour |
| INST-07 | P2 | Validation one-click et compatibilité air-gap | `AGENT_INSTALLATEUR`, `AGENT_DEVOPS_QA`, `AGENT_SECURITE` | INST-06 | Preuves de bout en bout et bundle compatible, sans régression |

## 2. Agents et User Stories

- Pilote : [AGENT_INSTALLATEUR](../agents/AGENT_INSTALLATEUR.md)
- Collaboration DevOps/CI/TNR : [AGENT_DEVOPS_QA](../../agents/AGENT_DEVOPS_QA.md)
- Gouvernance : [AGENT_TECH_LEAD](../../agents/AGENT_TECH_LEAD.md)
- Détail des US avec criticité, impacts, fichiers/comportements et tests : [USER_STORIES_INSTALLATEUR.md](USER_STORIES_INSTALLATEUR.md)

## 3. Ordre d’exécution

```text
INST-00
  ├── INST-01 ──┐
  ├── INST-02 ──┤
  │              ├── INST-03 ── INST-05 ── INST-06 ── INST-07
  └── INST-04 ───┘
```

`INST-04` peut avancer en parallèle après `INST-00`, mais sa validation finale dépend du diagnostic réel produit par `INST-01`.

## 4. Critères de readiness des épics

- **INST-00 :** décisions écrites dans le plan et validation Tech Lead.
- **INST-01 :** tests Red écrits avant le code et rapport sans modification du système.
- **INST-02 :** tests de non-régression Docker et sécurité prévus avant les corrections.
- **INST-03 :** tests d’idempotence, de préservation du `.env` et de codes de sortie définis.
- **INST-04 :** hypothèses de calcul et profils documentés, sans seuil inventé.
- **INST-05 :** matrice CI et commandes de validation documentées.
- **INST-06 :** handovers et guides relus par les agents concernés.
- **INST-07 :** preuves multi-OS et contrôle air-gap avant promotion.

## 5. Hors périmètre de ce backlog initial

- refonte du modèle RAG, de RLS, des contrats OpenAPI ou du streaming SSE ;
- déploiement VPS ou production ;
- refonte complète du packaging air-gap ;
- modification des agents existants sans validation du Tech Lead.

## 6. Definition of Ready commune

Chaque epic ne pourra passer en implémentation que si :

1. son périmètre et ses dépendances sont validés ;
2. les agents responsables sont nommés dans les fiches de rôle ;
3. les tests avant code sont définis ;
4. les invariants de sécurité et de non-régression sont identifiés ;
5. les livrables et le handover attendu sont explicites.
