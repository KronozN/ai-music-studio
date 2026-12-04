"""Write the API's OpenAPI document to packages/shared-types/openapi.json.

Usage: uv run python -m app.tools.export_openapi

Importing the app does not run its startup hook, so no Supabase settings are needed.
"""

import json
from pathlib import Path

from app.main import app

# services/api/app/tools/export_openapi.py -> the repository root is four levels up from here
OUTPUT_PATH = Path(__file__).resolve().parents[4] / "packages" / "shared-types" / "openapi.json"


def render_schema() -> str:
    # Sorted keys and a trailing newline keep the file stable between runs and machines.
    return json.dumps(app.openapi(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def main() -> int:
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(render_schema(), encoding="utf-8")
    print(f"Wrote {OUTPUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
