# Sélection des Agents — Installateur RAGTIME

> **Principe :** réutiliser l’organisation existante et ne pas créer d’agent parallèle sans arbitrage
> **Pilote proposé :** `AGENT_DEVOPS_QA`
> **Governance :** `AGENT_TECH_LEAD`

---

## 1. Agents sélectionnés

| Agent | Rôle dans le chantier | Périmètre |
|---|---|---|
| `AGENT_TECH_LEAD` | Governance et arbitrage | Valide le plan, les épics, la matrice OS et les points ouverts |
| `AGENT_DEVOPS_QA` | Pilotage technique | CLI, Compose, scripts, CI, tests et handovers |
| `AGENT_SECURITE` | Revue de sécurité | Secrets, exposition réseau, non-root et compatibilité air-gap |
| `AGENT_IA_RAG` | Consultation spécialisée | Ollama, modèles, contexte, embeddings et estimation VRAM |
| `AGENT_BACKEND` | Consultation conditionnelle | Migrations Alembic et readiness backend si l’installateur les appelle |
| `AGENT_FRONTEND` | Consultation conditionnelle | Scripts npm, build Vite et generation des types si impactés |

Les fiches de référence restent :

- `guide/agents/AGENT_TECH_LEAD.md`
- `guide/agents/AGENT_DEVOPS_QA.md`
- `guide/agents/AGENT_SECURITE.md`
- `guide/agents/AGENT_IA_RAG.md`
- `guide/agents/AGENT_BACKEND.md`
- `guide/agents/AGENT_FRONTEND.md`

## 2. Matrice RACI simplifiée

| Épice | Responsable | Consulté | Validateur |
|---|---|---|---|
| INST-00 | Tech Lead | DevOps/QA, Sécurité, IA/RAG | Sylvain / Tech Lead |
| INST-01 | DevOps/QA | IA/RAG | Tech Lead |
| INST-02 | DevOps/QA | Sécurité | Tech Lead |
| INST-03 | DevOps/QA | Backend, Frontend si nécessaire | Tech Lead |
| INST-04 | DevOps/QA | IA/RAG | Tech Lead |
| INST-05 | DevOps/QA | Backend, Frontend | Tech Lead |
| INST-06 | DevOps/QA | Tous les agents concernés | Tech Lead |
| INST-07 | DevOps/QA | Sécurité, IA/RAG | Sylvain / Tech Lead |

## 3. Séquencement proposé

```text
Tech Lead : cadrage validé
  → DevOps/QA : tests avant implémentation
  → DevOps/QA : implémentation de l’épice
  → Sécurité : revue si secrets/réseau/air-gap
  → IA/RAG ou Backend/Frontend : revue si contrat impacté
  → DevOps/QA : tests et preuve d’exécution
  → Tech Lead : validation et handover
```

Aucun agent ne doit coder avant que le périmètre ait été validé et que les tests aient été définis, conformément à `guide/GUIDE_COLLABORATION_AGENTS.md`.

## 4. Position sur un agent dédié

Un `AGENT_INSTALLATEUR` dédié peut être étudié ultérieurement, mais il ne doit pas devenir un agent générique supplémentaire sans nécessité démontrée. La recommandation de cadrage est de **renforcer d’abord le rôle DevOps/QA**, avec les consultations nécessaires.

Si un agent dédié est retenu, sa fiche devra préciser :

- son lien avec `AGENT_DEVOPS_QA` ;
- les fichiers qu’il peut modifier ;
- ses interactions avec Sécurité, IA/RAG, Backend et Frontend ;
- les approvals requis avant toute installation ou modification du système hôte.

## 5. Livrable attendu de cette sélection

La sélection est validée lorsque le Tech Lead confirme les rôles, le séquencement et la décision sur la création ou non d’un agent dédié.
