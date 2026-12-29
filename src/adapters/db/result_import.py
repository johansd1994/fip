"""Finish stored matches with the results of Open Matchday, all or nothing."""

from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from sqlalchemy import Connection, Engine, text

from src.adapters.db.dataset_import import _SameTransaction, refuse_pending_calendars
from src.adapters.db.raw_payload_store import PostgresRawPayloadStore
from src.adapters.db.silver_common import SILVER_LOCK_KEY, known_ids
from src.adapters.db.silver_links import EntityLink, link_entities
from src.adapters.db.silver_results import (
    HELD,
    PUBLISHED,
    PostgresResultStore,
    resolve,
    season_fixtures,
    team_key,
)
from src.adapters.db.silver_store import PostgresSilverStore
from src.adapters.providers.open_matchday import ENDPOINT, OpenMatchdayParser
from src.application.ports import (
    PayloadSource,
    RawPayload,
    RowParserPort,
    RunState,
)
from src.application.transform import TransformPayloads
from src.domain.calendar_links import Played, link_teams
from src.domain.fixtures import FINISHED_STATUSES, normalise_name
from src.domain.providers import API_FOOTBALL, OPEN_MATCHDAY

# By API-Football league id.
Results = Mapping[int, list[dict[str, Any]]]


@dataclass(frozen=True)
class Competition:
    name: str
    new: int  # matches that got their first result
    last_result: date | None
    pending: int  # not played and dated before the download


@dataclass(frozen=True)
class ResultReport:
    links: int
    competitions: list[Competition]
    equal: int  # rows of a match that already had this score
    repeated: int  # further rows of a match
    corrected: int
    discrepancies: int  # matches that keep another result than the source's
    quarantined: dict[str, int]  # rows by rule
    unpublished: int  # knockout and qualifying matches
    unlinked: list[str]


def _evidence_rows(rows: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    """One row per match. A team plays once a day, so rows of one date and score
    that share a name are one match in two spellings. The row of the source that
    gives most of the file stays: its spelling is the one to link."""
    sources = Counter(r["source"] for r in rows)
    ordered = sorted(
        rows,
        key=lambda r: (-sources[r["source"]], r["source"], r["home"], r["away"]),
    )
    kept: list[Mapping[str, Any]] = []
    taken: set[tuple[Any, ...]] = set()
    for row in ordered:
        match = row["date"], row["ft_home"], row["ft_away"]
        sides = {(*match, "home", row["home"]), (*match, "away", row["away"])}
        if taken.isdisjoint(sides):
            kept.append(row)
            taken |= sides
    return kept


def _link_teams(
    connection: Connection, league: int, season: str, rows: Sequence[Mapping[str, Any]]
) -> list[str]:
    """Links names by the calendar and shared scores. Returns those without."""
    names = sorted({name for r in rows for name in (r["home"], r["away"])})
    known = known_ids(
        connection, "team", OPEN_MATCHDAY, [team_key(league, n) for n in names]
    )
    taken = set(
        connection.execute(
            text(
                "SELECT team_id FROM silver.team_external_ids "
                "WHERE provider = :provider AND external_id LIKE :prefix"
            ),
            {"provider": OPEN_MATCHDAY, "prefix": f"{league}:%"},
        ).scalars()
    )
    source = [
        Played(
            r["home"],
            r["away"],
            (date.fromisoformat(r["date"]), r["ft_home"], r["ft_away"]),
        )
        for r in _evidence_rows(rows)
    ]
    stored = [
        Played(
            f["home_team_id"],
            f["away_team_id"],
            (f["kickoff_at"].date(), f["ft_home"], f["ft_away"]),
        )
        for f in season_fixtures(connection, league, season)
        if f["ft_home"] is not None
    ]
    spelled: dict[int, set[str]] = defaultdict(set)
    for team_id, name in connection.execute(
        text("SELECT team_id, normalized_name FROM silver.team_names")
    ):
        spelled[team_id].add(name)
    found = link_teams(source, stored, {n: normalise_name(n) for n in names}, spelled)
    links = [
        EntityLink(
            "team",
            team_key(league, name),
            match.team,
            "calendar",
            {
                "league_id": league,
                "confirmed": match.confirmed,
                "matches": match.matches,
            },
        )
        for name, match in found.items()
        if team_key(league, name) not in known and match.team not in taken
    ]
    link_entities(connection, OPEN_MATCHDAY, links)
    linked = {*known, *(link.external_id for link in links)}
    return [n for n in names if team_key(league, n) not in linked]


def _publish(
    connection: Connection,
    results: Results,
    season: int,
    release: str,
    observed_at: datetime,
) -> None:
    bound: Any = _SameTransaction(connection)
    raw = PostgresRawPayloadStore(bound)
    run_id = raw.start_run(OPEN_MATCHDAY, "datasets import-results")
    use_case = TransformPayloads(
        raw, PostgresResultStore(bound), (OpenMatchdayParser(),)
    )
    stored = 0
    for league, rows in results.items():
        params: dict[str, int | str] = {
            "league": league,
            "season": season,
            "release": release,
        }
        stored += raw.save(
            run_id,
            RawPayload(
                OPEN_MATCHDAY,
                ENDPOINT,
                params,
                observed_at,
                PayloadSource.LOCAL_IMPORT,
                len(rows),
                rows,
            ),
        )
        use_case.execute(OPEN_MATCHDAY, "datasets import-results")
    raw.finish_run(run_id, RunState.SUCCEEDED, 0, stored)


def _report(
    connection: Connection,
    results: Results,
    season: str,
    observed_at: datetime,
    before: Mapping[int, dict[int, dict[str, Any]]],
    links: int,
    unlinked: list[str],
) -> ResultReport:
    """From the rows and the state before and after, not from what was processed:
    importing the same files again reports the same matches."""
    competitions = []
    equal = repeated = corrected = discrepancies = unpublished = 0
    quarantined: Counter = Counter()
    parser = OpenMatchdayParser()
    for league, rows in results.items():
        after = {
            f["fixture_id"]: f for f in season_fixtures(connection, league, season)
        }
        batch = parser.parse(rows, {}, len(rows))
        resolved = resolve(connection, league, season, batch.rows, observed_at)
        quarantined.update(error.rule_id for error in resolved.rejected.values())
        for fixture, same in resolved.matched:
            repeated += len(same) - 1
            if fixture["stage"] not in PUBLISHED:
                unpublished += 1
                continue
            was = before[league][fixture["fixture_id"]]
            score = same[0].score.home, same[0].score.away
            if was["status"] in FINISHED_STATUSES:
                equal += (was["ft_home"], was["ft_away"]) == score
            now = after[fixture["fixture_id"]]
            if now["status"] not in FINISHED_STATUSES or (
                (now["ft_home"], now["ft_away"]) != score
            ):
                discrepancies += 1
        new = 0
        last = None
        pending = 0
        for fixture_id, now in after.items():
            was = before[league][fixture_id]
            if now["status"] in FINISHED_STATUSES:
                day = now["kickoff_at"].date()
                last = day if last is None else max(last, day)
                if was["status"] not in FINISHED_STATUSES:
                    new += 1
                else:
                    corrected += (was["ft_home"], was["ft_away"]) != (
                        now["ft_home"],
                        now["ft_away"],
                    )
            elif (
                now["status"] not in HELD
                and now["kickoff_at"].date() < observed_at.date()
            ):
                pending += 1
        name = connection.execute(
            text(
                "SELECT l.name FROM silver.leagues l "
                "JOIN silver.league_external_ids x USING (league_id) "
                "WHERE x.provider = :provider AND x.external_id = :league"
            ),
            {"provider": API_FOOTBALL, "league": str(league)},
        ).scalar()
        competitions.append(Competition(name or str(league), new, last, pending))
    names = {league: c.name for league, c in zip(results, competitions, strict=True)}
    spelled = []
    for key in unlinked:
        league_id, name = key.split(":", 1)
        spelled.append(f"{name} ({names[int(league_id)]})")
    return ResultReport(
        links,
        competitions,
        equal,
        repeated,
        corrected,
        discrepancies,
        dict(sorted(quarantined.items())),
        unpublished,
        spelled,
    )


def import_results(
    engine: Engine,
    results: Results,
    season: int,
    release: str,
    observed_at: datetime,
    *,
    calendars: Sequence[RowParserPort],
    apply: bool,
) -> ResultReport:
    """Without apply everything is done and then rolled back."""
    label = str(season)
    with engine.connect().execution_options(
        isolation_level="READ COMMITTED"
    ) as connection:
        transaction = connection.begin()
        connection.execute(
            text("SELECT pg_advisory_xact_lock(:key)"), {"key": SILVER_LOCK_KEY}
        )
        bound: Any = _SameTransaction(connection)
        refuse_pending_calendars(PostgresSilverStore(bound), calendars)
        before = {
            league: {
                f["fixture_id"]: f for f in season_fixtures(connection, league, label)
            }
            for league in results
        }
        unlinked: list[str] = []
        links = 0
        for league, rows in results.items():
            names = {name for r in rows for name in (r["home"], r["away"])}
            missing = _link_teams(connection, league, label, rows)
            unlinked += [team_key(league, name) for name in missing]
            links += len(names) - len(missing)
        _publish(connection, results, season, release, observed_at)
        report = _report(
            connection,
            results,
            label,
            observed_at,
            before,
            links,
            unlinked,
        )
        if apply:
            transaction.commit()
        else:
            transaction.rollback()
    return report
