from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from football_api import dependencies
from football_api.errors import register_error_handlers
from football_api.examples import restore_nulls
from football_api.middleware import (
    BodyLimit,
    CatchAll,
    HostGuard,
    RequestContext,
    configure_logging,
)
from football_api.routers import (
    data,
    fixtures,
    jobs,
    leagues,
    live,
    models,
    players,
    predictions,
    teams,
)
from src.application.ports import ReadinessPort
from src.config.settings import get_settings

# The only body is a job request: a type and a key.
MAX_BODY_BYTES = 1024

settings = get_settings()
configure_logging()


def get_readiness() -> ReadinessPort:
    from src.adapters.db.readiness import PostgresReadiness

    return PostgresReadiness(settings.database_url)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield
    await dependencies.close_live_hub()
    dependencies.close_engine()


app = FastAPI(
    title="Football Intelligence Platform",
    version="0.1.0",
    description="API local: sirve lo guardado; `POST /jobs` sólo encola trabajos "
    "locales y está apagado por defecto. Los ejemplos son sintéticos. Los errores "
    "usan `{error: {code, message, request_id, details}}`.",
    lifespan=lifespan,
)
register_error_handlers(app)
# The last one added runs first: id and log, host, CORS, body limit, then the
# catch-all, so that a 413 or a 500 still carries the CORS headers.
app.add_middleware(CatchAll)
app.add_middleware(BodyLimit, limit=MAX_BODY_BYTES)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID"],
)
app.add_middleware(HostGuard, allowed=settings.allowed_hosts)
app.add_middleware(RequestContext)
for area in (leagues, fixtures, teams, players, models, predictions, data, jobs, live):
    app.include_router(area.router, prefix="/api/v1")


def _openapi() -> dict:
    return restore_nulls(FastAPI.openapi(app))


app.openapi = _openapi  # type: ignore[method-assign]


@app.get(
    "/api/v1/health",
    operation_id="getHealth",
    summary="El proceso responde",
    tags=["Sistema"],
)
def health() -> dict[str, str]:
    return {"status": "ok", "version": app.version}


@app.get(
    "/api/v1/ready",
    operation_id="getReadiness",
    summary="La base de datos responde",
    tags=["Sistema"],
    responses={503: {"description": "Base de datos no disponible."}},
)
def ready(port: ReadinessPort = Depends(get_readiness)) -> JSONResponse:
    ok = port.is_ready()
    return JSONResponse(
        status_code=200 if ok else 503,
        content={"status": "ready" if ok else "unavailable", "database": ok},
    )
