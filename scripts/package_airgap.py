#!/usr/bin/env python3
"""
RAGTIME — Script de Packaging Air-Gap Souverain & Offline (US-DEVOPS-08)
Extrait les images Docker en archives .tar.gz, archive les modèles Ollama GGUF
et produit un bundle d'installation 100% autonome sans connexion Internet.
"""

import argparse
import gzip
import hashlib
import os
import shutil
import subprocess
from typing import List

DOCKER_IMAGES = [
    "pgvector/pgvector:pg16",
    "redis:7-alpine",
    "ragtime-backend:local",
    "ragtime-arq-worker:local",
    "ragtime-frontend:local",
]

LOCAL_COMPOSE_SERVICES = ["backend", "arq-worker", "frontend"]

OLLAMA_MODELS = [
    "nomic-embed-text",
    "llama3.2:3b",
]


def compute_sha256(filepath: str) -> str:
    """Calcule le SHA-256 d'un fichier volumineux."""
    hasher = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(1024 * 1024):
            hasher.update(chunk)
    return hasher.hexdigest()


def generate_install_airgap_script(output_dir: str):
    """Génère le script shell autonome install_airgap.sh pour le serveur cible."""
    script_content = """#!/usr/bin/env bash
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
"""
    script_path = os.path.join(output_dir, "install_airgap.sh")
    with open(script_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(script_content)
    os.chmod(script_path, 0o755)
    print(f"Script d'installation généré : {script_path}")


def _directory_has_files(directory: str) -> bool:
    return any(files for _, _, files in os.walk(directory))


def main():
    parser = argparse.ArgumentParser(description="Générateur de Bundle Air-Gap RAGTIME")
    parser.add_argument("--output-dir", default="./dist-airgap", help="Dossier de sortie du bundle")
    parser.add_argument("--dry-run", action="store_true", help="Simule la création sans exporter les gros fichiers")
    args = parser.parse_args()

    out = os.path.abspath(args.output_dir)
    images_dir = os.path.join(out, "images")
    models_dir = os.path.join(out, "models")
    os.makedirs(images_dir, exist_ok=True)
    os.makedirs(models_dir, exist_ok=True)

    print("\n" + "=" * 80)
    print("  RAGTIME — PACKAGING DE LA RELEASE SOUVERAINE AIR-GAP")
    print(f"  Destination : {out}")
    print("=" * 80 + "\n")

    manifest_entries: List[str] = []
    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

    if not args.dry_run:
        subprocess.run(
            ["docker", "compose", "build", *LOCAL_COMPOSE_SERVICES],
            cwd=project_root,
            check=True,
        )

    config_files = ["docker-compose.yml", ".env.example", "docker/postgres/init.sql"]
    for cf in config_files:
        src = os.path.join(project_root, cf)
        if not os.path.exists(src):
            raise FileNotFoundError(f"Fichier de configuration requis absent : {src}")
        dst = os.path.join(out, cf)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)
        sha = compute_sha256(dst)
        manifest_entries.append(f"{sha}  {cf}")
        print(f"Config copiée : {cf} (SHA: {sha[:8]}...)")

    for img in DOCKER_IMAGES:
        safe_name = img.replace("/", "_").replace(":", "_") + ".tar.gz"
        img_tar = os.path.join(images_dir, safe_name)
        if args.dry_run:
            with open(img_tar, "w", encoding="utf-8") as f:
                f.write(f"MOCK DOCKER IMAGE TARBALL: {img}\n")
            print(f"Dry-run: simulation d'archive Docker pour {img}")
        else:
            print(f"Export de l'image {img} via docker save...")
            tar_path = img_tar[:-3]
            with open(tar_path, "wb") as output:
                subprocess.run(["docker", "save", img], stdout=output, check=True)
            with open(tar_path, "rb") as source, gzip.open(img_tar, "wb") as destination:
                shutil.copyfileobj(source, destination)
            os.remove(tar_path)
        if not os.path.isfile(img_tar):
            raise FileNotFoundError(f"Archive Docker non générée : {img_tar}")
        sha = compute_sha256(img_tar)
        rel = os.path.relpath(img_tar, out).replace(os.sep, "/")
        manifest_entries.append(f"{sha}  {rel}")

    if args.dry_run:
        for model in OLLAMA_MODELS:
            model_name = model.replace("/", "_").replace(":", "_")
            with open(os.path.join(models_dir, f"{model_name}.gguf"), "w", encoding="utf-8") as f:
                f.write(f"MOCK OLLAMA MODEL: {model}\n")
    else:
        models_source = os.path.expanduser("~/.ollama/models")
        if not os.path.isdir(models_source) or not _directory_has_files(models_source):
            raise FileNotFoundError(
                f"Modèles Ollama requis absents ou dossier vide : {models_source}"
            )
        shutil.copytree(models_source, models_dir, dirs_exist_ok=True)

    for root, _, files in os.walk(models_dir):
        for filename in files:
            model_path = os.path.join(root, filename)
            rel = os.path.relpath(model_path, out).replace(os.sep, "/")
            manifest_entries.append(f"{compute_sha256(model_path)}  {rel}")

    generate_install_airgap_script(out)
    sh_path = os.path.join(out, "install_airgap.sh")
    manifest_entries.append(f"{compute_sha256(sh_path)}  install_airgap.sh")

    manifest_entries.sort()
    manifest_path = os.path.join(out, "manifest.sha256")
    with open(manifest_path, "w", encoding="utf-8") as f:
        f.write("\n".join(manifest_entries) + "\n")
    print(f"\nManifest cryptographique généré : {manifest_path} ({len(manifest_entries)} entrées certifiées).")
    print("\n[SUCCÈS] Bundle Air-Gap préparé pour déploiement déconnecté.")


if __name__ == "__main__":
    main()
