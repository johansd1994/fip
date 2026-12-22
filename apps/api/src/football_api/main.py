from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from src.application.ports import ReadinessPort
from src.config.settings import get_settings

settings = get_settings()


def get_readiness() -> ReadinessPort:
    from src.adapters.db.readiness import PostgresReadiness

    return PostgresReadiness(settings.database_url)


app = FastAPI(title="Football Intelligence Platform", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["GET"],
    allow_headers=["*"],
)


@app.get("/api/v1/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": app.version}


@app.get("/api/v1/ready")
def ready(port: ReadinessPort = Depends(get_readiness)) -> JSONResponse:
    ok = port.is_ready()
    return JSONResponse(
        status_code=200 if ok else 503,
        content={"status": "ready" if ok else "unavailable", "database": ok},
    )
