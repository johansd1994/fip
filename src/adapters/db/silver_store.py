"""Canonical fixtures in PostgreSQL."""

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import Connection, text

from src.adapters.db.silver_common import (
    PayloadStore,
    create_entities,
    execute_many,
    insert,
    known_ids,
)
from src.adapters.db.silver_links import link_entities, record_discrepancies
from src.adapters.db.silver_matching import Plan, plan_fixtures
from src.application.ports import (
    FixtureBatch,
    RejectedRow,
    RowParserPort,
    StoredPayload,
)
from src.domain.fixtures import (
    FINISHED_STATUSES,
    NormalisedFixture,
    Score,
    normalise_name,
)
from src.domain.providers import (
    Observation,
    differences,
    higher_than,
    may_write,
    priority_rank,
)

# What makes two observations of a fixture different.
_CONTENT = (
    "kickoff_at",
    "status",
    "round",
    "stage",
    "venue_id",
    "ft_home",
    "ft_away",
    "et_home",
    "et_away",
    "pen_home",
    "pen_away",
)
_REVISION = (
    "fixture_id",
    "revision_no",
    *_CONTENT,
    "observed_at",
    "available_at",
    "payload_id",
)


def _resolve_named(
    connection: Connection,
    entity: str,
    attribute: str,
    provider: str,
    seen: dict[str, dict],
) -> dict[str, int]:
    """Leagues and venues: the latest match gives the name and the attribute.

    An unknown attribute never erases a known one, and an older match may only
    fill it in. So may a provider below another that knows the entity.
    """
    ids = known_ids(connection, entity, provider, list(seen))
    outranked = set(
        connection.execute(
            text(
                f"SELECT {entity}_id FROM silver.{entity}_external_ids "
                f"WHERE {entity}_id = ANY(:ids) AND provider = ANY(:higher)"
            ),
            {"ids": list(ids.values()), "higher": list(higher_than(provider))},
        ).scalars()
    )
    newer = (
        "(name_kickoff_at, name_observed_at) < " "(:name_kickoff_at, :name_observed_at)"
    )
    changes = [
        f"{column} = CASE WHEN {newer} THEN :{column} ELSE {column} END"
        for column in (
            "name",
            "normalized_name",
            "name_kickoff_at",
            "name_observed_at",
        )
    ]
    changes.append(
        f"{attribute} = CASE WHEN {newer} THEN coalesce(:{attribute}, {attribute}) "
        f"ELSE coalesce({attribute}, :{attribute}) END"
    )
    known = [{"id": ids[key], **row} for key, row in seen.items() if key in ids]
    execute_many(
        connection,
        text(
            f"UPDATE silver.{entity}s SET {', '.join(changes)} "
            f"WHERE {entity}_id = :id"
        ),
        [row for row in known if row["id"] not in outranked],
    )
    execute_many(
        connection,
        text(
            f"UPDATE silver.{entity}s SET {attribute} = "
            f"coalesce({attribute}, :{attribute}) WHERE {entity}_id = :id"
        ),
        [row for row in known if row["id"] in outranked],
    )
    new = {key: row for key, row in seen.items() if key not in ids}
    return ids | create_entities(connection, entity, provider, new)


def _named(
    values: dict[str, dict],
    key: str,
    name: str,
    attribute: str,
    value: str | None,
    when: tuple,
) -> None:
    """Keep, per external id, what the latest kickoff says."""
    kept = values.get(key)
    if kept is None or kept["name_kickoff_at"] < when[0]:
        values[key] = {
            "name": name,
            "normalized_name": normalise_name(name),
            attribute: value if value is not None or kept is None else kept[attribute],
            "name_kickoff_at": when[0],
            "name_observed_at": when[1],
        }
    elif kept[attribute] is None:
        kept[attribute] = value


def _restored(
    revisions: list, later: Any, position: tuple[Any, UUID]
) -> dict[str, Any] | None:
    """A late revision must not leak into a later observation.

    If that observation added no revision because it repeated an older one, its
    content needs a revision of its own, at its own time.
    """
    if later is None:
        return None
    seen = next(r for r in revisions if r["revision_no"] == later["revision_no"])
    if (seen["observed_at"], seen["payload_id"]) >= position:
        return None
    return {
        "fixture_id": later["fixture_id"],
        **{column: seen[column] for column in _CONTENT},
        "observed_at": later["observed_at"],
        "available_at": later["observed_at"],
        "payload_id": later["payload_id"],
    }


def _observed(provider: str, revision: Any) -> Observation:
    return Observation(
        provider,
        revision["status"],
        revision["kickoff_at"],
        Score(revision["ft_home"], revision["ft_away"]),
    )


def _replayed(
    season: str,
    provider: str,
    said: Any,
    revisions: list,
    later: list,
) -> tuple[list[dict[str, Any]], list[tuple[str, UUID, list]]]:
    """Judges the observations made after a late one as if it had come first.

    Returns the revisions to append, each at the position of the observation
    after which the match should have read otherwise, so that nothing claims to
    be known before it was observed; and, per refused observation, what it
    disagrees on. `said` is the revision of the late observation.
    """
    by_number = {r["revision_no"]: r for r in revisions}
    number = max(by_number)
    state, owner = said, provider
    added: list[dict[str, Any]] = []
    refused: list[tuple[str, UUID, list]] = []
    for seen in later:
        content = by_number[seen["revision_no"]]
        incoming = _observed(seen["provider"], content)
        standing = _observed(owner, state)
        outranked = priority_rank(incoming.provider) > priority_rank(owner)
        if outranked and not may_write(
            season, incoming.provider, incoming.status, (owner, standing.status)
        ):
            differing = differences(standing, incoming)
            refused.append((incoming.provider, seen["payload_id"], differing))
        else:
            if differences(standing, incoming) or not outranked:
                owner = incoming.provider
            state = content
        position = (seen["observed_at"], seen["payload_id"])
        reads = max(
            (
                r
                for r in (*revisions, *added)
                if (r["observed_at"], r["payload_id"]) <= position
            ),
            key=lambda r: (r["observed_at"], r["payload_id"], r["revision_no"]),
        )
        if any(reads[column] != state[column] for column in _CONTENT):
            number += 1
            added.append(
                {
                    "fixture_id": state["fixture_id"],
                    "revision_no": number,
                    **{column: state[column] for column in _CONTENT},
                    "observed_at": seen["observed_at"],
                    "available_at": seen["observed_at"],
                    "payload_id": seen["payload_id"],
                }
            )
    return added, refused


class PostgresSilverStore(PayloadStore):
    def _write(
        self,
        connection: Connection,
        provider: str,
        parser: RowParserPort,
        payload: StoredPayload,
        batch: FixtureBatch,
    ) -> tuple[int, int, int, Sequence[RejectedRow]]:
        fixtures, conflicts = self._split_conflicts(
            connection, provider, batch.fixtures
        )
        rejected = (
            *batch.rejected,
            *(
                RejectedRow(
                    batch.row_indexes[key], "DQ01", "fixture changed teams or season"
                )
                for key in conflicts
            ),
        )
        plan = plan_fixtures(connection, provider, fixtures, payload)
        rejected += tuple(
            RejectedRow(batch.row_indexes[key], error.rule_id, error.reason)
            for key, error in plan.rejected.items()
        )
        created, revisions, reviews = self._publish_fixtures(
            connection, provider, payload, plan
        )
        return created, revisions, reviews, rejected

    def _split_conflicts(
        self,
        connection: Connection,
        provider: str,
        fixtures: Sequence[NormalisedFixture],
    ) -> tuple[list[NormalisedFixture], list[str]]:
        """A fixture id must keep its teams, league and season."""
        stored = connection.execute(
            text(
                "SELECT fx.external_id, l.external_id, s.label, h.external_id, "
                "a.external_id FROM silver.fixture_external_ids fx "
                "JOIN silver.fixtures f USING (fixture_id) "
                "JOIN silver.seasons s USING (season_id) "
                "JOIN silver.league_external_ids l "
                "ON l.league_id = s.league_id AND l.provider = fx.provider "
                "JOIN silver.team_external_ids h "
                "ON h.team_id = f.home_team_id AND h.provider = fx.provider "
                "JOIN silver.team_external_ids a "
                "ON a.team_id = f.away_team_id AND a.provider = fx.provider "
                "WHERE fx.provider = :provider AND fx.external_id = ANY(:externals)"
            ),
            {"provider": provider, "externals": [f.external_id for f in fixtures]},
        )
        identity = {row[0]: tuple(row[1:]) for row in stored}
        kept: list[NormalisedFixture] = []
        conflicts: list[str] = []
        for f in fixtures:
            current = (
                f.league.external_id,
                f.season_label,
                f.home.external_id,
                f.away.external_id,
            )
            if identity.get(f.external_id, current) == current:
                kept.append(f)
            else:
                conflicts.append(f.external_id)
        return kept, conflicts

    def _publish_fixtures(
        self,
        connection: Connection,
        provider: str,
        payload: StoredPayload,
        plan: Plan,
    ) -> tuple[int, int, int]:
        """Returns fixtures created, revisions added and mapping reviews opened."""
        if not plan.accepted:
            return 0, 0, 0
        fixtures = plan.written
        observed_at = payload.observed_at
        leagues: dict[str, dict] = {}
        venues: dict[str, dict] = {}
        for f in plan.accepted:
            when = (f.kickoff_at, observed_at)
            league = f.league
            _named(
                leagues,
                league.external_id,
                league.name,
                "country",
                league.country,
                when,
            )
        # No venue comes from a row that is not written.
        for f in fixtures:
            if f.venue:
                _named(
                    venues,
                    f.venue.external_id,
                    f.venue.name,
                    "city",
                    f.venue.city,
                    (f.kickoff_at, observed_at),
                )
        league_ids = _resolve_named(connection, "league", "country", provider, leagues)
        venue_ids = _resolve_named(connection, "venue", "city", provider, venues)
        link_entities(connection, provider, plan.links)
        sightings: dict[tuple[str, str], Any] = {}
        for f in plan.accepted:
            for team in (f.home, f.away):
                key = (team.external_id, team.name)
                sightings[key] = max(sightings.get(key, f.kickoff_at), f.kickoff_at)
        team_ids, _ = self._publish_names(
            connection, "team", provider, observed_at, sightings
        )
        season_ids = self._publish_seasons(connection, league_ids, fixtures)

        externals = [f.external_id for f in fixtures]
        fixture_ids = known_ids(connection, "fixture", provider, externals)
        new = {
            f.external_id: {
                "season_id": season_ids[
                    league_ids[f.league.external_id], f.season_label
                ],
                "home_team_id": team_ids[f.home.external_id],
                "away_team_id": team_ids[f.away.external_id],
            }
            for f in fixtures
            if f.external_id not in fixture_ids
        }
        fixture_ids |= create_entities(connection, "fixture", provider, new)
        revisions = self._publish_revisions(
            connection, payload, fixtures, fixture_ids, venue_ids
        )
        revisions += self._outrank_later(
            connection, provider, payload, fixtures, fixture_ids
        )
        reviews = sum(
            self._open_reviews(connection, entity, ids.values(), payload.payload_id)
            for entity, ids in (
                ("league", league_ids),
                ("team", team_ids),
                ("venue", venue_ids),
            )
        )
        record_discrepancies(
            connection, provider, payload.payload_id, plan.discrepancies
        )
        return len(new), revisions, reviews

    def _publish_seasons(
        self,
        connection: Connection,
        league_ids: dict[str, int],
        fixtures: Sequence[NormalisedFixture],
    ) -> dict[tuple[int, str], int]:
        wanted = {(league_ids[f.league.external_id], f.season_label) for f in fixtures}
        if not wanted:  # every row of this payload was refused a write
            return {}
        connection.execute(
            insert(
                "silver.seasons",
                ("league_id", "label"),
                "ON CONFLICT (league_id, label) DO NOTHING",
            ),
            [{"league_id": league, "label": label} for league, label in wanted],
        )
        found = connection.execute(
            text(
                "SELECT league_id, label, season_id FROM silver.seasons "
                "WHERE league_id = ANY(:leagues)"
            ),
            {"leagues": list(league_ids.values())},
        )
        return {(league, label): season for league, label, season in found}

    def _publish_revisions(
        self,
        connection: Connection,
        payload: StoredPayload,
        fixtures: Sequence[NormalisedFixture],
        fixture_ids: dict[str, int],
        venue_ids: dict[str, int],
    ) -> int:
        contents = {
            fixture_ids[f.external_id]: {
                "kickoff_at": f.kickoff_at,
                "status": f.status,
                "round": f.round,
                "stage": f.stage.value,
                "venue_id": venue_ids[f.venue.external_id] if f.venue else None,
                "ft_home": f.regulation.home,
                "ft_away": f.regulation.away,
                "et_home": f.extra_time.home,
                "et_away": f.extra_time.away,
                "pen_home": f.penalties.home,
                "pen_away": f.penalties.away,
            }
            for f in fixtures
        }
        return self._append_revisions(connection, payload, contents)

    def _append_revisions(
        self,
        connection: Connection,
        payload: StoredPayload,
        contents: dict[int, dict[str, Any]],
    ) -> int:
        """Append a revision when the content differs from the one before it.

        "Before" means by (observed_at, payload_id), not by insertion, and the
        current revision is the greatest of (observed_at, payload_id,
        revision_no). So an older payload processed late is kept as history and
        never becomes current. contents: by fixture id.
        """
        ids = list(contents)
        history: dict[int, list] = {}
        for row in connection.execute(
            text(
                "SELECT * FROM silver.fixture_revisions "
                "WHERE fixture_id = ANY(:ids) "
                "ORDER BY fixture_id, observed_at, payload_id, revision_no"
            ),
            {"ids": ids},
        ).mappings():
            history.setdefault(row["fixture_id"], []).append(row)
        later = self._next_observations(connection, ids, payload)
        observed_at = payload.observed_at
        position = (observed_at, payload.payload_id)
        added: list[dict] = []
        observations: list[dict] = []
        for fixture_id, content in contents.items():
            revisions = history.get(fixture_id, [])
            previous = next(
                (
                    r
                    for r in reversed(revisions)
                    if (r["observed_at"], r["payload_id"]) <= position
                ),
                None,
            )
            seen = {"fixture_id": fixture_id, "payload_id": payload.payload_id}
            if previous and all(previous[c] == content[c] for c in _CONTENT):
                revision_no = previous["revision_no"]
            else:
                revision_no = 1 + max((r["revision_no"] for r in revisions), default=0)
                added.append(
                    {
                        **seen,
                        "revision_no": revision_no,
                        **content,
                        "observed_at": observed_at,
                        # When a historic result was first known is decided in S04.
                        "available_at": observed_at,
                    }
                )
                restored = _restored(revisions, later.get(fixture_id), position)
                if restored and any(restored[c] != content[c] for c in _CONTENT):
                    added.append({**restored, "revision_no": revision_no + 1})
            observations.append(
                {**seen, "observed_at": observed_at, "revision_no": revision_no}
            )
        execute_many(connection, insert("silver.fixture_revisions", _REVISION), added)
        execute_many(
            connection,
            insert(
                "silver.fixture_observations",
                ("fixture_id", "payload_id", "observed_at", "revision_no"),
                "ON CONFLICT (fixture_id, payload_id) "
                "DO UPDATE SET revision_no = excluded.revision_no",
            ),
            observations,
        )
        # A restored revision now is what its later observation saw.
        execute_many(
            connection,
            text(
                "UPDATE silver.fixture_observations SET revision_no = :revision_no "
                "WHERE fixture_id = :fixture_id AND payload_id = :payload_id"
            ),
            [r for r in added if r["payload_id"] != payload.payload_id],
        )
        return len(added)

    def _next_observations(
        self, connection: Connection, ids: list[int], payload: StoredPayload
    ) -> dict[int, Any]:
        """Per fixture, the first observation made after this payload."""
        found = connection.execute(
            text(
                "SELECT DISTINCT ON (fixture_id) * FROM silver.fixture_observations "
                "WHERE fixture_id = ANY(:ids) "
                "AND (observed_at, payload_id) > (:observed_at, :payload_id) "
                "ORDER BY fixture_id, observed_at, payload_id"
            ),
            {
                "ids": ids,
                "observed_at": payload.observed_at,
                "payload_id": payload.payload_id,
            },
        ).mappings()
        return {row["fixture_id"]: row for row in found}

    def _outrank_later(
        self,
        connection: Connection,
        provider: str,
        payload: StoredPayload,
        fixtures: Sequence[NormalisedFixture],
        fixture_ids: dict[str, int],
    ) -> int:
        """A final result processed late still outranks the lower priority
        sources observed after it. Returns the revisions appended."""
        finished = {
            fixture_ids[f.external_id]: f.season_label
            for f in fixtures
            if f.status in FINISHED_STATUSES
        }
        observations: dict[int, list] = {}
        for row in connection.execute(
            text(
                "SELECT o.*, p.provider FROM silver.fixture_observations o "
                "JOIN bronze.raw_payloads p USING (payload_id) "
                "WHERE o.fixture_id = ANY(:ids) "
                "AND (o.observed_at, o.payload_id) >= (:observed_at, :payload_id) "
                "ORDER BY o.fixture_id, o.observed_at, o.payload_id"
            ),
            {
                "ids": list(finished),
                "observed_at": payload.observed_at,
                "payload_id": payload.payload_id,
            },
        ).mappings():
            observations.setdefault(row["fixture_id"], []).append(row)
        rank = priority_rank(provider)
        added: list[dict[str, Any]] = []
        refused: dict[tuple[str, UUID], list] = {}
        for fixture_id, (own, *later) in observations.items():
            if not any(priority_rank(o["provider"]) > rank for o in later):
                continue
            revisions = list(
                connection.execute(
                    text(
                        "SELECT * FROM silver.fixture_revisions "
                        "WHERE fixture_id = :id"
                    ),
                    {"id": fixture_id},
                ).mappings()
            )
            said = next(r for r in revisions if r["revision_no"] == own["revision_no"])
            found, disagreeing = _replayed(
                finished[fixture_id], provider, said, revisions, later
            )
            added += found
            for source, payload_id, differing in disagreeing:
                refused.setdefault((source, payload_id), []).extend(
                    (fixture_id, *difference) for difference in differing
                )
        execute_many(connection, insert("silver.fixture_revisions", _REVISION), added)
        for (source, payload_id), rows in refused.items():
            record_discrepancies(connection, source, payload_id, rows)
        return len(added)
