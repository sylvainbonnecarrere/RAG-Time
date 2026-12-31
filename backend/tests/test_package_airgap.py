"""Tests du fail-closed du manifeste air-gap."""

import subprocess
from pathlib import Path

from scripts.package_airgap import generate_install_airgap_script


def _generate_installer(tmp_path: Path) -> Path:
    generate_install_airgap_script(str(tmp_path))
    return tmp_path / "install_airgap.sh"


def test_missing_manifest_fails_closed(tmp_path: Path):
    script = _generate_installer(tmp_path)

    result = subprocess.run(
        ["bash", str(script)],
        cwd=tmp_path,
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
        capture_output=True,
        text=True,
    )

    assert result.returncode != 0
    assert "docker" not in result.stdout + result.stderr
