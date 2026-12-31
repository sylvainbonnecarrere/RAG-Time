# Handover — Cadrage Installateur vers Implémentation

> **Émetteur :** Vibe Code — cadrage révisé
> **Destinataire :** `AGENT_TECH_LEAD`, puis les responsables uniques des livrables
> **Statut :** en attente de validation après réserves Tech Lead
> **Documents Faisant Autorité :**
> - [Plan multi-OS](../plans/PLAN_INSTALLATEUR_MULTI_OS.md)
> - [Backlog de cadrage](../plans/BACKLOG_INSTALLATEUR.md)
> - [User stories détaillées](../plans/USER_STORIES_INSTALLATEUR.md)
> - [Sélection des agents](../agents/SELECTION_AGENTS_INSTALLATEUR.md)
> - [AGENT_INSTALLATEUR](../agents/AGENT_INSTALLATEUR.md)
> - `guide/GUIDE_COLLABORATION_AGENTS.md`

---

## 1. État des Lieux Transmis

Le cadrage révisé prend en compte :

- phase initiale Windows 11 x64/WSL2 et Linux x86_64 ;
- Ollama natif avec repli CPU, conteneurisation dans une US architecture séparée ;
- RACI unique : Installateur pour diagnostic/CLI, DevOps-QA pour Compose/CI/TNR, Sécurité pour réseau/secrets/air-gap ;
- air-gap fail-open et bundle incomplet remontés en P0/P1 ;
- réseau et secrets en P0 ;
- tests Windows avec mocks, répertoires temporaires et marqueurs.

La fiche Markdown ne crée pas un agent Studio exécutable.

## 2. Décisions Attendues du Tech Lead

1. Valider le plan révisé et le RACI par livrable.
2. Confirmer la matrice OS initiale et la phase macOS ultérieure.
3. Confirmer Ollama natif comme chemin initial.
4. Valider la priorité P0/P1 de `INST-08` air-gap.
5. Confirmer que l’enregistrement Studio reste une prerequisite séparée.

## 3. Séquencement Attendu après Validation

1. `AGENT_TECH_LEAD` arbitre les points restants.
2. `AGENT_INSTALLATEUR` écrit les tests du diagnostic/CLI.
3. `AGENT_DEVOPS_QA` écrit les tests Compose/CI/TNR.
4. `AGENT_SECURITE` écrit les tests réseau/secrets/air-gap.
5. Chaque responsable implémente uniquement son livrable.
6. Le handover de retour contient commandes, résultats et limites restantes.

## 4. Commandes de Validation à Prévoir

Ces commandes seront à exécuter après implémentation, pas comme preuve du cadrage :

```bash
docker compose config
python -m pytest tests/scripts -q -m "not windows"
npm run lint
npm run build
python scripts/run_tnr_suite.py
```

Sur Windows uniquement, avec le marqueur dédié :

```powershell
python -m pytest tests/scripts -q -m windows
```

Les tests doivent utiliser des mocks et répertoires temporaires et ne pas supposer la présence d’un `.env`.

## 5. Critère de Clôture du Handover

Le handover est complet lorsque le Tech Lead a validé le cadrage révisé et que chaque responsable a confirmé son livrable, ses tests et le prochain relais.
