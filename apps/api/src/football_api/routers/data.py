from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi import Query as Params

from football_api import schemas
from football_api.dependencies import (
    get_clock,
    get_data_queries,
    get_league_queries,
    get_quota_policy,
)
from football_api.errors import COMMON_RESPONSES, CURSOR_RESPONSES
from football_api.examples import COVERAGE, QUOTA, RUNS, example
from src.application.queries.common import Clock
from src.application.queries.data import (
    DataQueries,
    GetQuota,
    ListRuns,
    RunFilters,
)
from src.application.queries.leagues import (
    CoverageFilters,
    LeagueQueries,
    ListCoverage,
)
from src.domain.quota import QuotaPolicy

router = APIRouter(tags=["Datos"], responses=COMMON_RESPONSES)


@router.get(
    "/data/runs",
    operation_id="listDataRuns",
    summary="Ingestas ejecutadas",
    description="De la más reciente a la más antigua: conteos y clase del fallo, "
    "sin contenido, parámetros ni mensajes.",
    response_model=schemas.RunCollection,
    responses=CURSOR_RESPONSES | example(RUNS),
)
def list_runs(
    query: Annotated[schemas.RunQuery, Params()],
    queries: DataQueries = Depends(get_data_queries),
    clock: Clock = Depends(get_clock),
):
    filters = RunFilters(query.provider, query.state)
    return ListRuns(queries, clock).execute(filters, query.cursor, query.limit)


@router.get(
    "/data/coverage",
    operation_id="listDataCoverage",
    summary="Cobertura por competición y temporada",
    description="Una fila por temporada. `null` significa que nunca se registró.",
    response_model=schemas.CoverageCollection,
    responses=CURSOR_RESPONSES | example(COVERAGE),
)
def list_coverage(
    query: Annotated[schemas.CoverageQuery, Params()],
    queries: LeagueQueries = Depends(get_league_queries),
    clock: Clock = Depends(get_clock),
):
    filters = CoverageFilters(query.league_id, query.season)
    return ListCoverage(queries, clock).execute(filters, query.cursor, query.limit)


@router.get(
    "/data/quota",
    operation_id="getDataQuota",
    summary="Cuota del proveedor",
    description="Sólo del registro local de solicitudes: no consulta al proveedor. "
    "El presupuesto se aplica sobre 24 horas móviles.",
    response_model=schemas.Quota,
    responses=example(QUOTA),
)
def get_quota(
    query: Annotated[schemas.QuotaQuery, Params()],
    queries: DataQueries = Depends(get_data_queries),
    policy: QuotaPolicy = Depends(get_quota_policy),
    clock: Clock = Depends(get_clock),
):
    return GetQuota(queries, policy, clock).execute(query.provider)
