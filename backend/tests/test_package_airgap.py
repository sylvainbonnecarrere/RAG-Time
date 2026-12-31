"""Tests du fail-closed du manifeste air-gap."""

import importlib.util
import subprocess
import sys
from pathlib import Path

SCRIPT_PATH = Path(__file__).parents[2] / "scripts" / "package_airgap.py"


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


def test_missing_manifest_fails_closed(tmp_path: Path):
    script = _generate_installer(tmp_path)

    result = subprocess.run(
        ["bash", str(script)],
        cwd=tmp_path,
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 1
    assert "manifest.sha256 absent" in result.stderr
    assert "docker" not in result.stdout + result.stderr


def test_corrupted_manifest_fails_closed(tmp_path: Path):
    script = _generate_installer(tmp_path)
    (tmp_path / "manifest.sha256").write_text(f"{'0' * 64}  missing.txt\n", encoding="utf-8")

    result = subprocess.run(
        ["bash", str(script)],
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


def test_missing_env_fails_before_docker(tmp_path: Path, monkeypatch):
    _run_dry_run(tmp_path, monkeypatch)

    result = subprocess.run(
        ["bash", str(tmp_path / "install_airgap.sh")],
        cwd=tmp_path,
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 1
    assert ".env requis" in result.stderr
    assert "Chargement de" not in result.stdout
