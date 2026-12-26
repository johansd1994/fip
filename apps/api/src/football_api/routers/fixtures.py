from typing import Annotated

from fastapi import APIRouter, Depends, Path
from fastapi import Query as Params

from football_api import schemas
from football_api.dependencies import get_clock, get_fixture_queries
from football_api.errors import (
    COMMON_RESPONSES,
    CURSOR_RESPONSES,
    NOT_FOUND_RESPONSES,
)
from football_api.examples import FIXTURE, FIXTURES, example
from src.application.queries.common import MAX_ID, Clock
from src.application.queries.fixtures import (
    FixtureFilters,
    FixtureQueries,
    GetFixture,
    ListFixtures,
)

router = APIRouter(tags=["Partidos"], responses=COMMON_RESPONSES)


@router.get(
    "/fixtures",
    operation_id="listFixtures",
    summary="Calendario y marcadores",
    description="Partidos ordenados por fecha de inicio, con su revisión vigente.",
    response_model=schemas.FixtureCollection,
    responses=CURSOR_RESPONSES | example(FIXTURES),
)
def list_fixtures(
    query: Annotated[schemas.FixtureQuery, Params()],
    queries: FixtureQueries = Depends(get_fixture_queries),
    clock: Clock = Depends(get_clock),
):
    filters = FixtureFilters(
        query.start,
        query.end,
        query.league_id,
        query.season,
        query.team_id,
        query.status,
    )
    return ListFixtures(queries, clock).execute(filters, query.cursor, query.limit)


@router.get(
    "/fixtures/{fixture_id}",
    operation_id="getFixture",
    summary="Detalle de un partido",
    description="Con `as_of` devuelve la revisión guardada hasta ese instante; si "
    "no había ninguna, responde 200 con `revision` null y el motivo.",
    response_model=schemas.FixtureDetail,
    responses=NOT_FOUND_RESPONSES | example(FIXTURE),
)
def get_fixture(
    fixture_id: Annotated[int, Path(ge=1, le=MAX_ID)],
    query: Annotated[schemas.AsOfQuery, Params()],
    queries: FixtureQueries = Depends(get_fixture_queries),
    clock: Clock = Depends(get_clock),
):
    return GetFixture(queries, clock).execute(fixture_id, query.as_of)
