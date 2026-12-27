from typing import Annotated

from fastapi import APIRouter, Depends, Path
from fastapi import Query as Params

from football_api import schemas
from football_api.dependencies import (
    get_clock,
    get_model_queries,
    get_prediction_queries,
)
from football_api.errors import (
    COMMON_RESPONSES,
    CURSOR_RESPONSES,
    NOT_FOUND_RESPONSES,
)
from football_api.examples import (
    CALIBRATION,
    MODEL_METRICS,
    MODELS,
    PREDICTION,
    example,
)
from src.application.queries.calibration import CalibrationQueries, GetCalibration
from src.application.queries.common import MAX_ID, Clock
from src.application.queries.models import GetModelMetrics, ListModels, ModelQueries
from src.application.queries.predictions import GetPrediction, PredictionQueries

router = APIRouter(tags=["Modelos"], responses=COMMON_RESPONSES)


@router.get(
    "/fixtures/{fixture_id}/predictions",
    operation_id="getFixturePredictions",
    summary="Predicción publicada de un partido",
    description="Evaluación retrospectiva, no un pronóstico en vivo: son las "
    "probabilidades que la evaluación final calculó con lo disponible en `cutoff_at`, "
    "publicadas después. Sin `model_version` responde la del campeón. Sin predicción "
    "responde 200 con `prediction` null y `unavailable_reason`.",
    response_model=schemas.FixturePredictions,
    responses=NOT_FOUND_RESPONSES | example(PREDICTION),
)
def get_predictions(
    fixture_id: Annotated[int, Path(ge=1, le=MAX_ID)],
    query: Annotated[schemas.PredictionQuery, Params()],
    queries: PredictionQueries = Depends(get_prediction_queries),
):
    return GetPrediction(queries).execute(fixture_id, query.model_version)


@router.get(
    "/models",
    operation_id="listModels",
    summary="Versiones de modelo registradas",
    description="Ordenadas por id, con su estado y el LogLoss sobre todas las ligas.",
    response_model=schemas.ModelCollection,
    responses=CURSOR_RESPONSES | example(MODELS),
)
def list_models(
    query: Annotated[schemas.PageQuery, Params()],
    queries: ModelQueries = Depends(get_model_queries),
    clock: Clock = Depends(get_clock),
):
    return ListModels(queries, clock).execute(query.cursor, query.limit)


@router.get(
    "/models/{model_version}/metrics",
    operation_id="getModelMetrics",
    summary="Métricas guardadas de una versión",
    description="Con intervalos y número de partidos `n`; `value` null si `n` es 0.",
    response_model=schemas.ModelMetrics,
    responses=NOT_FOUND_RESPONSES | example(MODEL_METRICS),
)
def get_model_metrics(
    model_version: Annotated[schemas.VersionId, Path()],
    query: Annotated[schemas.ModelMetricsQuery, Params()],
    queries: ModelQueries = Depends(get_model_queries),
):
    return GetModelMetrics(queries).execute(model_version, query.split, query.segment)


@router.get(
    "/models/{model_version}/calibration",
    operation_id="getModelCalibration",
    summary="Calibración de las predicciones publicadas",
    description="Probabilidad publicada, sin calibrar, frente a la frecuencia real "
    "a 90 minutos según la revisión vigente, en diez tramos iguales, como en "
    "el reporte de la evaluación. Sólo resume lo publicado: no calcula modelos.",
    response_model=schemas.ModelCalibration,
    responses=NOT_FOUND_RESPONSES | example(CALIBRATION),
)
def get_model_calibration(
    model_version: Annotated[schemas.VersionId, Path()],
    query: Annotated[schemas.CalibrationQuery, Params()],
    queries: CalibrationQueries = Depends(get_model_queries),
    clock: Clock = Depends(get_clock),
):
    return GetCalibration(queries, clock).execute(model_version, query.split)
