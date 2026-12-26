from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi import Query as Params

from football_api import schemas
from football_api.dependencies import get_clock, get_league_queries
from football_api.errors import COMMON_RESPONSES, CURSOR_RESPONSES
from football_api.examples import LEAGUES, example
from src.application.queries.common import Clock
from src.application.queries.leagues import LeagueFilters, LeagueQueries, ListLeagues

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
