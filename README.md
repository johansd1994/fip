# Football Intelligence Platform (FIP)

Plataforma local de ingeniería de datos, analítica futbolística, estadística, Machine Learning y Graph Intelligence. Proyecto de Johan Suarez.

> Estado al 27/12/2026: Sprints 00 a 08 completados (ingesta de API-Football, base de datos, análisis exploratorio, features previas al partido, modelos, API e interfaz). En los 1.752 partidos de 2023/24, el modelo más simple basado en Elo fue el mejor o empató con los demás. La interfaz muestra partidos, equipos, jugadores, modelos y datos. Ver [estado](docs/03-project-status.md).

## Empieza aquí

1. Lee [alcance](docs/01-product-scope.md) y [arquitectura](docs/architecture/01-system.md).
2. Lee [roadmap](docs/02-roadmap.md) y [estado](docs/03-project-status.md).
3. Abre [prototipo local](docs/design/prototype.html) en el navegador (datos sintéticos, sin red).
4. Sigue [Getting started Windows](docs/operations/01-local-setup.md).
5. Lee [AGENTS.md](AGENTS.md) o [CLAUDE.md](CLAUDE.md) antes de usar Codex CLI o Claude Code.

## Stack

Python 3.12 + uv · FastAPI · PostgreSQL 17 · React 19 + TypeScript + Vite 8 · Apache ECharts (planificado) · SQLAlchemy/Alembic · Docker Compose · Ruff/Black · pytest · NetworkX · scikit-learn · MLflow. Graph ML y PyTorch Geometric en fases avanzadas. Ver [matriz](docs/architecture/02-stack.md).

## Ver la aplicación (uso diario)

Con la instalación inicial ya hecha. Abre Docker Desktop, espera a que termine de iniciar y usa dos terminales Git Bash, ambas desde la raíz del proyecto.

**Terminal 1: base de datos y backend**

```bash
docker compose up -d postgres
uv run python -m uvicorn football_api.main:app --host 127.0.0.1 --port 8000 --reload --reload-dir apps/api/src --reload-dir src --app-dir apps/api/src
```

**Terminal 2: frontend**

```bash
cd apps/web
npm run dev
```

| Dirección | Qué debe mostrar |
|---|---|
| http://127.0.0.1:5173 | El inicio: filtros, indicadores de una competición y lista de partidos |
| http://127.0.0.1:8000/docs | La documentación interactiva de la API |
| http://127.0.0.1:8000/api/v1/ready | `{"status":"ready","database":true}` |

**En vivo** (Sprint 09): la pantalla «En vivo» muestra los partidos del día con lo último que guardó el [seguimiento](docs/operations/02-runbook.md#seguimiento-en-vivo-s09); se actualiza cada varios minutos, no es tiempo real.

**En la interfaz** (Sprint 08): filtros de competición, temporada y fechas guardados en la dirección, indicadores al elegir una competición, partidos en hora de Bogotá y tema claro u oscuro. Al abrir un partido: resultado, probabilidades calculadas para evaluar el modelo (no publicadas antes del partido), matriz de marcadores, lesiones, eventos y estadísticas cuando se recopilaron. «Equipos» muestra indicadores, comparación y evolución; «Jugadores», la búsqueda y las estadísticas recopiladas. «Modelos» compara las versiones evaluadas, con intervalos y calibración; la promoción sigue siendo un comando. «Datos» muestra cuota, cobertura, ingestas y los trabajos locales. «En vivo» y «Grafos», en los Sprints 09 y 10.

Al cambiar el contrato de la API, `npm run types` (en `apps/web`) regenera los tipos.

![Inicio con datos sintéticos: indicadores y lista de partidos inventados](docs/sprints/08-frontend-dashboards/captures/inicio-1440-dark.png)

*Captura con datos sintéticos: equipos y cifras inventados. [Más capturas](docs/sprints/08-frontend-dashboards/captures/).*

**Pruebas de extremo a extremo** (en `apps/web`; requieren Microsoft Edge instalado, no descargan navegadores y no usan la base ni el proveedor):

```bash
npm run test:e2e    # compila, levanta la interfaz (4183) y una API sintética (4182), prueba y las detiene
npm run captures    # regenera las capturas públicas
```

**Explorar la API** (con el backend en marcha): en http://127.0.0.1:8000/docs puedes probar cada ruta. Ejemplos:

- http://127.0.0.1:8000/api/v1/leagues
- http://127.0.0.1:8000/api/v1/fixtures?season=2024&limit=10
- http://127.0.0.1:8000/api/v1/teams?search=madrid

**Trabajos locales** (apagados por defecto). Recalculan datos ya guardados, sin consultar al proveedor:

1. Una vez: `uv run alembic upgrade head` (migración 0013).
2. Añade `JOBS_ENABLED=true` a `.env` y reinicia el backend.
3. En una tercera terminal, el worker: `uv run python -m src.pipelines.jobs.cli work` (`Ctrl+C` para salir; con `--drain` sale al vaciar la cola).
4. En la pantalla «Datos», pide el trabajo y sigue su estado. También se puede desde `/docs`: prueba `POST /api/v1/jobs` con `{"type": "refresh_metrics", "idempotency_key": "prueba-0001"}` y consulta el `job_id` en `GET /api/v1/jobs/{job_id}`. Desde otro cliente hay que enviar la cabecera `Origin`, por ejemplo `-H "Origin: http://127.0.0.1:8000"`.

Los tipos son `refresh_metrics` y `build_features` ([detalle](docs/api/01-contract.md#trabajos-sprint-07-entrega-4)).

Si esas rutas responden 404 con el backend abierto desde antes de actualizar el código, reinícialo.

**Para detener:** `Ctrl+C` en cada terminal. `docker compose stop` detiene la base y conserva los datos. No uses `docker compose down -v`: borra la base.

| Problema | Solución |
|---|---|
| Error «no respondió» o «No se pudo conectar» en la pantalla | El backend no está corriendo: revisa la terminal 1 y pulsa «Reintentar» |
| «El recurso solicitado no existe» en los indicadores | El backend está abierto desde antes de actualizar: reinícialo |
| `"database":false` | Docker está cerrado o la base aún inicia: `docker compose ps` debe decir `healthy` |
| Puerto 8000 o 5173 ocupado | Ya hay otra copia abierta: ciérrala con `Ctrl+C` en su terminal |
| Error de módulo o paquete tras actualizar el código | Repite `uv sync --group dev --group analysis --group models --group ml` y `npm ci` en `apps/web` |

Para ver el diseño previsto de la aplicación, abre el [prototipo](docs/design/prototype.html) en el navegador: usa datos sintéticos. Los primeros resultados reales están en el [reporte exploratorio](reports/s03-eda/report.md).

## Modelos (Sprint 05)

Con las métricas y features al día:

```bash
uv run python -m src.pipelines.models.cli evaluate
uv run python -m src.pipelines.models.cli predict --fixture-id N --model m1
```

El reporte queda en `reports/generated/models` (ignorado por Git). El publicado está en [reports/s05-models](reports/s05-models/report.md) y las fichas de los modelos en `models/statistical/`. No es asesoramiento de apuestas.

## Boosting (Sprint 06)

```bash
uv run python -m src.pipelines.models.cli evaluate-boosting
```

Compara XGBoost y LightGBM con Elo usando el protocolo del Sprint 05 y añade una ablación informativa. El reporte queda en `reports/generated/boosting`; el publicado está en [reports/s06-boosting](reports/s06-boosting/report.md) y las fichas en `models/supervised`. En 2023/24 ninguno superó a Elo.

### Registro y campeón

Con el árbol con commit y una evaluación nueva:

```bash
uv run alembic upgrade head                                   # migración 0010
uv run python -m src.pipelines.models.cli track               # historial en MLflow local
uv run python -m src.pipelines.models.cli register            # candidatos
uv run python -m src.pipelines.models.cli list
uv run python -m src.pipelines.models.cli promote --version ID --reason "motivo"
uv run python -m src.pipelines.models.cli rollback --reason "motivo"
uv run python -m src.pipelines.models.cli predict --fixture-id N   # usa el campeón
```

La evaluación final de 2024/25 tiene su comando. Sin opciones sólo ensaya y no lee la temporada; volver a abrirla exige autorización y queda registrada ([pasos](docs/operations/01-local-setup.md#evaluación-final-con-202425)). Se abrió una sola vez, el 2026-12-24: M1 Elo mejoró a la referencia y sigue como campeón ([reporte](reports/s06-final/report.md)).

```bash
uv run python -m src.pipelines.models.cli final               # ensayo
uv run python -m src.pipelines.models.cli final --open-season 2024 --reason "motivo"
```

La API sirve las predicciones de esa evaluación cuando se publican en la base (migración 0012). Sin `--write` sólo comprueba ([pasos](docs/operations/01-local-setup.md#publicar-predicciones)):

```bash
uv run python -m src.pipelines.models.cli publish           # ensayo
uv run python -m src.pipelines.models.cli publish --write
```

Para boosting, `track` y `register` necesitan `--out reports/generated/boosting` (`register`, además, `--artifacts artifacts/boosting`). `promote` exige `--against-rule` para un modelo que la regla no eligió. `predict --model mX [--out … --artifacts …]` sigue leyendo una carpeta de evaluación.

## Instalación inicial (una sola vez, Git Bash en Windows)

Requisitos: Git, uv, Python 3.12, Node 22 LTS >=22.22 o Node >=24, npm y Docker Desktop (Compose v2). Desde la raíz:

```bash
cp -n .env.example .env   # -n: no reemplaza un .env existente
# Cambiar POSTGRES_PASSWORD y DATABASE_URL de manera consistente antes de iniciar.
docker compose up -d postgres
uv sync --group dev --group analysis --group models --group ml
uv run alembic upgrade head
(cd apps/web && npm ci)
```

No hace falta una API key para ver la aplicación. Guía detallada: [Getting started Windows](docs/operations/01-local-setup.md).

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

No se incluyen agentes, LLM, RAG, Kubernetes, servicios cloud, cuotas de apuestas ni scraping. Los modelos y pantallas de negocio se construyen por sprint.

## Calidad

```bash
uv run ruff check .
uv run black --check .
uv run pytest
cd apps/web && npm run typecheck && npm run build && npm test && npm run test:e2e
```

Fuente de verdad: decisiones aprobadas en docs/adr, contrato y modelo de datos; los planes por sprint se versionan antes de ejecutar. [Índice de documentación](docs/README.md).
