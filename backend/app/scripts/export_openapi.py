"""Writes docs/openapi.json from the running app definition. A backend test fails when the committed copy is stale,
and the frontend contract test checks every API call against it.  Usage (from backend/):
    python -m app.scripts.export_openapi"""
import json
from pathlib import Path

DOC = Path(__file__).resolve().parents[3] / "docs" / "openapi.json"


def render() -> str:
    from main import create_app
    from app.core.config import Settings
    app = create_app(Settings(expose_docs=True))  # schema is independent of environment; docs flag only enables the route
    return json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n"


if __name__ == "__main__":
    DOC.write_text(render(), encoding="utf-8")
    print(f"Wrote {DOC}")
