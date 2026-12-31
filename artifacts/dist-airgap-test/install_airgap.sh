#!/usr/bin/env bash
# ==============================================================================
# RAGTIME — Déploiement Autonome sur Serveur Cible Air-Gap (Zéro Internet)
# ==============================================================================
set -euo pipefail

echo "================================================================================"
echo "  DÉPLOIEMENT SOUVERAIN AIR-GAP RAGTIME"
echo "================================================================================"

# 1. Vérification de l'intégrité SHA-256
echo "--> [1/5] Vérification cryptographique des archives..."
if [ ! -f "manifest.sha256" ]; then
    echo "ERREUR: Fichier manifest.sha256 absent." >&2
    exit 1
fi
sha256sum -c manifest.sha256
echo "[OK] Intégrité de l'ensemble des paquets validée."

# 2. Vérification de la configuration locale
echo "--> [2/5] Vérification de la configuration..."
if [ ! -f ".env" ]; then
    echo "ERREUR: Fichier .env requis. Copiez .env.example et définissez vos secrets." >&2
    exit 1
fi

# 3. Chargement des images Docker locales
echo "--> [3/5] Chargement des images Docker dans le registre local..."
for img in images/*.tar.gz; do
    if [ -f "$img" ]; then
        echo "Chargement de $img..."
        docker load < "$img"
    fi
done

# 4. Restauration des modèles Ollama locaux
echo "--> [4/5] Restauration des modèles LLM et embeddings Ollama..."
if [ ! -d "models" ]; then
    echo "ERREUR: Dossier models absent." >&2
    exit 1
fi
if [ -z "$(find models -type f -print -quit)" ]; then
    echo "ERREUR: Dossier models vide." >&2
    exit 1
fi
mkdir -p ~/.ollama/models
cp -r models/. ~/.ollama/models/
echo "[OK] Modèles restaurés."

# 5. Lancement de la stack Docker Compose sans réseau
echo "--> [5/5] Démarrage de la stack souveraine hors ligne..."
docker compose up -d --no-build --pull never

echo ""
echo "================================================================================"
echo "  DÉPLOIEMENT AIR-GAP EFFECTUÉ AVEC SUCCÈS"
echo "================================================================================"
