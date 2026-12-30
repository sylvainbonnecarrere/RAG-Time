# Handover — Cadrage Installateur vers Implémentation

> **Émetteur :** Vibe Code — cadrage
> **Destinataire :** `AGENT_TECH_LEAD`, puis `AGENT_DEVOPS_QA`
> **Statut :** en attente de validation
> **Documents Faisant Autorité :**
> - [Plan multi-OS](../plans/PLAN_INSTALLATEUR_MULTI_OS.md)
> - [Backlog de cadrage](../plans/BACKLOG_INSTALLATEUR.md)
> - [Sélection des agents](../agents/SELECTION_AGENTS_INSTALLATEUR.md)
> - `guide/GUIDE_COLLABORATION_AGENTS.md`

---

## 1. État des lieux transmis

Le cadrage a identifié les points suivants :

- scripts d’installation Windows-spécifiques ;
- Ollama dépendant de l’hôte ;
- réservation NVIDIA automatique sur le mauvais service ;
- prérequis ressources non consolidés ;
- configuration et ports à universaliser ;
- tests d’installation non multi-OS.

Aucune modification de code applicatif n’a été réalisée dans ce cadrage.

## 2. Décisions attendues du Tech Lead

1. Valider ou modifier le plan multi-OS.
2. Arrêter la matrice des OS et architectures supportées.
3. Choisir la stratégie Ollama initiale.
4. Valider les épics et leurs dépendances.
5. Confirmer la réutilisation des agents existants ou créer une fiche dédiée validée.

## 3. Séquencement attendu après validation

1. `AGENT_TECH_LEAD` arbitre les points ouverts.
2. `AGENT_DEVOPS_QA` rédige les tests avant implémentation.
3. `AGENT_DEVOPS_QA` implémente l’épice sélectionnée.
4. `AGENT_SECURITE` revoit les aspects secrets, réseau et air-gap.
5. `AGENT_IA_RAG`, `AGENT_BACKEND` ou `AGENT_FRONTEND` sont consultés si leurs contrats sont impactés.
6. Le handover de retour devra contenir les commandes exécutées, les résultats et les limites restantes.

## 4. Commandes de validation à prévoir

Ces commandes seront à exécuter après implémentation, pas comme preuve du cadrage :

```bash
docker compose config
python -m pytest tests/scripts -q
npm run lint
npm run build
python scripts/run_tnr_suite.py
```

Les commandes dépendantes de Docker, d’Ollama ou d’un OS particulier devront être exécutées sur la cible correspondante.

## 5. Critère de clôture du handover

Le handover est complet lorsque le Tech Lead a validé le cadrage et que le pilote DevOps/QA a confirmé la liste des épics, les tests avant code et le prochain relais.
