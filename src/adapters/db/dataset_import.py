"""Load 11footy matches into bronze and silver, all or nothing."""

from collections.abc import Collection, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import Connection, Engine, text

from src.adapters.db.raw_payload_store import PostgresRawPayloadStore
from src.adapters.db.silver_common import SILVER_LOCK_KEY, known_ids
from src.adapters.db.silver_links import EntityLink, link_entities
from src.adapters.db.silver_store import PostgresSilverStore
from src.adapters.providers.dataset_files import DatasetError
from src.adapters.providers.eleven_footy import (
    ENDPOINT,
    ElevenFootyParser,
    to_fixture,
)
from src.application.ports import (
    PayloadSource,
    RawPayload,
    RowParserPort,
    RunState,
)
from src.application.transform import TransformPayloads
from src.domain.calendar_links import Played, TeamMatch, link_teams
from src.domain.fixtures import InvalidFixture, normalise_name
from src.domain.providers import API_FOOTBALL, ELEVEN_FOOTY, may_create

Matches = Mapping[tuple[str, int], list[dict[str, Any]]]


@dataclass(frozen=True)
class ImportReport:
    links: dict[str, int]  # new, by entity type
    fixtures: int
    revisions: int
    discrepancies: int
    reviews: int
    warnings: int
    quarantined: dict[str, int]  # new rows by rule
    new_teams: list[str]
    unlinked_teams: list[str]  # in the files, with no team in silver
    namesakes: list[str]  # new teams named like another one
    unapplied: list[str]  # reviewed pairs whose API team is not stored


class _SameTransaction:
    """Stands in for the Engine of the stores: their transactions become
    savepoints of one transaction, so that all of it commits or none."""

    def __init__(self, connection: Connection) -> None:
        self._connection = connection

    def connect(self) -> "_SameTransaction":
        return self

    def execution_options(self, **options: Any) -> "_SameTransaction":
        return self

    def __enter__(self) -> "_SameTransaction":
        return self

    def __exit__(self, *error: object) -> None:
        return None

    @contextmanager
    def begin(self) -> Iterator[Connection]:
        with self._connection.begin_nested():
            yield self._connection

    def execute(self, *args: Any) -> Any:
        return self._connection.execute(*args)


def _link_leagues(connection: Connection, leagues: Mapping[str, int]) -> dict[str, int]:
    """Silver league by 11footy code, as configured."""
    codes = known_ids(connection, "league", ELEVEN_FOOTY, list(leagues))
    ours = known_ids(
        connection, "league", API_FOOTBALL, [str(i) for i in leagues.values()]
    )
    links = []
    for code, external in leagues.items():
        if code in codes:
            continue
        if str(external) not in ours:
            raise DatasetError(f"la liga {external} no está en la base")
        codes[code] = ours[str(external)]
        evidence = {"api_football_id": external}
        links.append(EntityLink("league", code, codes[code], "configuration", evidence))
    link_entities(connection, ELEVEN_FOOTY, links)
    return codes


def refuse_pending_calendars(
    silver: PostgresSilverStore, calendars: Sequence[RowParserPort]
) -> None:
    """API-Football is published first, so that arrival order changes no result."""
    if any(
        silver.pending_payload_ids(API_FOOTBALL, p.endpoint, p.version)
        for p in calendars
    ):
        raise DatasetError(
            "hay calendarios de API-Football pendientes; ejecuta "
            "uv run python -m src.pipelines.transformation.cli fixtures"
        )


def _link_reviewed(connection: Connection, pairs: Mapping[str, int]) -> list[str]:
    """Pairs a person checked: 11footy id to API-Football id. Returns those
    that could not be applied, as text."""
    ours = known_ids(connection, "team", API_FOOTBALL, [str(i) for i in pairs.values()])
    found = connection.execute(
        text(
            "SELECT external_id, team_id FROM silver.team_external_ids "
            "WHERE provider = :provider"
        ),
        {"provider": ELEVEN_FOOTY},
    )
    linked = {external: team_id for external, team_id in found}
    links, unapplied = [], []
    for external, api_id in pairs.items():
        team_id = ours.get(str(api_id))
        if team_id is None:
            unapplied.append(f"{external}: {api_id}")
            continue
        if linked.get(external) == team_id:
            continue
        if external in linked or team_id in linked.values():
            raise DatasetError(
                f"la pareja {external}: {api_id} de configs/datasets.yaml "
                "contradice un vínculo existente"
            )
        evidence = {"api_football_id": api_id}
        links.append(EntityLink("team", external, team_id, "configuration", evidence))
        linked[external] = team_id
    link_entities(connection, ELEVEN_FOOTY, links)
    return unapplied


def calendar_team_links(
    connection: Connection, matches: Matches, leagues: Mapping[str, int]
) -> dict[str, TeamMatch]:
    """Unlinked 11footy teams, by 11footy id. Reads only.

    From the seasons both sources have, which only API-Football writes.
    """
    source: list[Played] = []
    names: dict[str, str] = {}
    seasons = set()
    for (code, season), rows in matches.items():
        if may_create(str(season), ELEVEN_FOOTY) or code not in leagues:
            continue
        seasons.add(str(season))
        for row in rows:
            try:
                f = to_fixture(row)
            except InvalidFixture:
                continue
            if f.regulation.home is None:
                continue
            slot = (
                leagues[code],
                f.season_label,
                f.kickoff_at.date(),
                f.regulation.home,
                f.regulation.away,
            )
            source.append(Played(f.home.external_id, f.away.external_id, slot))
            for team in (f.home, f.away):
                names[team.external_id] = normalise_name(team.name)
    found = connection.execute(
        text(
            "SELECT s.league_id, s.label, (r.kickoff_at AT TIME ZONE 'UTC')::date, "
            "r.ft_home, r.ft_away, f.home_team_id, f.away_team_id "
            "FROM silver.fixtures f JOIN silver.seasons s USING (season_id) "
            "JOIN silver.current_fixture_revisions r USING (fixture_id) "
            "WHERE s.label = ANY(:seasons) AND r.ft_home IS NOT NULL"
        ),
        {"seasons": list(seasons)},
    )
    stored = [Played(home, away, tuple(slot)) for *slot, home, away in found]
    stored_names: dict[int, set[str]] = {}
    for team_id, name in connection.execute(
        text("SELECT team_id, normalized_name FROM silver.team_names")
    ):
        stored_names.setdefault(team_id, set()).add(name)
    linked = known_ids(connection, "team", ELEVEN_FOOTY, list(names))
    taken = set(
        connection.execute(
            text(
                "SELECT team_id FROM silver.team_external_ids "
                "WHERE provider = :provider"
            ),
            {"provider": ELEVEN_FOOTY},
        ).scalars()
    )
    return {
        external: found
        for external, found in link_teams(source, stored, names, stored_names).items()
        if external not in linked and found.team not in taken
    }


def _link_teams(
    connection: Connection, matches: Matches, leagues: Mapping[str, int]
) -> None:
    found = calendar_team_links(connection, matches, leagues)
    link_entities(
        connection,
        ELEVEN_FOOTY,
        [
            EntityLink(
                "team",
                external,
                link.team,
                "calendar",
                {"confirmed": link.confirmed, "matches": link.matches},
            )
            for external, link in found.items()
        ],
    )


_COUNTED = {
    "fixtures": "silver.fixtures",
    "revisions": "silver.fixture_revisions",
    "discrepancies": "metadata.source_discrepancies",
    "reviews": "metadata.mapping_reviews",
}


def _grouped(connection: Connection, table: str, column: str) -> dict[str, int]:
    found = connection.execute(
        text(f"SELECT {column}, count(*) FROM {table} GROUP BY 1 ORDER BY 1")
    )
    return {key: count for key, count in found}


def _counts(connection: Connection) -> dict[str, int]:
    return {
        key: connection.execute(text(f"SELECT count(*) FROM {table}")).scalar_one()
        for key, table in _COUNTED.items()
    }


def _added(after: dict[str, int], before: dict[str, int]) -> dict[str, int]:
    return {k: n - before.get(k, 0) for k, n in after.items() if n != before.get(k, 0)}


def _publish(
    connection: Connection,
    matches: Matches,
    contradicted: Collection[str],
    release: str,
    observed_at: datetime,
) -> int:
    """Returns the warnings.

    Newest season first, leagues before cups: that is where API-Football already
    has matches that identify a team, before an older one would create it.
    """
    bound: Any = _SameTransaction(connection)
    raw = PostgresRawPayloadStore(bound)
    run_id = raw.start_run(ELEVEN_FOOTY, "datasets import")
    use_case = TransformPayloads(
        raw, PostgresSilverStore(bound), (ElevenFootyParser(contradicted),)
    )
    stored = warnings = 0
    order = sorted(matches, key=lambda k: (-k[1], k[0].startswith(("CL", "EL")), k[0]))
    for code, season in order:
        rows = matches[code, season]
        params: dict[str, int | str] = {
            "competition": code,
            "season": season,
            "release": release,
        }
        stored += raw.save(
            run_id,
            RawPayload(
                ELEVEN_FOOTY,
                ENDPOINT,
                params,
                observed_at,
                PayloadSource.LOCAL_IMPORT,
                len(rows),
                rows,
            ),
        )
        warnings += use_case.execute(ELEVEN_FOOTY, "datasets import").warnings
    raw.finish_run(run_id, RunState.SUCCEEDED, 0, stored)
    return warnings


def import_matches(
    engine: Engine,
    matches: Matches,
    leagues: Mapping[str, int],
    pairs: Mapping[str, int],
    contradicted: Collection[str],
    release: str,
    observed_at: datetime,
    *,
    calendars: Sequence[RowParserPort],
    apply: bool,
) -> ImportReport:
    """Without apply everything is done and then rolled back."""
    with engine.connect().execution_options(
        isolation_level="READ COMMITTED"
    ) as connection:
        transaction = connection.begin()
        connection.execute(
            text("SELECT pg_advisory_xact_lock(:key)"), {"key": SILVER_LOCK_KEY}
        )
        # Again, now that no other writer can publish. Raw ingestion does not
        # take this lock: a calendar stored after this point is not seen and
        # will be published after the import, as older than what it wrote.
        bound: Any = _SameTransaction(connection)
        refuse_pending_calendars(PostgresSilverStore(bound), calendars)
        before = _counts(connection)
        links = _grouped(connection, "metadata.entity_links", "entity_type")
        rules = _grouped(connection, "bronze.quarantine", "rule_id")
        teams = set(
            connection.execute(text("SELECT team_id FROM silver.teams")).scalars()
        )
        codes = _link_leagues(connection, leagues)
        unapplied = _link_reviewed(connection, pairs)
        _link_teams(connection, matches, codes)
        warnings = _publish(connection, matches, contradicted, release, observed_at)
        names = {
            str(row[f"{side}_team_id"]): row[f"{side}_name"]
            for rows in matches.values()
            for row in rows
            for side in ("home", "away")
        }
        linked = known_ids(connection, "team", ELEVEN_FOOTY, list(names))
        counted = {k: n - before[k] for k, n in _counts(connection).items()}
        found = connection.execute(text("SELECT team_id, name FROM silver.teams"))
        new = {team_id: name for team_id, name in found if team_id not in teams}
        namesakes = connection.execute(
            text(
                "SELECT first_id, second_id FROM metadata.mapping_reviews "
                "WHERE entity_type = 'team'"
            )
        ).all()
        report = ImportReport(
            links=_added(
                _grouped(connection, "metadata.entity_links", "entity_type"), links
            ),
            quarantined=_added(
                _grouped(connection, "bronze.quarantine", "rule_id"), rules
            ),
            new_teams=sorted(new.values()),
            namesakes=sorted({new[i] for pair in namesakes for i in pair if i in new}),
            unlinked_teams=sorted(n for i, n in names.items() if i not in linked),
            warnings=warnings,
            unapplied=unapplied,
            **counted,
        )
        if apply:
            transaction.commit()
        else:
            transaction.rollback()
    return report
