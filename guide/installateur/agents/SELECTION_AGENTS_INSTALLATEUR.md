# Sélection des Agents — Installateur RAGTIME

> **Principe :** un agent dédié pilote l’installateur, les autres agents existants sont réutilisés
> **Pilote :** `AGENT_INSTALLATEUR`, en collaboration avec `AGENT_DEVOPS_QA`
> **Governance :** `AGENT_TECH_LEAD`

---

## 1. Agents Sélectionnés

| Agent | Rôle dans le chantier | Périmètre |
|---|---|---|
| `AGENT_INSTALLATEUR` | Pilotage de l’installateur | Diagnostic, CLI, Compose, ressources, scripts et tests d’installation |
| `AGENT_TECH_LEAD` | Governance et arbitrage | Valide le plan, les épics, la matrice OS et les points ouverts |
| `AGENT_DEVOPS_QA` | Implémentation DevOps et qualité | CI, Docker, TNR, handovers et collaboration avec l’installateur |
| `AGENT_SECURITE` | Revue de sécurité | Secrets, exposition réseau, non-root et compatibilité air-gap |
| `AGENT_IA_RAG` | Consultation spécialisée | Ollama, modèles, contexte, embeddings et estimation VRAM |
| `AGENT_BACKEND` | Consultation conditionnelle | Migrations Alembic et readiness backend si l’installateur les appelle |
| `AGENT_FRONTEND` | Consultation conditionnelle | Scripts npm, build Vite et génération des types si impactés |

Les fiches de référence sont :

- `guide/installateur/agents/AGENT_INSTALLATEUR.md`
- `guide/agents/AGENT_TECH_LEAD.md`
- `guide/agents/AGENT_DEVOPS_QA.md`
- `guide/agents/AGENT_SECURITE.md`
- `guide/agents/AGENT_IA_RAG.md`
- `guide/agents/AGENT_BACKEND.md`
- `guide/agents/AGENT_FRONTEND.md`

## 2. Matrice RACI Simplifiée

| Épice | Responsable | Consulté | Validateur |
|---|---|---|---|
| INST-00 | Tech Lead | Installateur, DevOps/QA, Sécurité, IA/RAG | Sylvain / Tech Lead |
| INST-01 | Installateur | DevOps/QA, IA/RAG | Tech Lead |
| INST-02 | Installateur / DevOps-QA | Sécurité | Tech Lead |
| INST-03 | Installateur / DevOps-QA | Backend, Frontend si nécessaire | Tech Lead |
| INST-04 | Installateur | DevOps/QA, IA/RAG | Tech Lead |
| INST-05 | DevOps-QA | Installateur, Backend, Frontend | Tech Lead |
| INST-06 | Installateur / DevOps-QA | Tous les agents concernés | Tech Lead |
| INST-07 | Installateur / DevOps-QA | Sécurité, IA/RAG | Sylvain / Tech Lead |

## 3. Séquencement Proposé

```text
Tech Lead : cadrage validé
  → Installateur + DevOps/QA : tests avant implémentation
  → Installateur + DevOps/QA : implémentation de l’épice
  → Sécurité : revue si secrets/réseau/air-gap
  → IA/RAG ou Backend/Frontend : revue si contrat impacté
  → Installateur + DevOps/QA : tests et preuve d’exécution
  → Tech Lead : validation et handover
```

Aucun agent ne doit coder avant que le périmètre ait été validé et que les tests aient été définis, conformément à `guide/GUIDE_COLLABORATION_AGENTS.md`.

## 4. Agent Dédié Créé

La fiche [AGENT_INSTALLATEUR.md](AGENT_INSTALLATEUR.md) définit :

- son lien avec `AGENT_DEVOPS_QA` ;
- les fichiers qu’il peut modifier ;
- ses interactions avec Sécurité, IA/RAG, Backend et Frontend ;
- les approvals requis avant toute installation ou modification du système hôte.

## 5. Livrable Attendu de cette Sélection

La sélection est validée lorsque le Tech Lead confirme les rôles, le séquencement et la fiche de l’agent dédié.
