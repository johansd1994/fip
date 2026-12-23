# Football Intelligence Platform (FIP)

Plataforma local de ingeniería de datos, analítica futbolística, estadística, Machine Learning y Graph Intelligence. Proyecto de Johan Suarez.

> Estado: paquete de arranque y especificación v0.1.0 (22/12/2026). Incluye un scaffold de Sprint 00, no modelos entrenados ni integración real con proveedores. Todos los sprints requieren ejecución y verificación.

## Empieza aquí

1. Lee [alcance](docs/01-product-scope.md) y [arquitectura](docs/architecture/01-system.md).
2. Lee [roadmap](docs/02-roadmap.md), [estado](docs/03-project-status.md) y [Sprint 00](docs/sprints/00-engineering-baseline/README.md).
3. Abre [prototipo local](docs/design/prototype.html) en el navegador (datos sintéticos, sin red).
4. Sigue [Getting started Windows](docs/operations/01-local-setup.md).
5. Lee [AGENTS.md](AGENTS.md) o [CLAUDE.md](CLAUDE.md) antes de usar Codex CLI o Claude Code.
6. Usa [prompt de inicio](docs/04-development-prompt.md) para comenzar Sprint 00.

## Stack

Python 3.12 + uv · FastAPI · PostgreSQL 17 · React 19 + TypeScript + Vite 8 · Apache ECharts (planificado) · SQLAlchemy/Alembic · Docker Compose · Ruff/Black · pytest · NetworkX · scikit-learn · MLflow. Graph ML y PyTorch Geometric en fases avanzadas. Ver [matriz](docs/architecture/02-stack.md).

## Arranque local (Git Bash en Windows)

Requisitos: Git, uv, Python 3.12, Node 22 LTS >=22.12, npm y Docker Desktop (Compose v2). Desde la raíz:

```bash
cp .env.example .env
# Cambiar POSTGRES_PASSWORD y DATABASE_URL de manera consistente antes de iniciar.
docker compose up -d postgres
uv sync --group dev --group analysis
uv run alembic upgrade head
uv run python -m uvicorn football_api.main:app --host 127.0.0.1 --port 8000 --reload --app-dir apps/api/src
```

En otra terminal:

```bash
cd apps/web
npm install
npm run dev
```

- Interfaz: http://localhost:5173
- Swagger: http://127.0.0.1:8000/docs
- Liveness: http://127.0.0.1:8000/api/v1/health
- Readiness (DB): http://127.0.0.1:8000/api/v1/ready

En Sprint 00, tras resolver y probar, comprometer `uv.lock` y `apps/web/package-lock.json`; usar sincronización bloqueada en siguientes ejecuciones. No hay API key necesaria para el scaffold. Los datos reales se habilitan únicamente tras Sprint 01 y revisión de términos.

## Estructura (adaptada del template)

```
apps/api/src/football_api/  # Adaptador HTTP
apps/web/src/              # React
src/domain/                # Entidades, invariantes
src/application/           # Casos de uso, puertos
src/adapters/              # PostgreSQL, proveedores
src/pipelines/             # ETL, scheduling
src/analytics/             # KPIs
src/ml/                    # Features, entrenamiento e inferencia
src/graph/                 # Construcción, métricas y embeddings
src/dl/gnn/                 # GNN
src/{config,core,common,services,observability}/
migrations/               # Alembic
configs/                  # Políticas configurables no secretas
data/{raw,external,interim,processed}/
models/ notebooks/ artifacts/ reports/
ops/docker/ ops/scripts/
tests/{unit,integration,e2e,fixtures}/
docs/adr/ docs/sprints/ docs/design/ ...
```

No se incluyen agentes, LLM, RAG, Kubernetes, servicios cloud, cuotas de apuestas ni scraping. El código del scaffold sólo comprueba el entorno. Los modelos y pantallas de negocio se construyen por sprint.

## Calidad

```bash
uv run ruff check .
uv run black --check .
uv run pytest
cd apps/web && npm run typecheck && npm run build && npm test
```

Fuente de verdad: decisiones aprobadas en docs/adr, contrato y modelo de datos; los planes por sprint se versionan antes de ejecutar. [Índice de documentación](docs/README.md).
