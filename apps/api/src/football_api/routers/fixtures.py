from typing import Annotated

from fastapi import APIRouter, Depends, Path
from fastapi import Query as Params

from football_api import schemas
from football_api.dependencies import (
    get_clock,
    get_fixture_queries,
    get_match_queries,
)
from football_api.errors import (
    COMMON_RESPONSES,
    CURSOR_RESPONSES,
    NOT_FOUND_RESPONSES,
)
from football_api.examples import (
    EVENTS,
    FIXTURE,
    FIXTURES,
    INJURIES,
    STATISTICS,
    example,
)
from src.application.queries.common import MAX_ID, Clock
from src.application.queries.fixtures import (
    FixtureFilters,
    FixtureQueries,
    GetFixture,
    ListFixtures,
)
from src.application.queries.match_detail import GetFixtureRows, MatchDetailQueries
from src.domain.match_detail import SnapshotKind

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


_STORED = (
    " `availability` distingue nunca recopilado (`items` null), recopilado sin "
    "filas y con datos. Con `as_of` sólo cuenta lo guardado hasta ese instante."
)


@router.get(
    "/fixtures/{fixture_id}/injuries",
    operation_id="getFixtureInjuries",
    summary="Lesiones y dudas reportadas",
    description="Del último reporte de la temporada; la fecha es la de descarga, no "
    "la del anuncio." + _STORED,
    response_model=schemas.FixtureInjuries,
    responses=NOT_FOUND_RESPONSES | example(INJURIES),
)
def get_injuries(
    fixture_id: Annotated[int, Path(ge=1, le=MAX_ID)],
    query: Annotated[schemas.AsOfQuery, Params()],
    queries: MatchDetailQueries = Depends(get_match_queries),
    clock: Clock = Depends(get_clock),
):
    return GetFixtureRows(queries, clock).execute(
        fixture_id, SnapshotKind.INJURIES, query.as_of
    )


@router.get(
    "/fixtures/{fixture_id}/events",
    operation_id="getFixtureEvents",
    summary="Eventos de un partido",
    description="En el orden del proveedor. Un evento retirado desaparece de la "
    "lista siguiente; el cursor de la anterior deja de valer." + _STORED,
    response_model=schemas.FixtureEvents,
    responses=NOT_FOUND_RESPONSES | CURSOR_RESPONSES | example(EVENTS),
)
def get_events(
    fixture_id: Annotated[int, Path(ge=1, le=MAX_ID)],
    query: Annotated[schemas.EventQuery, Params()],
    queries: MatchDetailQueries = Depends(get_match_queries),
    clock: Clock = Depends(get_clock),
):
    return GetFixtureRows(queries, clock).execute(
        fixture_id, SnapshotKind.EVENTS, query.as_of, query.cursor, query.limit
    )


@router.get(
    "/fixtures/{fixture_id}/statistics",
    operation_id="getFixtureStatistics",
    summary="Estadísticas por equipo",
    description="Con su unidad; `value` null si el proveedor no lo informó." + _STORED,
    response_model=schemas.FixtureStatistics,
    responses=NOT_FOUND_RESPONSES | example(STATISTICS),
)
def get_statistics(
    fixture_id: Annotated[int, Path(ge=1, le=MAX_ID)],
    query: Annotated[schemas.AsOfQuery, Params()],
    queries: MatchDetailQueries = Depends(get_match_queries),
    clock: Clock = Depends(get_clock),
):
    return GetFixtureRows(queries, clock).execute(
        fixture_id, SnapshotKind.STATISTICS, query.as_of
    )
