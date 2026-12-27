from typing import Annotated

from fastapi import APIRouter, Depends, Path
from fastapi import Query as Params

from football_api import schemas
from football_api.dependencies import get_clock, get_league_queries
from football_api.errors import (
    COMMON_RESPONSES,
    CURSOR_RESPONSES,
    NOT_FOUND_RESPONSES,
)
from football_api.examples import LEAGUE_METRICS, LEAGUES, example
from src.application.queries.common import MAX_ID, Clock
from src.application.queries.leagues import (
    GetLeagueMetrics,
    LeagueFilters,
    LeagueQueries,
    ListLeagues,
)
from src.application.queries.teams import MetricFilters

router = APIRouter(tags=["Competiciones"], responses=COMMON_RESPONSES)


@router.get(
    "/leagues",
    operation_id="listLeagues",
    summary="Competiciones y cobertura por temporada",
    description="Ordenadas por nombre. La cobertura desconocida es null, nunca cero.",
    response_model=schemas.LeagueCollection,
    responses=CURSOR_RESPONSES | example(LEAGUES),
)
def list_leagues(
    query: Annotated[schemas.LeagueQuery, Params()],
    queries: LeagueQueries = Depends(get_league_queries),
    clock: Clock = Depends(get_clock),
):
    filters = LeagueFilters(query.season, query.provider)
    return ListLeagues(queries, clock).execute(filters, query.cursor, query.limit)


@router.get(
    "/leagues/{league_id}/metrics",
    operation_id="getLeagueMetrics",
    summary="Indicadores de una competición",
    description="Partidos terminados, a 90 minutos, cada uno contado una vez. Tiros "
    "y xG suman ambos equipos y sólo cuentan si los dos tienen el dato.",
    response_model=schemas.LeagueMetrics,
    responses=NOT_FOUND_RESPONSES | example(LEAGUE_METRICS),
)
def get_league_metrics(
    league_id: Annotated[int, Path(ge=1, le=MAX_ID)],
    query: Annotated[schemas.MetricQuery, Params()],
    queries: LeagueQueries = Depends(get_league_queries),
    clock: Clock = Depends(get_clock),
):
    filters = MetricFilters(query.season, query.start, query.end)
    return GetLeagueMetrics(queries, clock).execute(league_id, filters)
