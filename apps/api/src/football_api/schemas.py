"""Pydantic types of the HTTP boundary: query parameters and responses."""

from datetime import datetime
from typing import Annotated

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)
from pydantic_core import PydanticCustomError

from src.application.queries.common import MAX_CURSOR, MAX_ID, FreshnessStatus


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


class MetricQuery(RangeQuery):
    season: Season | None = Field(None, description=_SEASON)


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
    fixtures: int = Field(description="Partidos del equipo con estos filtros.")
    with_metrics: int = Field(description="Terminados y con métricas calculadas.")
    with_shots: int
    with_xg: int


class TeamMetrics(Meta):
    team: Ref
    metric_version: str
    kpis: Kpis
    series: list[MatchMetrics]
    coverage: MetricCoverage
