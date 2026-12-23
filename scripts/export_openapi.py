#!/usr/bin/env python3
"""
RAGTIME Backend — Export Déterministe du Contrat Officiel /openapi.json (Jalon 4 / TNR-01)
Génère ou vérifie le schéma OpenAPI 3.1.0 directement depuis l'application FastAPI sans
nécessiter de base de données ni de serveur HTTP actif.

Usage :
  python scripts/export_openapi.py               # Exporte ./openapi.json
  python scripts/export_openapi.py --check       # Vérifie zéro dérive (CI gate TNR-01)
"""

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import generate_openapi_schema, normalize_openapi_for_contract_diff


def render_openapi_json() -> str:
    """Sérialise de façon déterministe le schéma OpenAPI officiel RAGTIME."""
    schema = generate_openapi_schema()
    return json.dumps(schema, indent=2, ensure_ascii=False) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Exporte ou vérifie le schéma officiel RAGTIME /openapi.json.")
    parser.add_argument(
        "--output",
        type=Path,
        default=REPO_ROOT / "openapi.json",
        help="Chemin du fichier OpenAPI de destination (défaut: ./openapi.json).",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Vérifie que le fichier sur disque correspond exactement à app.openapi() (TNR-01).",
    )
    args = parser.parse_args()

    rendered = render_openapi_json()
    target: Path = args.output

    if args.check:
        if not target.exists():
            print(f"[ERREUR TNR-01] Fichier OpenAPI introuvable : {target}", file=sys.stderr)
            return 1
        current = normalize_openapi_for_contract_diff(json.loads(target.read_text(encoding="utf-8")))
        expected = normalize_openapi_for_contract_diff(json.loads(rendered))
        if current != expected:
            print(
                f"[ERREUR TNR-01] Dérive détectée entre {target} et le schéma FastAPI en direct. "
                "Exécutez `python scripts/export_openapi.py` pour régénérer le contrat.",
                file=sys.stderr,
            )
            return 1
        print(
            f"[PASS TNR-01] {target} est synchrone "
            f"({len(expected.get('paths', {}))} routes, {len(expected.get('components', {}).get('schemas', {}))} schémas)."
        )
        return 0

    target.write_text(rendered, encoding="utf-8")
    schema_obj = json.loads(rendered)
    print(
        f"[OK] Contrat OpenAPI exporté vers {target} : "
        f"{len(schema_obj.get('paths', {}))} routes, "
        f"{len(schema_obj.get('components', {}).get('schemas', {}))} schémas."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
