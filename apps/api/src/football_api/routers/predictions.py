from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi import Query as Params

from football_api import schemas
from football_api.dependencies import get_clock, get_upcoming_queries
from football_api.errors import COMMON_RESPONSES, CURSOR_RESPONSES
from football_api.examples import CARD_PERFORMANCE, PERFORMANCE, UPCOMING, example
from src.application.queries.cards import GetCardPerformance
from src.application.queries.common import Clock
from src.application.queries.upcoming import (
    GetPerformance,
    ListUpcoming,
    UpcomingQueries,
)

router = APIRouter(tags=["Predicciones"], responses=COMMON_RESPONSES)


@router.get(
    "/predictions/upcoming",
    operation_id="listUpcomingPredictions",
    summary="Próximos partidos y sus predicciones",
    description="Partidos programados de los próximos 7 días, copas incluidas, con "
    "la predicción guardada antes del inicio. La API no calcula modelos: la guarda "
    "`models cli upcoming --write`. Un partido empezado deja la lista.",
    response_model=schemas.UpcomingCollection,
    responses=CURSOR_RESPONSES | example(UPCOMING),
)
def list_upcoming(
    query: Annotated[schemas.UpcomingQuery, Params()],
    queries: UpcomingQueries = Depends(get_upcoming_queries),
    clock: Clock = Depends(get_clock),
):
    return ListUpcoming(queries, clock).execute(query.league, query.cursor, query.limit)


@router.get(
    "/predictions/performance",
    operation_id="getPredictionPerformance",
    summary="Cómo van las predicciones guardadas",
    description="Sobre los partidos terminados, con la última predicción publicada "
    "antes de su inicio. Con menos de 100 partidos no permite concluir.",
    response_model=schemas.Performance,
    responses=example(PERFORMANCE),
)
def get_performance(
    query: Annotated[schemas.Query, Params()],
    queries: UpcomingQueries = Depends(get_upcoming_queries),
    clock: Clock = Depends(get_clock),
):
    return GetPerformance(queries, clock).execute()


@router.get(
    "/predictions/cards/performance",
    operation_id="getCardPerformance",
    summary="Cómo van los pronósticos de tarjetas guardados",
    description="Sobre los partidos terminados, con el último pronóstico publicado "
    "antes de su inicio: LogLoss de las amarillas de cada equipo y Brier de cada "
    "titular previsto que fue titular, contra la liga. Una tarjeta desconocida se "
    "excluye y se cuenta. Con menos de 100 partidos no permite concluir.",
    response_model=schemas.CardPerformance,
    responses=example(CARD_PERFORMANCE),
)
def get_card_performance(
    query: Annotated[schemas.Query, Params()],
    queries: UpcomingQueries = Depends(get_upcoming_queries),
    clock: Clock = Depends(get_clock),
):
    return GetCardPerformance(queries, clock).execute()
