# Sélection des Agents — Installateur RAGTIME

> **Principe :** responsabilité unique par livrable et séparation entre fiche Markdown et agent Studio exécutable
> **Diagnostic/CLI :** `AGENT_INSTALLATEUR`
> **Compose/CI/TNR :** `AGENT_DEVOPS_QA`
> **Réseau/secrets/air-gap :** `AGENT_SECURITE`
> **Governance :** `AGENT_TECH_LEAD`

---

## 1. Agents Sélectionnés

| Agent | Livrable unique | Périmètre |
|---|---|---|
| `AGENT_INSTALLATEUR` | Diagnostic et CLI | Sonde, rapport JSON, commandes check/install et tests du CLI |
| `AGENT_DEVOPS_QA` | Compose, CI et TNR | Docker Compose, workflows, healthchecks et non-régression |
| `AGENT_SECURITE` | Réseau, secrets et air-gap | Loopback, secrets, exposition réseau, manifestes et bundle hors ligne |
| `AGENT_TECH_LEAD` | Plan et arbitrages | Plan, backlog, RACI, matrice OS et handovers |
| `AGENT_IA_RAG` | Consultation | Ollama, modèles, contexte, embeddings et VRAM |
| `AGENT_BACKEND` | Consultation conditionnelle | Migrations et readiness si impactés |
| `AGENT_FRONTEND` | Consultation conditionnelle | Scripts npm et build si impactés |

## 2. RACI par Livrable

| Livrable | Responsable unique | Consulté |
|---|---|---|
| Diagnostic et CLI | `AGENT_INSTALLATEUR` | DevOps/QA, IA/RAG |
| Compose, CI et TNR | `AGENT_DEVOPS_QA` | Installateur, Backend, Frontend |
| Réseau, secrets et air-gap | `AGENT_SECURITE` | DevOps/QA, Installateur |
| Plan, backlog et handovers | `AGENT_TECH_LEAD` | Installateur, DevOps/QA |

## 3. Séquencement Proposé

```text
Tech Lead : cadrage et RACI validés
  → Installateur : tests du diagnostic/CLI avant code
  → DevOps/QA : tests Compose/CI/TNR avant code
  → Sécurité : tests réseau/secrets/air-gap avant code
  → Implémentation par le responsable unique du livrable
  → Revues croisées si contrats impactés
  → Tech Lead : validation et handover
```

## 4. Fiche Markdown et Agent Studio

La fiche [AGENT_INSTALLATEUR.md](AGENT_INSTALLATEUR.md) est créée comme **définition de rôle**. Elle ne crée pas un agent Studio exécutable.

L’enregistrement dans Studio reste une prerequisite séparée, avec approbation, documentation Agents SDK et configuration des outils, connectors et approvals. Aucun enregistrement n’est revendiqué dans cette PR.

## 5. Livrable Attendu

La sélection est validée lorsque le Tech Lead confirme les livrables uniques, le séquencement et le statut réel de l’agent Studio.
