from typing import Annotated

from fastapi import APIRouter, Depends, Path
from fastapi import Query as Params

from football_api import schemas
from football_api.dependencies import get_clock, get_match_queries
from football_api.errors import COMMON_RESPONSES, NOT_FOUND_RESPONSES
from football_api.examples import PLAYER_METRICS, example
from src.application.queries.common import MAX_ID, Clock
from src.application.queries.players import GetPlayerMetrics, PlayerQueries
from src.application.queries.teams import MetricFilters

router = APIRouter(tags=["Jugadores"], responses=COMMON_RESPONSES)


@router.get(
    "/players/{player_id}/metrics",
    operation_id="getPlayerMetrics",
    summary="Indicadores de un jugador",
    description="Sólo de los partidos con estadísticas de jugadores, que hoy son "
    "muy pocos. El proveedor omite muchos valores: cada cifra usa sólo los "
    "conocidos (`n`) y un valor ausente nunca cuenta como cero.",
    response_model=schemas.PlayerMetrics,
    responses=NOT_FOUND_RESPONSES | example(PLAYER_METRICS),
)
def get_player_metrics(
    player_id: Annotated[int, Path(ge=1, le=MAX_ID)],
    query: Annotated[schemas.MetricQuery, Params()],
    queries: PlayerQueries = Depends(get_match_queries),
    clock: Clock = Depends(get_clock),
):
    filters = MetricFilters(query.season, query.start, query.end)
    return GetPlayerMetrics(queries, clock).execute(player_id, filters)
