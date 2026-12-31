"""Reads of ml.upcoming_predictions for the API."""

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import Connection, Engine, RowMapping, text

from src.adapters.db.card_api_queries import counting_cards, measured_cards
from src.adapters.db.query_scope import read_scope
from src.adapters.db.read_engine import snapshot
from src.analytics.cohort import COHORT
from src.application.ports import PHASE, TARGET
from src.application.queries.cards import CardPerformanceSource, StoredCards
from src.application.queries.common import Key, Scope
from src.application.queries.fixtures import Ref
from src.application.queries.upcoming import (
    CountingRows,
    Measured,
    ModelRef,
    PerformanceSource,
    StoredUpcoming,
    UpcomingRow,
)
from src.domain.fixtures import FINISHED_STATUSES
from src.domain.upcoming import SCHEDULED

# The champion and the M3 of its evaluation: the numbers served.
_VERSIONS = """
SELECT c.version_id AS champion, c.family AS champion_family,
    m.version_id AS goals, m.family AS goals_family
FROM ml.model_versions c
LEFT JOIN ml.model_versions m
    ON m.evaluation_sha256 = c.evaluation_sha256 AND m.family = 'm3'
    AND m.target = c.target AND m.phase = c.phase
WHERE c.state = 'champion' AND c.target = :target AND c.phase = :phase
"""
# Per version, a row for the current kickoff comes before any other. The table
# only holds rows published before their own kickoff.
_COUNTING = """
SELECT DISTINCT ON (p.fixture_id, p.version_id)
    p.*, v.family, p.kickoff_at = r.kickoff_at AS current
FROM ml.upcoming_predictions p
JOIN silver.current_fixture_revisions r ON r.fixture_id = p.fixture_id
JOIN ml.model_versions v ON v.version_id = p.version_id
WHERE p.fixture_id = ANY(:fixtures) AND p.version_id = ANY(:versions)
ORDER BY p.fixture_id, p.version_id, (p.kickoff_at = r.kickoff_at) DESC,
    p.published_at DESC, p.prediction_id DESC
"""
_MATCHES = """
FROM silver.fixtures f
JOIN silver.seasons s ON s.season_id = f.season_id
JOIN silver.leagues l ON l.league_id = s.league_id
JOIN silver.league_external_ids e
    ON e.league_id = s.league_id AND e.provider = :provider
JOIN silver.current_fixture_revisions r ON r.fixture_id = f.fixture_id
JOIN silver.teams h ON h.team_id = f.home_team_id
JOIN silver.teams a ON a.team_id = f.away_team_id
"""
_UPCOMING = """
SELECT f.fixture_id, r.kickoff_at, e.external_id, l.league_id, l.name AS league,
    s.label, h.team_id AS home_id, h.name AS home,
    a.team_id AS away_id, a.name AS away
"""
_WINDOW = (
    "e.external_id = ANY(:competitions) AND r.status = :scheduled "
    "AND r.kickoff_at > :after AND r.kickoff_at <= :until"
)
_SCOPE = """f.fixture_id IN (
    SELECT f.fixture_id {matches} WHERE {where})"""
_MEASURED = """
SELECT DISTINCT ON (p.fixture_id, p.version_id)
    p.fixture_id, p.version_id, p.p_home, p.p_draw, p.p_away,
    p.base_home, p.base_draw, p.base_away, r.ft_home, r.ft_away
FROM ml.upcoming_predictions p
JOIN silver.current_fixture_revisions r
    ON r.fixture_id = p.fixture_id AND r.kickoff_at = p.kickoff_at
WHERE p.version_id = ANY(:versions) AND r.status = ANY(:finished)
    AND r.ft_home IS NOT NULL
ORDER BY p.fixture_id, p.version_id, p.published_at DESC, p.prediction_id DESC
"""


def _versions(connection: Connection) -> tuple[ModelRef | None, ModelRef | None]:
    params = {"target": TARGET, "phase": PHASE}
    found = connection.execute(text(_VERSIONS), params).mappings().first()
    if found is None:
        return None, None
    champion = ModelRef(found["champion"], found["champion_family"])
    goals = None
    if found["goals"]:
        goals = ModelRef(found["goals"], found["goals_family"])
    return champion, goals


def _stored(row: RowMapping) -> StoredUpcoming:
    home, away = row["expected_home"], row["expected_away"]
    return StoredUpcoming(
        version_id=row["version_id"],
        family=row["family"],
        computed_at=row["computed_at"],
        published_at=row["published_at"],
        probabilities=(row["p_home"], row["p_draw"], row["p_away"]),
        expected_goals=None if home is None else (home, away),
        matrix=row["score_matrix"],
        trained_through=row["trained_through"],
        warnings=tuple(row["warnings"]),
    )


def counting_rows(
    connection: Connection, fixtures: Sequence[int]
) -> dict[int, CountingRows]:
    """Only the fixtures with at least one stored row of the served versions."""
    champion, goals = _versions(connection)
    if champion is None:
        return {}
    wanted = [ref.model_version for ref in (champion, goals) if ref]
    params = {"fixtures": list(fixtures), "versions": wanted}
    rows: dict[int, dict[str, RowMapping]] = {}
    for row in connection.execute(text(_COUNTING), params).mappings():
        rows.setdefault(row["fixture_id"], {})[row["version_id"]] = row
    found = {}
    for fixture_id, by_version in rows.items():
        first = by_version.get(champion.model_version)
        second = by_version.get(goals.model_version) if goals else None
        found[fixture_id] = CountingRows(
            _stored(first) if first and first["current"] else None,
            _stored(second) if second and second["current"] else None,
            rescheduled=first is not None and not first["current"],
        )
    return found


def _upcoming_row(
    row: RowMapping, stored: CountingRows | None, cards: StoredCards | None
) -> UpcomingRow:
    return UpcomingRow(
        row["fixture_id"],
        row["kickoff_at"],
        row["external_id"],
        Ref(row["league_id"], row["league"]),
        row["label"],
        Ref(row["home_id"], row["home"]),
        Ref(row["away_id"], row["away"]),
        stored,
        cards,
    )


class PostgresUpcomingQueries:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def upcoming_fixtures(
        self,
        after: datetime,
        until: datetime,
        league_id: int | None,
        key: Key | None,
        limit: int,
    ) -> tuple[list[UpcomingRow], Scope]:
        where = _WINDOW
        params: dict = {
            "provider": COHORT.provider,
            "competitions": [c.external_id for c in COHORT.competitions],
            "scheduled": SCHEDULED,
            "after": after,
            "until": until,
        }
        if league_id is not None:
            where += " AND l.league_id = :league"
            params["league"] = league_id
        paged = where
        if key is not None:
            paged += (
                " AND (r.kickoff_at, f.fixture_id) > "
                "(CAST(:kickoff AS timestamptz), :id)"
            )
        query = (
            f"{_UPCOMING} {_MATCHES} WHERE {paged} "
            "ORDER BY r.kickoff_at, f.fixture_id LIMIT :limit"
        )
        kickoff, row_id = key or (None, None)
        with snapshot(self._engine) as connection:
            found = (
                connection.execute(
                    text(query),
                    params | {"kickoff": kickoff, "id": row_id, "limit": limit},
                )
                .mappings()
                .all()
            )
            ids = [r["fixture_id"] for r in found]
            stored, cards = counting_rows(connection, ids), counting_cards(
                connection, ids
            )
            scope = read_scope(
                connection, _SCOPE.format(matches=_MATCHES, where=where), params
            )
        rows = [
            _upcoming_row(r, stored.get(r["fixture_id"]), cards.get(r["fixture_id"]))
            for r in found
        ]
        return rows, scope

    def card_performance(self) -> CardPerformanceSource:
        with snapshot(self._engine) as connection:
            return measured_cards(connection)

    def performance(self) -> PerformanceSource:
        with snapshot(self._engine) as connection:
            champion, goals = _versions(connection)
            refs = [ref.model_version for ref in (champion, goals) if ref]
            params = {"versions": refs, "finished": sorted(FINISHED_STATUSES)}
            rows: dict[int, dict[str, RowMapping]] = {}
            for row in connection.execute(text(_MEASURED), params).mappings():
                rows.setdefault(row["fixture_id"], {})[row["version_id"]] = row
            # Every model is scored on the same matches.
            complete = {k: v for k, v in rows.items() if len(v) == len(set(refs))}
            scope = read_scope(
                connection, "f.fixture_id = ANY(:ids)", {"ids": list(complete)}
            )
        matches = [
            _measured(by_version, champion, goals)
            for _, by_version in sorted(complete.items())
            if champion
        ]
        return PerformanceSource(champion, goals, matches, scope)


def _measured(
    by_version: dict[str, RowMapping], champion: ModelRef, goals: ModelRef | None
) -> Measured:
    first = by_version[champion.model_version]
    margin = first["ft_home"] - first["ft_away"]
    second = by_version[goals.model_version] if goals else None
    return Measured(
        champion=(first["p_home"], first["p_draw"], first["p_away"]),
        baseline=(first["base_home"], first["base_draw"], first["base_away"]),
        goals=(
            None
            if second is None
            else (second["p_home"], second["p_draw"], second["p_away"])
        ),
        outcome=0 if margin > 0 else 1 if margin == 0 else 2,
    )
