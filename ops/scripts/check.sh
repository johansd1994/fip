#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
uv run ruff check .
uv run black --check .
uv run mypy src/config src/application src/domain src/adapters src/pipelines src/analytics src/ml
# The API package lives under apps/api/src, outside the project's import root.
MYPYPATH=apps/api/src uv run mypy --explicit-package-bases -p football_api
uv run pytest
(cd apps/web && npm run typecheck && npm test && npm run build)
