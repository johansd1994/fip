#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
uv run ruff check .
uv run black --check .
uv run pytest
(cd apps/web && npm run typecheck && npm test && npm run build)
