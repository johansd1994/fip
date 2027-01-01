"""Pydantic types of the HTTP boundary: query parameters and responses."""

from datetime import date as Day
from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    SerializerFunctionWrapHandler,
    StringConstraints,
    model_serializer,
    model_validator,
)
from pydantic_core import PydanticCustomError

from src.application.jobs import MAX_ATTEMPTS, JobState, JobType
from src.application.ports import RunState
from src.application.queries.common import MAX_CURSOR, MAX_ID, FreshnessStatus
from src.application.queries.match_detail import Availability
from src.application.queries.teams import Position


def _no_nul(value: str) -> str:
    # PostgreSQL text cannot hold it: without this it would surface as a 500.
    if "\x00" in value:
        raise PydanticCustomError("nul_character", "NUL is not allowed")
    return value


def _sensible_year(value: datetime) -> datetime:
    if not 1900 <= value.year <= 2200:
        raise PydanticCustomError("year_out_of_range", "Year out of range")
    return value


_NoNul = AfterValidator(_no_nul)
Id = Annotated[int, Field(ge=1, le=MAX_ID)]
Instant = Annotated[AwareDatetime, AfterValidator(_sensible_year)]
Season = Annotated[str, StringConstraints(max_length=20), _NoNul]
Provider = Annotated[str, StringConstraints(max_length=40), _NoNul]
Status = Annotated[str, StringConstraints(max_length=10), _NoNul]
Search = Annotated[str, StringConstraints(max_length=100), _NoNul]
VersionId = Annotated[str, StringConstraints(max_length=100), _NoNul]
Split = Annotated[str, StringConstraints(max_length=40), _NoNul]
Segment = Annotated[str, StringConstraints(max_length=40), _NoNul]
_INSTANT = "Instante ISO 8601 con zona horaria, por ejemplo 2023-08-01T00:00:00Z."
_SEASON = "Año inicial de la temporada, por ejemplo 2023."


class Query(BaseModel):
    """Only the declared parameters are accepted."""

    model_config = ConfigDict(extra="forbid")


class PageQuery(Query):
    cursor: str | None = Field(
        None,
        max_length=MAX_CURSOR,
        description="`next_cursor` de la página anterior, con los mismos filtros.",
    )
    limit: int = Field(50, ge=1, le=100, description="Elementos por página.")


class RangeQuery(Query):
    start: Instant | None = Field(
        None, alias="from", description=f"Inicio, incluido. {_INSTANT}"
    )
    end: Instant | None = Field(
        None, alias="to", description=f"Fin, incluido. {_INSTANT}"
    )

    @model_validator(mode="after")
    def _ordered(self):
        if self.start and self.end and self.start > self.end:
            raise PydanticCustomError("range_order", "from is after to")
        return self


class LeagueQuery(PageQuery):
    season: Season | None = Field(None, description=_SEASON)
    provider: Provider | None = Field(
        None, description="Proveedor, por ejemplo api_football."
    )


class FixtureQuery(PageQuery, RangeQuery):
    league_id: Id | None = None
    season: Season | None = Field(None, description=_SEASON)
    team_id: Id | None = Field(None, description="Local o visitante.")
    status: Status | None = Field(None, description="Código de estado, por ejemplo FT.")


class AsOfQuery(Query):
    as_of: Instant | None = Field(
        None,
        description=f"Sólo lo que el sistema ya había guardado entonces. {_INSTANT}",
    )


class TeamQuery(PageQuery):
    search: Search | None = Field(
        None, description="Parte del nombre, sin distinguir mayúsculas ni tildes."
    )
    league_id: Id | None = None
    season: Season | None = Field(None, description=_SEASON)


class PlayerQuery(PageQuery):
    search: Search | None = Field(
        None, description="Parte del nombre, sin distinguir mayúsculas ni tildes."
    )


class MetricQuery(RangeQuery):
    season: Season | None = Field(None, description=_SEASON)


class CalibrationQuery(Query):
    split: Literal["validation", "test"] = Field(
        description="validation (2023/24) o test (2024/25); nunca se mezclan."
    )


class PredictionQuery(Query):
    model_version: VersionId | None = Field(
        None, description="Versión registrada; por defecto, el campeón."
    )


class UpcomingQuery(PageQuery):
    league: Id | None = Field(None, description="Id de la competición.")


class ModelMetricsQuery(Query):
    split: Split | None = Field(None, description="validation o test.")
    segment: Segment | None = Field(
        None, description="all, new_teams o id de liga del proveedor."
    )


class EventQuery(AsOfQuery):
    cursor: str | None = Field(
        None,
        max_length=MAX_CURSOR,
        description="`next_cursor` de la página anterior, con los mismos filtros.",
    )
    limit: int = Field(50, ge=1, le=100, description="Elementos por página.")


class RunQuery(PageQuery):
    provider: Provider | None = None
    state: RunState | None = Field(None, description="Estado de la ingesta.")


class CoverageQuery(PageQuery):
    league_id: Id | None = None
    season: Season | None = Field(None, description=_SEASON)


class QuotaQuery(Query):
    provider: Literal["api_football"] = Field(
        "api_football", description="Único proveedor con cuota."
    )


class Response(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Freshness(Response):
    status: FreshnessStatus = Field(
        description="closed: historial cerrado; fresh: al día; stale: "
        "desactualizado; unknown: sin datos."
    )
    observed_at: datetime | None = Field(description="Última observación.")


class Meta(Response):
    as_of: datetime | None
    source: list[str]
    freshness: Freshness


class Ref(Response):
    id: int
    name: str


class Score(Response):
    home: int
    away: int


class Venue(Response):
    name: str
    city: str | None


class CoverageCount(Response):
    covered: int
    total: int
    observed_at: datetime
    provider: str


class SeasonCoverage(Response):
    season: str
    fixtures: int
    first_kickoff_at: datetime | None
    last_kickoff_at: datetime | None
    last_result_at: datetime | None = Field(
        description="Inicio del último partido terminado; null: ninguno."
    )
    coverage: dict[str, CoverageCount | None] = Field(
        description="Partidos con datos por capacidad; null: desconocido."
    )


class League(Response):
    id: int
    name: str
    country: str | None
    seasons: list[SeasonCoverage]


class LeagueCollection(Meta):
    items: list[League]
    next_cursor: str | None


class Fixture(Response):
    id: int
    kickoff_at: datetime
    status: str
    round: str
    stage: str
    league: Ref
    season: str
    home: Ref
    away: Ref
    score: Score | None = Field(description="Marcador a los 90 minutos.")
    observed_at: datetime = Field(description="Primera recepción de esta revisión.")


class FixtureCollection(Meta):
    items: list[Fixture]
    next_cursor: str | None


class Revision(Response):
    revision_no: int
    kickoff_at: datetime
    status: str
    round: str
    stage: str
    venue: Venue | None
    score: Score | None = Field(description="Marcador a los 90 minutos.")
    extra_time: Score | None = Field(description="Goles sólo de la prórroga.")
    penalties: Score | None
    observed_at: datetime
    available_at: datetime


class FixtureDetail(Meta):
    id: int
    league: Ref
    season: str
    home: Ref
    away: Ref
    revision: Revision | None
    unavailable_reason: str | None = Field(
        description="no_revision_as_of: nada guardado hasta ese instante."
    )


class Team(Response):
    id: int
    name: str


class TeamCollection(Meta):
    items: list[Team]
    next_cursor: str | None


class CurrentTeam(Response):
    id: int
    name: str
    last_sheet_at: datetime = Field(
        description="Inicio del partido de esa última planilla."
    )


class PreviousTeam(Response):
    id: int
    name: str
    seasons: list[str] = Field(description="Temporadas, la más reciente primero.")


_CURRENT_TEAM = (
    "Equipo de su planilla más reciente (titular o suplente) de la temporada en "
    "curso; null si no tiene ninguna. Un reporte de lesión no lo define."
)
_PREVIOUS_TEAMS = (
    "Otros equipos con los que figura en planillas, estadísticas o reportes de "
    "lesiones recopilados."
)


class Player(Response):
    id: int
    name: str
    current_team: CurrentTeam | None = Field(description=_CURRENT_TEAM)
    previous_teams: list[PreviousTeam] = Field(description=_PREVIOUS_TEAMS)
    statistics_matches: int = Field(
        description="Partidos con estadísticas suyas recopiladas."
    )


class PlayerCollection(Meta):
    items: list[Player]
    next_cursor: str | None


class Average(Response):
    value: float | None
    n: int = Field(description="Partidos con el dato.")


class Kpis(Response):
    matches: int
    wins: int | None
    draws: int | None
    losses: int | None
    points: int | None
    goals_for: int | None
    goals_against: int | None
    points_avg: Average
    goals_for_avg: Average
    goals_against_avg: Average
    shots_avg: Average
    xg_avg: Average


class MatchMetrics(Response):
    fixture_id: int
    kickoff_at: datetime
    league_id: int
    season: str
    opponent: Ref
    is_home: bool
    goals_for: int
    goals_against: int
    points: int
    shots: float | None
    xg: float | None
    xg_provider: str | None


class MetricCoverage(Response):
    fixtures: int = Field(description="Partidos con estos filtros.")
    with_metrics: int = Field(description="Terminados y con métricas calculadas.")
    with_shots: int
    with_xg: int


class TeamMetrics(Meta):
    team: Ref
    metric_version: str
    kpis: Kpis
    series: list[MatchMetrics]
    coverage: MetricCoverage


class LeagueKpis(Response):
    matches: int = Field(description="Partidos terminados con métricas.")
    home_wins: int | None
    draws: int | None
    away_wins: int | None
    goals: int | None
    goals_avg: Average
    home_goals_avg: Average
    away_goals_avg: Average
    shots_avg: Average = Field(description="Tiros de ambos equipos por partido.")
    xg_avg: Average = Field(description="xG de ambos equipos por partido.")


class LeagueMetrics(Meta):
    league: Ref
    metric_version: str
    kpis: LeagueKpis
    coverage: MetricCoverage


class Outcomes(Response):
    home: float
    draw: float
    away: float


class Goals(Response):
    home: float
    away: float


class JointDistribution(Response):
    model_version: str = Field(description="La distribución es de este modelo.")
    family: str
    rho: float
    matrix: list[list[float]] = Field(
        description="matrix[local][visitante]: probabilidad de ese marcador."
    )
    tail: float = Field(description="Masa que queda fuera de la matriz.")


class Provenance(Response):
    block: str = Field(description="Bloque mensual de la evaluación.")
    evaluation_sha256: str = Field(description="Hash de la evaluación final.")
    params_sha256: str = Field(description="Hash de los parámetros del bloque.")
    from_registered_artifact: bool = Field(
        description="false: los parámetros son un reajuste mensual de la evaluación "
        "y no están en el artefacto registrado de la versión."
    )


class Prediction(Response):
    model_version: str
    family: str
    is_champion: bool
    phase: str
    cutoff_at: datetime = Field(description="Instante de la información usada.")
    kickoff_at: datetime = Field(description="Inicio conocido al evaluar.")
    evaluation_split: str = Field(description="validation (2023/24) o test (2024/25).")
    probabilities: Outcomes = Field(description="A 90 minutos, sin calibrar.")
    expected_goals: Goals | None
    expected_goals_unavailable_reason: str | None = Field(
        description="model_does_not_estimate_goals."
    )
    joint_distribution: JointDistribution | None
    joint_distribution_unavailable_reason: str | None = Field(
        description="model_does_not_estimate_goals o model_without_score_matrix."
    )
    feature_version: str
    warnings: list[str] = Field(description="Avisos de la evaluación.")
    provenance: Provenance
    published_at: datetime


class ChampionNumbers(Response):
    model_version: str
    family: str
    probabilities: Outcomes = Field(description="A 90 minutos, sin calibrar.")


class Scoreline(Response):
    home: int
    away: int
    probability: float


class GoalsNumbers(Response):
    model_version: str
    family: str
    probabilities: Outcomes = Field(description="A 90 minutos, sin calibrar.")
    expected_goals: Goals | None
    likeliest_scores: list[Scoreline] | None = Field(
        description="Los tres más probables; null sin matriz de marcadores."
    )
    over_2_5: float | None = Field(description="Probabilidad de 3 goles o más.")


class UpcomingPrediction(Response):
    computed_at: datetime = Field(description="Instante del cálculo.")
    published_at: datetime = Field(description="Instante en que se guardó.")
    trained_through: datetime | None = Field(
        description="Inicio del último resultado de la liga usado en el ajuste."
    )
    warnings: list[str] = Field(
        description="stale_results, low_history, rho_clipped o fallback_m0."
    )
    champion: ChampionNumbers
    goals_model: GoalsNumbers | None
    clear_favourite: bool = Field(
        description="Las dos opciones más altas del campeón difieren 0,10 o más."
    )
    models_agree: bool | None = Field(
        description="false sólo si cada modelo da más opciones a un equipo distinto; "
        "el empate no cuenta. null sin modelo de goles."
    )


class CardRisk(Response):
    player: Ref
    probability: float = Field(description="De recibir amarilla, si es titular.")


class CardsTeam(Response):
    expected_yellows: float = Field(description="Jugadores amonestados esperados.")
    league_mean: float = Field(description="Promedio de la liga en esa localía.")
    sheet_date: datetime | None = Field(
        description="Inicio del partido de cuya planilla salen los titulares "
        "probables; null sin planilla."
    )
    players_at_risk: list[CardRisk] = Field(
        description="Los tres titulares probables con más riesgo."
    )


class Cards(Response):
    model_version: str
    computed_at: datetime = Field(description="Instante del cálculo.")
    published_at: datetime = Field(description="Instante en que se guardó.")
    home: CardsTeam
    away: CardsTeam
    expected_total: float
    five_or_more: float = Field(description="Probabilidad de 5 amarillas o más.")
    league_red_rate: float = Field(
        description="Equipos-partido de la liga con roja; no es un pronóstico."
    )
    warnings: list[str] = Field(
        description="stale_sheets, no_sheet, low_history o ligue1_inconclusive."
    )


class TeamYellowScores(Response):
    n: int = Field(description="Equipos-partido medidos.")
    excluded_unknown: int = Field(description="Sin tarjetas conocidas.")
    log_loss: float | None
    league_mean_log_loss: float | None


class CardStarterScores(Response):
    n: int = Field(description="Titulares previstos que fueron titulares.")
    excluded_unknown: int
    brier: float | None
    league_share_brier: float | None


class CardPerformance(Response):
    model_version: str
    matches: int = Field(description="Partidos terminados medidos.")
    enough_sample: bool = Field(description="false con menos de 100 partidos.")
    team_yellows: TeamYellowScores
    starters: CardStarterScores
    as_of: datetime | None
    source: list[str]
    freshness: Freshness


class UpcomingFixture(Response):
    id: int
    kickoff_at: datetime
    league: Ref
    season: str
    home: Ref
    away: Ref
    prediction: UpcomingPrediction | None
    unavailable_reason: str | None = Field(
        description="competition_not_modelled, not_computed o kickoff_changed."
    )
    cards: Cards | None = Field(
        description="Tarjetas guardadas antes del inicio; null sin cálculo."
    )


class UpcomingCollection(Meta):
    items: list[UpcomingFixture]
    next_cursor: str | None


class Scores(Response):
    hits: int | None = Field(description="Aciertos del resultado más probable.")
    log_loss: float | None
    brier: float | None


class ModelScores(Scores):
    model_version: str
    family: str


class Performance(Response):
    matches: int = Field(description="Partidos terminados con predicción previa.")
    enough_sample: bool = Field(description="false con menos de 100 partidos.")
    champion: ModelScores | None = Field(description="null sin campeón.")
    goals_model: ModelScores | None
    league_frequencies: Scores = Field(
        description="Frecuencias de la liga (M0) guardadas con cada predicción."
    )
    as_of: datetime | None
    source: list[str]
    freshness: Freshness


class FixturePredictions(Response):
    fixture_id: int
    prediction: Prediction | None
    unavailable_reason: str | None = Field(
        description="competition_not_modelled, no_champion, outside_published_period "
        "o not_published."
    )
    upcoming: UpcomingPrediction | None = Field(
        None,
        description="Guardada antes del inicio, para partidos sin evaluación; sólo "
        "sin model_version.",
    )

    cards: Cards | None = Field(
        None,
        description="Tarjetas guardadas antes del inicio; sólo sin model_version.",
    )

    # Without them the answer keeps its previous shape, key for key.
    @model_serializer(mode="wrap")
    def _omit_absent_upcoming(self, serialize: SerializerFunctionWrapHandler):
        found = serialize(self)
        for name in ("upcoming", "cards"):
            if getattr(self, name) is None:
                del found[name]
        return found


class Metric(Response):
    split: str
    segment: str
    metric: str
    value: float | None
    n: int = Field(description="Partidos medidos.")
    low: float | None
    high: float | None


class Model(Response):
    id: str
    family: str
    target: str
    phase: str
    state: str = Field(description="candidate, champion o retired.")
    chosen_by_rule: bool
    feature_version: str
    evaluation_sha256: str
    code_revision: str
    created_at: datetime
    log_loss: list[Metric]


class ModelCollection(Meta):
    items: list[Model]
    next_cursor: str | None


class ModelMetrics(Response):
    model: Model
    metrics: list[Metric]


class CalibrationBin(Response):
    lower: float = Field(description="Incluido.")
    upper: float = Field(description="Excluido, salvo en el último tramo.")
    n: int = Field(description="Partidos cuya probabilidad cae en el tramo.")
    mean_predicted: float | None = Field(description="null si n es 0.")
    observed_frequency: float | None = Field(
        description="Proporción en que ocurrió; null si n es 0."
    )


class OutcomeCalibration(Response):
    outcome: Literal["home", "draw", "away"]
    bins: list[CalibrationBin]


class CalibrationCounts(Response):
    published: int = Field(
        description="Predicciones publicadas del split; es la suma de las demás."
    )
    scored: int = Field(description="Entran en los tramos.")
    awarded: int = Field(description="AWD o WO: no se jugaron los 90 minutos.")
    not_finished: int = Field(description="Sin terminar o sin revisión guardada.")
    without_result: int = Field(description="Terminados sin marcador a 90 minutos.")
    superseded: int = Field(
        description="Cortes anteriores de un partido que tiene uno posterior."
    )


class ModelCalibration(Meta):
    model_version: str
    family: str
    split: Literal["validation", "test"]
    availability: Literal["available", "not_published", "no_results"] = Field(
        description="not_published: la versión no tiene predicciones en el split; "
        "no_results: ninguna tiene resultado a 90 minutos."
    )
    calibrated: bool = Field(
        description="false: las probabilidades publicadas están sin calibrar."
    )
    predictions: CalibrationCounts
    outcomes: list[OutcomeCalibration] | None = Field(
        description="Diez tramos iguales por resultado; null si no hay qué medir."
    )


_AVAILABILITY = (
    "not_collected: nunca recopilado (items null); empty: recopilado sin filas; "
    "available: con datos."
)


class FixtureRows(Meta):
    fixture_id: int
    availability: Availability = Field(description=_AVAILABILITY)


class Injury(Response):
    team: Ref
    player: Ref
    report_kind: str
    reason: str


class FixtureInjuries(FixtureRows):
    items: list[Injury] | None


class Event(Response):
    sequence: int = Field(description="Posición en la lista del proveedor.")
    team: Ref
    player: Ref | None
    related_player: Ref | None
    related_role: str | None = Field(description="assist o player_in.")
    type: str
    detail: str
    elapsed: int
    extra: int | None


class FixtureEvents(FixtureRows):
    items: list[Event] | None
    next_cursor: str | None


class Statistic(Response):
    team: Ref
    code: str
    value: float | None
    unit: str


class FixtureStatistics(FixtureRows):
    items: list[Statistic] | None


class Minutes(Response):
    total: float | None
    n: int


class Per90(Response):
    value: float | None
    n: int = Field(description="Partidos con el dato y minutos mayores que cero.")
    minutes: float | None


class StatSummary(Response):
    code: str
    unit: str
    total: float | None = Field(
        description="Suma de lo conocido, sólo en conteos e indicadores."
    )
    average: Average
    per90: Per90 | None = Field(description="Sólo para conteos.")


class SquadPlayer(Response):
    player: Ref
    position: Position | None = Field(
        description="De la última planilla que la indica; null si ninguna."
    )
    shirt_number: int | None
    last_sheet_at: datetime
    statistics_matches: int = Field(
        description="Partidos de la temporada con este equipo y estadísticas suyas."
    )
    minutes: float | None = Field(
        description="Suma de los minutos conocidos en esos partidos; null sin ninguno."
    )


class TeamSquad(Meta):
    team: Ref
    season: str = Field(description="Temporada en curso.")
    items: list[SquadPlayer]


class PlayerCoverage(Response):
    fixtures_collected: int = Field(
        description="Partidos de estos filtros con estadísticas de jugadores."
    )


class PlayerMetrics(Meta):
    player: Ref
    current_team: CurrentTeam | None = Field(
        description=f"{_CURRENT_TEAM} No depende de los filtros."
    )
    previous_teams: list[PreviousTeam] = Field(description=_PREVIOUS_TEAMS)
    availability: Availability = Field(
        description="not_collected: ningún partido del filtro tiene estadísticas de "
        "jugadores; empty: las hay y este jugador no figura; available: con datos."
    )
    matches: int = Field(description="Partidos con datos del jugador.")
    minutes: Minutes
    statistics: list[StatSummary]
    coverage: PlayerCoverage


class Run(Response):
    run_id: str
    provider: str
    command: str
    state: RunState
    started_at: datetime
    finished_at: datetime | None
    request_count: int
    stored_count: int
    error_code: str | None = Field(description="Clase del fallo, sin mensaje.")


class RunCollection(Meta):
    items: list[Run]
    next_cursor: str | None


class Coverage(Response):
    league: Ref
    season: str
    fixtures: int
    coverage: dict[str, CoverageCount | None] = Field(
        description="Partidos con datos por capacidad; null: desconocido."
    )


class CoverageCollection(Meta):
    items: list[Coverage]
    next_cursor: str | None


class ObservedQuota(Response):
    at: datetime
    daily_remaining: int | None
    minute_remaining: int | None


class Quota(Meta):
    provider: str
    utc_day: str = Field(description="Día UTC en curso.")
    attempted_utc_day: int = Field(description="Intentos en ese día UTC.")
    daily_limit: int = Field(description="Presupuesto local en 24 horas móviles.")
    per_minute_limit: int
    attempted_last_24h: int
    attempted_last_minute: int
    remaining_last_24h: int = Field(
        description="daily_limit menos attempted_last_24h; puede haber un bloqueo."
    )
    blocked_until: datetime | None
    observed: ObservedQuota | None = Field(
        description="Último saldo que informó el proveedor."
    )


class JobRequest(BaseModel):
    """A type from a fixed list and a key: there is nothing else to send."""

    model_config = ConfigDict(extra="forbid")

    type: JobType
    idempotency_key: str = Field(
        pattern=r"^[A-Za-z0-9._:-]{8,100}$",
        description="8 a 100 letras, números o `. _ : -`; por ejemplo un UUID. "
        "Repetirla devuelve el mismo trabajo.",
    )


class JobAccepted(BaseModel):
    job_id: str
    state: JobState


class JobStatus(BaseModel):
    job_id: str
    type: JobType
    state: JobState
    attempts: int
    max_attempts: int = MAX_ATTEMPTS
    created_at: datetime
    updated_at: datetime
    started_at: datetime | None = Field(description="Inicio del último intento.")
    finished_at: datetime | None
    error_code: str | None = Field(
        description="Clase del último fallo, sin mensaje ni detalle."
    )


class Pair(Response):
    home: int
    away: int


class InPlayPrediction(Response):
    model_version: str
    probabilities: Outcomes = Field(description="Resultado a 90 minutos.")
    computed_at: datetime = Field(description="Instante en que se guardó.")


_UNAVAILABLE = (
    "Por qué no hay predicción en vivo: not_observed, not_computed, cup_match, "
    "status_not_in_play, minute_regressed, no_pre_match_forecast, unknown_minute, "
    "minute_90_or_later, unknown_score o unknown_cards."
)


class LiveSeen(Response):
    status: str = Field(description="Código del proveedor; nombra el periodo.")
    minute: int | None = Field(description="Al momento de la observación.")
    added_time: int | None
    score: Pair | None
    red_cards: Pair | None = Field(description="null: desconocidas, no cero.")
    observed_at: datetime = Field(description="Última observación del partido.")
    changed_at: datetime = Field(description="Primera vez que se vio este estado.")
    corrected: bool = Field(description="Algún gol del partido fue anulado.")
    minute_regressed: bool


class LiveMatch(Response):
    id: int
    kickoff_at: datetime
    league: Ref
    season: str
    home: Ref
    away: Ref
    status: str = Field(description="El más reciente, del calendario o en vivo.")
    phase: Literal[
        "scheduled",
        "in_play",
        "interrupted",
        "unconfirmed",
        "finished",
        "not_played",
    ] = Field(
        description="unconfirmed: dejó de aparecer en vivo (o nunca se vio) y falta "
        "el cierre del día."
    )
    stale: bool = Field(
        description="Sin observación por más del doble del intervalo vigente, o el "
        "worker detenido."
    )
    result: Pair | None = Field(description="Confirmado, a los 90 minutos.")
    live: LiveSeen | None
    prediction: InPlayPrediction | None
    unavailable_reason: str | None = Field(description=_UNAVAILABLE)
    pre_match: UpcomingPrediction | None = Field(
        description="Predicción previa al partido, para comparar."
    )


class LiveWorker(Response):
    state: Literal["active", "paused", "no_quota", "stopped"]
    alive: bool = Field(description="Sin detener y con latido en los últimos 2 min.")
    heartbeat_at: datetime
    interval_seconds: int | None = Field(description="Entre consultas en vivo.")
    next_poll_at: datetime | None
    error_code: str | None


class LiveQuota(Response):
    used: int = Field(description="Solicitudes en vivo de las últimas 24 horas.")
    limit: int = Field(description="Cupo en vivo de 24 horas.")
    remaining: int = Field(description="Tampoco supera el saldo global.")
    blocked_until: datetime | None


class LiveBoard(Response):
    date: Day = Field(description="Día mostrado, en America/Bogota.")
    generated_at: datetime
    synthetic: bool = Field(
        description="Datos de la repetición sintética; los instantes son simulados."
    )
    stale: bool = Field(description="Worker detenido o algún partido atrasado.")
    last_sequence: int = Field(description="Para `WS /api/v1/ws/live`.")
    worker: LiveWorker | None = Field(description="null: nunca se ejecutó.")
    quota: LiveQuota
    items: list[LiveMatch]
    as_of: datetime | None
    source: list[str]


class LiveStateItem(Response):
    revision_no: int
    status: str
    minute: int | None
    added_time: int | None
    score: Pair | None
    red_cards: Pair | None
    observed_at: datetime = Field(description="Primera vez que se vio este estado.")
    corrected: bool = Field(description="Este estado quitó un gol.")
    minute_regressed: bool
    prediction: InPlayPrediction | None
    unavailable_reason: str | None = Field(description=_UNAVAILABLE)


class LiveHistory(Meta):
    fixture_id: int
    synthetic: bool
    items: list[LiveStateItem]
    next_cursor: str | None
