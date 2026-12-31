"""Tests du fail-closed du manifeste air-gap."""

import hashlib
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT_PATH = Path(__file__).parents[2] / "scripts" / "package_airgap.py"

bash_required = pytest.mark.skipif(
    os.name == "nt" and not os.environ.get("RAGTIME_BASH"),
    reason="Sous Windows, définir RAGTIME_BASH vers WSL2/Git Bash",
)


def _bash_command() -> list[str]:
    return [os.environ.get("RAGTIME_BASH", "bash")]


def _load_module():
    spec = importlib.util.spec_from_file_location("package_airgap", SCRIPT_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _generate_installer(tmp_path: Path) -> Path:
    module = _load_module()
    module.generate_install_airgap_script(str(tmp_path))
    return tmp_path / "install_airgap.sh"


def _run_dry_run(tmp_path: Path, monkeypatch) -> None:
    module = _load_module()
    monkeypatch.setattr(
        sys,
        "argv",
        ["package_airgap.py", "--dry-run", "--output-dir", str(tmp_path)],
    )
    module.main()


@bash_required
def test_missing_manifest_fails_closed(tmp_path: Path):
    script = _generate_installer(tmp_path)

    result = subprocess.run(
        _bash_command() + [str(script)],
        cwd=tmp_path,
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 1
    assert "manifest.sha256 absent" in result.stderr
    assert "docker" not in result.stdout + result.stderr


@bash_required
def test_corrupted_manifest_fails_closed(tmp_path: Path):
    script = _generate_installer(tmp_path)
    (tmp_path / "manifest.sha256").write_text(f"{'0' * 64}  missing.txt\n", encoding="utf-8")

    result = subprocess.run(
        _bash_command() + [str(script)],
        cwd=tmp_path,
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode != 0
    assert "docker" not in result.stdout + result.stderr


def test_dry_run_bundle_contains_images_models_and_manifest(tmp_path: Path, monkeypatch):
    module = _load_module()
    _run_dry_run(tmp_path, monkeypatch)

    for image in module.DOCKER_IMAGES:
        archive_name = image.replace("/", "_").replace(":", "_") + ".tar.gz"
        assert (tmp_path / "images" / archive_name).is_file()

    model_files = [path for path in (tmp_path / "models").rglob("*") if path.is_file()]
    assert model_files

    init_sql = tmp_path / "docker" / "postgres" / "init.sql"
    assert init_sql.is_file()
    role_definition = (
        init_sql.read_text(encoding="utf-8")
        .split("CREATE ROLE ragtime_app", 1)[1]
        .split(";", 1)[0]
    )
    assert "NOLOGIN" in role_definition
    assert "PASSWORD" not in role_definition

    manifest = (tmp_path / "manifest.sha256").read_text(encoding="utf-8")
    assert "docker/postgres/init.sql" in manifest
    for image in module.DOCKER_IMAGES:
        archive_name = image.replace("/", "_").replace(":", "_") + ".tar.gz"
        assert f"images/{archive_name}" in manifest
    for model_file in model_files:
        relative_path = model_file.relative_to(tmp_path).as_posix()
        assert relative_path in manifest


def test_installer_requires_env_and_disables_build_and_pull(tmp_path: Path, monkeypatch):
    _run_dry_run(tmp_path, monkeypatch)
    installer = (tmp_path / "install_airgap.sh").read_text(encoding="utf-8")

    assert 'if [ ! -f ".env" ]' in installer
    assert "docker compose up -d --no-build --pull never" in installer
    assert "expected_images" in installer
    assert "docker image inspect" in installer
    assert "ollama list" in installer
    assert "grep -Fx" in installer
    assert "wait_for_health" in installer
    assert "frontend wget" in installer
    assert "grep -aq arq" in installer


@bash_required
def test_missing_env_fails_before_docker(tmp_path: Path, monkeypatch):
    _run_dry_run(tmp_path, monkeypatch)

    result = subprocess.run(
        _bash_command() + [str(tmp_path / "install_airgap.sh")],
        cwd=tmp_path,
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 1
    assert ".env requis" in result.stderr
    assert "Chargement de" not in result.stdout


def _make_ollama_store(root: Path) -> dict[str, dict[str, str]]:
    models = [
        ("llama3.2:3b", "manifests/registry.ollama.ai/library/llama3.2/3b"),
        (
            "nomic-embed-text:latest",
            "manifests/registry.ollama.ai/library/nomic-embed-text/latest",
        ),
        ("ministral-3:8b", "manifests/registry.ollama.ai/library/ministral-3/8b"),
    ]
    digests = {}
    for model, relative_manifest in models:
        config_content = f"config:{model}".encode()
        layer_content = f"layer:{model}".encode()
        config_digest = hashlib.sha256(config_content).hexdigest()
        layer_digest = hashlib.sha256(layer_content).hexdigest()
        manifest_path = root / relative_manifest
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(
            json.dumps(
                {
                    "schemaVersion": 2,
                    "config": {"digest": f"sha256:{config_digest}"},
                    "layers": [
                        {
                            "mediaType": "application/vnd.ollama.image.model",
                            "digest": f"sha256:{layer_digest}",
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
        for digest, content in (
            (config_digest, config_content),
            (layer_digest, layer_content),
        ):
            blob = root / "blobs" / f"sha256-{digest}"
            blob.parent.mkdir(parents=True, exist_ok=True)
            blob.write_bytes(content)
        metadata = root / "metadata" / f"sha256-{layer_digest}.json"
        metadata.parent.mkdir(parents=True, exist_ok=True)
        metadata.write_text("{}", encoding="utf-8")
        digests[model] = {"config": config_digest, "layer": layer_digest}
    return digests


def test_ollama_allowlist_copies_only_required_model_files(tmp_path: Path):
    module = _load_module()
    source = tmp_path / "source"
    destination = tmp_path / "destination"
    digests = _make_ollama_store(source)

    module.copy_required_ollama_models(str(source), str(destination))

    expected = {
        "manifests/registry.ollama.ai/library/llama3.2/3b",
        "manifests/registry.ollama.ai/library/nomic-embed-text/latest",
    }
    for model in ("llama3.2:3b", "nomic-embed-text:latest"):
        for kind in ("config", "layer"):
            expected.add(f"blobs/sha256-{digests[model][kind]}")
        expected.add(f"metadata/sha256-{digests[model]['layer']}.json")
    actual = {
        path.relative_to(destination).as_posix()
        for path in destination.rglob("*")
        if path.is_file()
    }
    assert actual == expected


def test_ollama_allowlist_fails_before_copy_when_required_blob_is_missing(tmp_path: Path):
    module = _load_module()
    source = tmp_path / "source"
    destination = tmp_path / "destination"
    digests = _make_ollama_store(source)
    (source / "blobs" / f"sha256-{digests['nomic-embed-text:latest']['layer']}").unlink()

    with pytest.raises(FileNotFoundError, match="nomic-embed-text:latest"):
        module.copy_required_ollama_models(str(source), str(destination))

    assert not destination.exists() or not any(destination.rglob("*"))


def test_ollama_allowlist_rejects_blob_with_mismatched_digest(tmp_path: Path):
    module = _load_module()
    source = tmp_path / "source"
    destination = tmp_path / "destination"
    digests = _make_ollama_store(source)
    blob = source / "blobs" / f"sha256-{digests['nomic-embed-text:latest']['layer']}"
    blob.write_bytes(b"corrupted")

    with pytest.raises(ValueError, match="Blob Ollama corrompu"):
        module.copy_required_ollama_models(str(source), str(destination))

    assert not destination.exists() or not any(destination.rglob("*"))


FAKE_DOCKER = r"""#!/usr/bin/env bash
if [ "$1" = "compose" ] && [ "$2" = "up" ]; then
  exit 0
fi
if [ "$1" = "compose" ] && [ "$2" = "ps" ] && [ "$3" = "-q" ]; then
  if [ "$FAKE_HEALTH_MODE" = "timeout" ] && [ "$4" = "frontend" ]; then
    exit 0
  fi
  printf 'cid-%s\n' "$4"
  exit 0
fi
if [ "$1" = "inspect" ]; then
  cid="${@: -1}"
  service="${cid#cid-}"
  case "$service" in
    postgresql|redis)
      printf 'healthy\n'
      ;;
    backend)
      if [ "$FAKE_HEALTH_MODE" = "unhealthy" ]; then
        printf 'unhealthy\n'
      else
        printf 'healthy\n'
      fi
      ;;
    *)
      printf 'running\n'
      ;;
  esac
  exit 0
fi
if [ "$1" = "compose" ] && [ "$2" = "exec" ]; then
  [ "$FAKE_HEALTH_MODE" = "healthy" ]
  exit $?
fi
if [ "$1" = "compose" ] && [ "$2" = "ps" ]; then
  exit 0
fi
exit 0
"""

FAKE_OLLAMA = r"""#!/usr/bin/env bash
if [ "$1" = "list" ]; then
  printf 'llama3.2:3b\nnomic-embed-text:latest\n'
fi
exit 0
"""


VALID_ENV = "OLLAMA_BASE_URL=http://host.docker.internal:11434\n"


def _copy_env_example(bundle: Path) -> None:
    (bundle / ".env").write_bytes((bundle / ".env.example").read_bytes())


def _remove_required_bundle_blob(bundle: Path) -> None:
    blob = next((bundle / "models" / "blobs").iterdir())
    relative_path = blob.relative_to(bundle).as_posix()
    blob.unlink()
    manifest = bundle / "manifest.sha256"
    lines = manifest.read_text(encoding="utf-8").splitlines()
    remaining = [line for line in lines if not line.endswith(f"  {relative_path}")]
    assert len(remaining) == len(lines) - 1
    manifest.write_text("\n".join(remaining) + "\n", encoding="utf-8")


def _run_installer_with_fake_docker(
    tmp_path: Path,
    monkeypatch,
    mode: str,
    ollama_script: str = FAKE_OLLAMA,
    mutate_bundle=None,
):
    _run_dry_run(tmp_path, monkeypatch)
    if mutate_bundle is not None:
        mutate_bundle(tmp_path)
    if not (tmp_path / ".env").exists():
        (tmp_path / ".env").write_text(VALID_ENV, encoding="utf-8")
    fake_bin = tmp_path / "fake-bin"
    fake_bin.mkdir()
    executables = {
        "docker": FAKE_DOCKER,
        "ollama": ollama_script,
        "sleep": "#!/usr/bin/env bash\nexit 0\n",
    }
    for name, content in executables.items():
        executable = fake_bin / name
        executable.write_text(content, encoding="utf-8")
        executable.chmod(0o755)
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("PATH", f"{fake_bin}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("FAKE_HEALTH_MODE", mode)
    monkeypatch.setenv("AIRGAP_HEALTH_TIMEOUT", "1")
    monkeypatch.delenv("OLLAMA_BASE_URL", raising=False)
    return subprocess.run(
        _bash_command() + [str(tmp_path / "install_airgap.sh")],
        cwd=tmp_path,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


@bash_required
def test_installer_healthcheck_healthy(tmp_path: Path, monkeypatch):
    result = _run_installer_with_fake_docker(tmp_path, monkeypatch, "healthy")
    assert result.returncode == 0
    assert "DÉPLOIEMENT AIR-GAP EFFECTUÉ AVEC SUCCÈS" in result.stdout
    assert (tmp_path / ".env").read_text(encoding="utf-8") == VALID_ENV


@bash_required
@pytest.mark.parametrize("mode", ["unhealthy", "timeout", "degraded"])
def test_installer_healthcheck_fail_closed(tmp_path: Path, monkeypatch, mode: str):
    result = _run_installer_with_fake_docker(tmp_path, monkeypatch, mode)
    assert result.returncode != 0
    assert "healthchecks Compose ou /health non valides" in result.stderr
    assert "DÉPLOIEMENT AIR-GAP EFFECTUÉ AVEC SUCCÈS" not in result.stdout


@bash_required
def test_installer_rejects_similar_model_names(tmp_path: Path, monkeypatch):
    near_match = FAKE_OLLAMA.replace("llama3.2:3b", "llama3.2:3b-extra").replace(
        "nomic-embed-text:latest", "nomic-embed-text:latest-extra"
    )
    result = _run_installer_with_fake_docker(tmp_path, monkeypatch, "healthy", near_match)
    assert result.returncode != 0
    assert "Modèle Ollama requis absent" in result.stderr
    assert "Démarrage de la stack" not in result.stdout


@bash_required
def test_installer_rejects_incomplete_bundle_with_installed_models(
    tmp_path: Path, monkeypatch
):
    result = _run_installer_with_fake_docker(
        tmp_path,
        monkeypatch,
        "healthy",
        mutate_bundle=_remove_required_bundle_blob,
    )

    assert result.returncode != 0
    assert "Blob Ollama requis absent du bundle" in result.stderr
    assert "Démarrage de la stack" not in result.stdout


@bash_required
def test_installer_rejects_copied_env_example_before_docker(
    tmp_path: Path, monkeypatch
):
    result = _run_installer_with_fake_docker(
        tmp_path,
        monkeypatch,
        "healthy",
        mutate_bundle=_copy_env_example,
    )

    assert result.returncode != 0
    assert "OLLAMA_BASE_URL" in result.stderr
    assert "host.docker.internal" in result.stderr
    assert "Chargement de" not in result.stdout
    assert "Démarrage de la stack" not in result.stdout
    assert (tmp_path / ".env").read_bytes() == (tmp_path / ".env.example").read_bytes()


def test_packaging_rejects_non_empty_output_dir(tmp_path: Path, monkeypatch):
    output = tmp_path / "bundle"
    output.mkdir()
    (output / ".env").write_text("placeholder", encoding="utf-8")
    (output / "models").mkdir()
    (output / "models" / "stale.bin").write_text("stale", encoding="utf-8")

    with pytest.raises(FileExistsError, match="Dossier de sortie non vide"):
        _run_dry_run(output, monkeypatch)

    assert (output / ".env").read_text(encoding="utf-8") == "placeholder"
    assert (output / "models" / "stale.bin").read_text(encoding="utf-8") == "stale"
    assert not (output / "images").exists()
    assert not (output / "manifest.sha256").exists()
