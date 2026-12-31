#!/usr/bin/env python3
"""
RAGTIME — Script de Packaging Air-Gap Souverain & Offline (US-DEVOPS-08)
Extrait les images Docker en archives .tar.gz, archive les modèles Ollama GGUF
et produit un bundle d'installation 100% autonome sans connexion Internet.
"""

import argparse
import gzip
import hashlib
import json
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


def _normalize_ollama_model(model: str) -> str:
    """Ajoute le tag latest lorsqu'il est omis."""
    if ":" not in model.rsplit("/", 1)[-1]:
        return f"{model}:latest"
    return model


def _model_manifest_relative_path(model: str) -> str:
    """Construit le chemin du manifeste dans le store Ollama."""
    normalized = _normalize_ollama_model(model)
    name, tag = normalized.rsplit(":", 1)
    parts = name.split("/")
    if parts[0] == "registry.ollama.ai":
        parts = parts[1:]
    if len(parts) == 1:
        parts.insert(0, "library")
    return os.path.join("manifests", "registry.ollama.ai", *parts, tag)


def _ollama_blob_relative_path(digest: str) -> str:
    """Valide un digest SHA-256 et retourne son chemin de blob."""
    algorithm, separator, value = digest.partition(":")
    if (
        algorithm != "sha256"
        or not separator
        or len(value) != 64
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise ValueError(f"Digest Ollama invalide : {digest}")
    return os.path.join("blobs", f"sha256-{value}")


def copy_required_ollama_models(models_source: str, models_dir: str) -> None:
    """Copie uniquement les fichiers référencés par les modèles autorisés."""
    required_files = set()
    for model in OLLAMA_MODELS:
        normalized = _normalize_ollama_model(model)
        manifest_relative = _model_manifest_relative_path(model)
        manifest_path = os.path.join(models_source, manifest_relative)
        if not os.path.isfile(manifest_path):
            raise FileNotFoundError(
                f"Manifeste Ollama requis absent pour {normalized} : {manifest_path}"
            )
        with open(manifest_path, encoding="utf-8") as manifest_file:
            manifest = json.load(manifest_file)
        descriptors = [manifest.get("config", {})] + manifest.get("layers", [])
        for descriptor in descriptors:
            digest = descriptor.get("digest")
            if not digest:
                raise ValueError(f"Digest absent dans le manifeste Ollama de {normalized}")
            blob_relative = _ollama_blob_relative_path(digest)
            blob_path = os.path.join(models_source, blob_relative)
            if not os.path.isfile(blob_path):
                raise FileNotFoundError(
                    f"Blob Ollama requis absent pour {normalized} : {blob_path}"
                )
            expected_digest = digest.split(":", 1)[1]
            if compute_sha256(blob_path) != expected_digest:
                raise ValueError(
                    f"Blob Ollama corrompu pour {normalized} : {blob_path}"
                )
            required_files.add(blob_relative)
            metadata_relative = os.path.join(
                "metadata", f"sha256-{expected_digest}.json"
            )
            if os.path.isfile(os.path.join(models_source, metadata_relative)):
                required_files.add(metadata_relative)
        required_files.add(manifest_relative)
    for relative_path in sorted(required_files):
        source = os.path.join(models_source, relative_path)
        destination = os.path.join(models_dir, relative_path)
        os.makedirs(os.path.dirname(destination), exist_ok=True)
        shutil.copy2(source, destination)


def _write_mock_ollama_store(models_dir: str) -> None:
    for model in OLLAMA_MODELS:
        normalized = _normalize_ollama_model(model)
        config_content = f"MOCK OLLAMA CONFIG: {normalized}\n".encode()
        layer_content = f"MOCK OLLAMA MODEL: {normalized}\n".encode()
        descriptors = []
        for media_type, content in (
            ("application/vnd.ollama.image.config.v1+json", config_content),
            ("application/vnd.ollama.image.model.v1+json", layer_content),
        ):
            digest = hashlib.sha256(content).hexdigest()
            blob_path = os.path.join(models_dir, "blobs", f"sha256-{digest}")
            os.makedirs(os.path.dirname(blob_path), exist_ok=True)
            with open(blob_path, "wb") as blob_file:
                blob_file.write(content)
            descriptors.append(
                {"mediaType": media_type, "digest": f"sha256:{digest}"}
            )
        manifest_path = os.path.join(
            models_dir, _model_manifest_relative_path(model)
        )
        os.makedirs(os.path.dirname(manifest_path), exist_ok=True)
        with open(manifest_path, "w", encoding="utf-8") as manifest_file:
            json.dump(
                {
                    "schemaVersion": 2,
                    "config": descriptors[0],
                    "layers": [descriptors[1]],
                },
                manifest_file,
            )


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
ollama_base_url="${OLLAMA_BASE_URL-}"
if [ -z "${OLLAMA_BASE_URL+x}" ]; then
    ollama_base_url="$(
        awk '
            /^[[:space:]]*(export[[:space:]]+)?OLLAMA_BASE_URL[[:space:]]*=/ {
                value = $0
                sub(/^[^=]*=/, "", value)
                sub(/[[:space:]]+#.*$/, "", value)
                gsub(/^[[:space:]]+|[[:space:]]+$/, "", value)
                found = 1
            }
            END {
                if (found) {
                    print value
                }
            }
        ' .env
    )"
fi
case "$ollama_base_url" in
    *localhost*|*127.0.0.1*|*::1*|*0.0.0.0*)
        echo "ERREUR: OLLAMA_BASE_URL pointe vers un loopback ; utilisez http://host.docker.internal:11434 pour Ollama natif." >&2
        exit 1
        ;;
    "")
        echo "[OK] OLLAMA_BASE_URL non défini : défaut Compose host.docker.internal utilisé."
        ;;
    *)
        echo "[OK] OLLAMA_BASE_URL explicite conservé, sans réécriture."
        ;;
esac

# 3. Chargement des images Docker locales
echo "--> [3/5] Chargement des images Docker dans le registre local..."
expected_images=(
    "pgvector_pgvector_pg16.tar.gz pgvector/pgvector:pg16"
    "redis_7-alpine.tar.gz redis:7-alpine"
    "ragtime-backend_local.tar.gz ragtime-backend:local"
    "ragtime-arq-worker_local.tar.gz ragtime-arq-worker:local"
    "ragtime-frontend_local.tar.gz ragtime-frontend:local"
)
for entry in "${expected_images[@]}"; do
    archive="${entry%% *}"
    image="${entry#* }"
    if [ ! -f "images/$archive" ]; then
        echo "ERREUR: Archive Docker attendue absente: images/$archive" >&2
        exit 1
    fi
    echo "Chargement de images/$archive..."
    docker load -i "images/$archive"
    if ! docker image inspect "$image" >/dev/null 2>&1; then
        echo "ERREUR: Image Docker attendue absente: $image" >&2
        exit 1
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
manifest_contains() {
    awk -v path="$1" '
        {
            entry = $0
            sub(/^[^[:space:]]+[[:space:]]+/, "", entry)
            sub(/\r$/, "", entry)
            if (entry == path) {
                found = 1
            }
        }
        END {
            exit(found ? 0 : 1)
        }
    ' manifest.sha256
}
required_model_manifests=(
    "models/manifests/registry.ollama.ai/library/llama3.2/3b"
    "models/manifests/registry.ollama.ai/library/nomic-embed-text/latest"
)
for manifest in "${required_model_manifests[@]}"; do
    if [ ! -f "$manifest" ] || ! manifest_contains "$manifest"; then
        echo "ERREUR: Manifeste Ollama requis absent du bundle: $manifest" >&2
        exit 1
    fi
    digest_count=0
    while IFS= read -r digest; do
        digest_count=$((digest_count + 1))
        blob="models/blobs/sha256-${digest#sha256:}"
        if [ ! -f "$blob" ] || ! manifest_contains "$blob"; then
            echo "ERREUR: Blob Ollama requis absent du bundle: $blob" >&2
            exit 1
        fi
    done < <(grep -oE 'sha256:[0-9a-f]{64}' "$manifest" | sort -u)
    if [ "$digest_count" -eq 0 ]; then
        echo "ERREUR: Manifeste Ollama sans blob requis: $manifest" >&2
        exit 1
    fi
done
mkdir -p ~/.ollama/models
cp -r models/. ~/.ollama/models/
echo "[OK] Modèles restaurés."
models_present() {
    ollama list 2>/dev/null | awk 'NR == 1 && $1 == "NAME" {next} {print $1}' | grep -Fx -- "$1" >/dev/null
}
for model in llama3.2:3b nomic-embed-text:latest; do
    if ! models_present "$model"; then
        echo "ERREUR: Modèle Ollama requis absent: $model" >&2
        exit 1
    fi
done

# 5. Lancement de la stack Docker Compose sans réseau
echo "--> [5/5] Démarrage de la stack souveraine hors ligne..."
docker compose up -d --no-build --pull never

# Vérification finale : healthchecks Compose et /health
wait_for_health() {
    local timeout="${AIRGAP_HEALTH_TIMEOUT:-180}"
    local deadline=$((SECONDS + timeout))
    local service container_id status ready

    while [ "$SECONDS" -lt "$deadline" ]; do
        ready=1
        for service in postgresql redis backend arq-worker frontend; do
            container_id="$(docker compose ps -q "$service" 2>/dev/null || true)"
            if [ -z "$container_id" ]; then
                ready=0
                break
            fi
            status="$(docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$container_id" 2>/dev/null || true)"
            if [ "$status" != "healthy" ] && [ "$status" != "running" ]; then
                ready=0
                break
            fi
        done

        if [ "$ready" -eq 1 ]; then
            if ! docker compose exec -T frontend wget -qO- http://127.0.0.1/ >/dev/null 2>&1; then
                ready=0
            fi
            if ! docker compose exec -T arq-worker sh -c 'grep -aq arq /proc/1/cmdline' >/dev/null 2>&1; then
                ready=0
            fi
        fi

        if [ "$ready" -eq 1 ]; then
            if docker compose exec -T backend python -c 'import json, urllib.request; response = json.load(urllib.request.urlopen("http://localhost:8000/health", timeout=5)); assert response.get("status") == "healthy"' >/dev/null 2>&1; then
                echo "[OK] Healthchecks Compose, frontend, worker et /health validés."
                return 0
            fi
        fi
        sleep 5
    done

    echo "ERREUR: healthchecks Compose ou /health non valides après ${timeout}s." >&2
    docker compose ps >&2 || true
    return 1
}

wait_for_health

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
    if os.path.exists(out) and os.listdir(out):
        raise FileExistsError(f"Dossier de sortie non vide : {out}")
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
        _write_mock_ollama_store(models_dir)
    else:
        models_source = os.path.expanduser("~/.ollama/models")
        if not os.path.isdir(models_source) or not _directory_has_files(models_source):
            raise FileNotFoundError(
                f"Modèles Ollama requis absents ou dossier vide : {models_source}"
            )
        copy_required_ollama_models(models_source, models_dir)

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
