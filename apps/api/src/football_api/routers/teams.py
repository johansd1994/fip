from typing import Annotated

from fastapi import APIRouter, Depends, Path
from fastapi import Query as Params

from football_api import schemas
from football_api.dependencies import get_clock, get_team_queries
from football_api.errors import (
    COMMON_RESPONSES,
    CURSOR_RESPONSES,
    NOT_FOUND_RESPONSES,
)
from football_api.examples import (
    TEAM_METRICS,
    TEAM_SQUAD,
    TEAMS,
    example,
)
from src.application.queries.common import MAX_ID, Clock
from src.application.queries.teams import (
    GetTeamMetrics,
    GetTeamSquad,
    ListTeams,
    MetricFilters,
    TeamFilters,
    TeamQueries,
)

router = APIRouter(tags=["Equipos"], responses=COMMON_RESPONSES)


@router.get(
    "/teams",
    operation_id="listTeams",
    summary="Buscar equipos",
    description="Ordenados por nombre. La búsqueda incluye nombres anteriores.",
    response_model=schemas.TeamCollection,
    responses=CURSOR_RESPONSES | example(TEAMS),
)
def list_teams(
    query: Annotated[schemas.TeamQuery, Params()],
    queries: TeamQueries = Depends(get_team_queries),
    clock: Clock = Depends(get_clock),
):
    filters = TeamFilters(query.search, query.league_id, query.season)
    return ListTeams(queries, clock).execute(filters, query.cursor, query.limit)


@router.get(
    "/teams/{team_id}/metrics",
    operation_id="getTeamMetrics",
    summary="Indicadores y serie de un equipo",
    description="Calculados sobre partidos terminados, a 90 minutos. Tiros y xG "
    "faltan en casi todos: cada promedio indica sobre cuántos partidos (`n`).",
    response_model=schemas.TeamMetrics,
    responses=NOT_FOUND_RESPONSES | example(TEAM_METRICS),
)
def get_team_metrics(
    team_id: Annotated[int, Path(ge=1, le=MAX_ID)],
    query: Annotated[schemas.MetricQuery, Params()],
    queries: TeamQueries = Depends(get_team_queries),
    clock: Clock = Depends(get_clock),
):
    filters = MetricFilters(query.season, query.start, query.end)
    return GetTeamMetrics(queries, clock).execute(team_id, filters)


@router.get(
    "/teams/{team_id}/squad",
    operation_id="getTeamSquad",
    summary="Plantilla actual de un equipo",
    description="Jugadores cuya planilla más reciente de la temporada en curso es "
    "de este equipo, sin paginar: por posición y nombre. Un fichaje aparece con su "
    "primera planilla y quien no ha sido convocado no aparece.",
    response_model=schemas.TeamSquad,
    responses=NOT_FOUND_RESPONSES | example(TEAM_SQUAD),
)
def get_team_squad(
    team_id: Annotated[int, Path(ge=1, le=MAX_ID)],
    queries: TeamQueries = Depends(get_team_queries),
    clock: Clock = Depends(get_clock),
):
    return GetTeamSquad(queries, clock).execute(team_id)
