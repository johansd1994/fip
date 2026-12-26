"""Write docs/api/openapi.json from the application.

uv run python ops/scripts/export_openapi.py
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SNAPSHOT = ROOT / "docs" / "api" / "openapi.json"


def render() -> str:
    # Run as a script, neither the project nor the API package is on the path.
    for folder in (ROOT, ROOT / "apps" / "api" / "src"):
        if str(folder) not in sys.path:
            sys.path.append(str(folder))
    from football_api.main import app

    return (
        json.dumps(app.openapi(), indent=2, ensure_ascii=False, sort_keys=True) + "\n"
    )


if __name__ == "__main__":
    SNAPSHOT.write_text(render(), encoding="utf-8", newline="\n")
    print(f"Escrito {SNAPSHOT.relative_to(ROOT)}")
