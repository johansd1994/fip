from dataclasses import asdict
from uuid import UUID

from fastapi import APIRouter, Depends, Request

from football_api import schemas
from football_api.dependencies import (
    get_allowed_origins,
    get_job_queue,
    get_job_reader,
    get_jobs_enabled,
)
from football_api.errors import (
    COMMON_RESPONSES,
    JOB_RESPONSES,
    NOT_FOUND_RESPONSES,
    Refused,
)
from football_api.examples import JOB, JOB_ACCEPTED, example
from src.application.jobs import EnqueueJob, GetJob, JobQueue, JobReader

router = APIRouter(tags=["Trabajos"], responses=COMMON_RESPONSES)


def require_jobs_enabled(enabled: bool = Depends(get_jobs_enabled)) -> None:
    if not enabled:
        raise Refused("jobs_disabled")


def require_allowed_origin(
    request: Request, allowed: frozenset[str] = Depends(get_allowed_origins)
) -> None:
    """A browser always names the page that posts; anything unnamed is refused.

    CORS alone does not stop a plain cross-site POST from being sent. The API's own
    origin is allowed for /docs: Host has already passed the allow list.
    """
    origin = request.headers.get("origin")
    own = f"{request.url.scheme}://{request.headers.get('host', '')}"
    if origin is None or (origin not in allowed and origin != own):
        raise Refused("origin_not_allowed")


@router.post(
    "/jobs",
    operation_id="createJob",
    summary="Encolar un trabajo local",
    description="Sólo encola: lo ejecuta el worker "
    "(`python -m src.pipelines.jobs.cli work`). Ningún tipo consulta al proveedor. "
    "Exige `JOBS_ENABLED=true` y un `Origin` permitido: el del frontend o el de "
    "esta API.",
    status_code=202,
    response_model=schemas.JobAccepted,
    responses=JOB_RESPONSES | example(JOB_ACCEPTED, 202),
    dependencies=[Depends(require_jobs_enabled), Depends(require_allowed_origin)],
)
def create_job(body: schemas.JobRequest, queue: JobQueue = Depends(get_job_queue)):
    job = EnqueueJob(queue).execute(body.idempotency_key, body.type)
    return schemas.JobAccepted(job_id=job.id, state=job.state)


@router.get(
    "/jobs/{job_id}",
    operation_id="getJob",
    summary="Estado de un trabajo",
    description="Disponible aunque los trabajos estén desactivados.",
    response_model=schemas.JobStatus,
    responses=NOT_FOUND_RESPONSES | example(JOB),
)
def get_job(job_id: UUID, reader: JobReader = Depends(get_job_reader)):
    found = asdict(GetJob(reader).execute(str(job_id)))
    return schemas.JobStatus(job_id=found.pop("id"), **found)
