"""Open Matchday results over stored matches. All data is synthetic."""

# The imported fixtures are used as parameters.
# ruff: noqa: F811

import json
import shutil

import pytest

from src.adapters.db.raw_payload_store import PostgresRawPayloadStore
from src.adapters.db.silver_results import PostgresResultStore
from src.adapters.db.silver_store import PostgresSilverStore
from src.adapters.providers.api_football_fixtures import ApiFootballFixtureParser
from src.adapters.providers.open_matchday import OpenMatchdayParser
from src.application.ports import PayloadSource, RawPayload
from src.application.transform import TransformPayloads
from src.config.settings import Settings
from src.pipelines.datasets import cli
from tests.fixture_rows import fixture_row
from tests.integration.test_quota_ledger import (
    database,  # noqa: F401  (fixture: guarded, migrated test database)
)
from tests.integration.test_silver_providers import (
    engine,  # noqa: F401
    publish,
    silver_engine,  # noqa: F401
)
from tests.integration.test_silver_store import NOW, counts, query, save
from tests.matchday_rows import FOLDERS, config_text, csv_bytes, result, server

pytestmark = pytest.mark.integration

LEAGUE, CUP = FOLDERS
NAMES = {1: "Uno FC", 2: "Dos FC", 3: "Tres FC"}
# A round robin: each pair meets at home once, on its own day of September.
PAIRS = ((1, 2), (2, 1), (1, 3), (3, 1), (2, 3), (3, 2))


def day(number):
    return f"2026-09-{number + 1:02d}"


def stored(fixture_id, number, home, away, status="FT", **values):
    played = status == "FT"
    score = (number, 0) if played else (None, None)
    return fixture_row(
        fixture_id,
        home=home,
        away=away,
        season=2026,
        kickoff=f"{day(number)}T14:00:00+00:00",
        status=status,
        goals=score,
        fulltime=score,
        **values,
    )


def league_calendar(last_status="NS"):
    """Four played and two to play."""
    return [
        stored(100 + n, n, *pair, status="FT" if n < 4 else last_status)
        for n, pair in enumerate(PAIRS)
    ]


def cup_calendar():
    """Five matches of the league phase, one still to play, and a knockout one."""
    rounds = ["League Stage - 1"] * 5 + ["Round of 16"]
    statuses = ["FT", "FT", "FT", "NS", "NS", "FT"]
    pairs = ((1, 2), (2, 1), (3, 1), (1, 3), (2, 3), (3, 2))
    return [
        stored(200 + n, n, *pair, status=statuses[n], league=2, round_name=rounds[n])
        for n, pair in enumerate(pairs)
    ]


def publish_cup(engine):  # noqa: F811
    """The second competition, stored as its own request."""
    raw = PostgresRawPayloadStore(engine)
    rows = cup_calendar()
    raw.save(
        raw.start_run("api_football", "synthetic"),
        RawPayload(
            "api_football",
            "fixtures",
            {"league": 2, "season": 2026},
            NOW,
            PayloadSource.LOCAL_IMPORT,
            len(rows),
            rows,
        ),
    )
    TransformPayloads(
        raw,
        PostgresSilverStore(engine),
        (ApiFootballFixtureParser(),),
    ).execute("api_football", "synthetic")


def played(number, home, away, **values):
    values.setdefault("score", (number, 0))
    values.setdefault("day", day(number))
    return result(NAMES.get(home, home), NAMES.get(away, away), **values)


def league_rows():
    rows = [played(n, *pair) for n, pair in enumerate(PAIRS)]
    rows[4]["time"] = "14:00"  # an hour before the stored kickoff
    rows[5]["time"] = "20:00"  # moved: five hours after it
    return rows


class Source:
    """The command against files served as the hosts would."""

    def __init__(self, engine, tmp_path):
        self.engine = engine
        self.root = tmp_path / "external"
        self.config = tmp_path / "datasets.yaml"
        pinned = "{version: null, url: u, files: {}}"
        self.config.write_text(
            f"eleven_footy: {pinned}\nopenfootball: {pinned}\nleagues: {{}}\n"
            + config_text(),
            encoding="utf-8",
        )
        self.settings = Settings(
            _env_file=None,
            database_url=engine.url.render_as_string(hide_password=False),
        )

    def refresh(self, league=None, cup=(), commit="a" * 40):
        files = {
            LEAGUE: csv_bytes(league_rows() if league is None else league),
            CUP: csv_bytes(list(cup)),
        }
        transport = server(files, commit=commit)
        paths = {"config": self.config, "external": self.root}
        assert cli.main(["refresh"], transport=transport, **paths) == 0

    def run(self, *args):
        return cli.main(
            ["import-results", *args],
            settings=self.settings,
            config=self.config,
            external=self.root,
        )


@pytest.fixture
def source(engine, tmp_path):
    publish(engine, "api_football", *league_calendar())
    return Source(engine, tmp_path)


def matches(engine, league=39):
    """(status, goals, kickoff hour) by day of September."""
    found = query(
        engine,
        "SELECT r.status, r.ft_home, r.ft_away, r.kickoff_at, r.round, r.venue_id "
        "FROM silver.current_fixture_revisions r "
        "JOIN silver.fixtures f USING (fixture_id) "
        "JOIN silver.seasons s USING (season_id) "
        "JOIN silver.league_external_ids l USING (league_id) "
        f"WHERE l.provider = 'api_football' AND l.external_id = '{league}' "
        "ORDER BY r.kickoff_at",
    )
    return [
        (r["status"], r["ft_home"], r["ft_away"], r["kickoff_at"].hour) for r in found
    ]


def state(engine):
    extra = ("bronze.raw_payloads", "metadata.entity_links", "bronze.quarantine")
    found = {t: query(engine, f"SELECT count(*) AS n FROM {t}")[0] for t in extra}
    return counts(engine) | found


def revisions(engine):
    return counts(engine)["silver.fixture_revisions"]


def test_a_dry_run_writes_nothing_and_apply_finishes_what_exists(source, capsys):
    engine = source.engine
    source.refresh()
    before = state(engine)
    assert source.run() == 0
    printed = capsys.readouterr().out
    assert "Simulación" in printed and "League 39: 2" in printed
    assert state(engine) == before
    assert source.run("--apply") == 0
    printed = capsys.readouterr().out
    assert "Resultados nuevos: League 39: 2." in printed
    assert "Ya iguales: 4." in printed and "Discrepancias: 0." in printed
    assert "último resultado 2026-09-06; pendientes anteriores" in printed
    # The kept kickoff, and the moved one at the source's time (UTC+1).
    assert matches(engine)[4:] == [("FT", 4, 0, 14), ("FT", 5, 0, 19)]
    after = state(engine)
    for table in ("silver.fixtures", "silver.teams", "silver.venues"):
        assert after[table] == before[table]
    [kept] = query(
        engine,
        "SELECT round, venue_id FROM silver.current_fixture_revisions "
        "WHERE ft_home = 4",
    )
    assert kept["round"] == "Regular Season - 1" and kept["venue_id"] is not None
    links = query(
        engine, "SELECT external_id, method, evidence FROM metadata.entity_links"
    )
    assert {link["external_id"] for link in links} == {
        f"39:{name}" for name in NAMES.values()
    }
    assert {link["method"] for link in links} == {"calendar"}
    assert all(link["evidence"]["confirmed"] >= 2 for link in links)
    assert source.run("--apply") == 0
    assert state(engine) == after
    assert "Resultados nuevos: ninguno." in capsys.readouterr().out


def test_bronze_keeps_only_the_columns_in_use_and_the_download_time(source):
    source.refresh()
    assert source.run("--apply") == 0
    [stored_payload] = query(
        source.engine,
        "SELECT payload, observed_at FROM bronze.raw_payloads "
        "WHERE provider = 'open_matchday' AND results = 6",
    )
    assert set(stored_payload["payload"][0]) == {
        "date",
        "time",
        "home",
        "away",
        "ft_home",
        "ft_away",
        "source",
    }
    manifest = source.root / "open_matchday" / ("a" * 40) / "manifest.json"
    assert stored_payload["observed_at"].isoformat() in manifest.read_text("utf-8")


def test_a_later_commit_adds_only_what_changed(source, capsys):
    engine = source.engine
    source.refresh(league=league_rows()[:5])
    assert source.run("--apply") == 0
    first = revisions(engine)
    source.refresh(commit="b" * 40)
    assert source.run("--apply") == 0
    assert revisions(engine) == first + 1
    corrected = league_rows()
    corrected[4] = played(4, 2, 3, score=(3, 3), time="14:00")
    source.refresh(league=corrected, commit="c" * 40)
    capsys.readouterr()
    assert source.run("--apply") == 0
    assert revisions(engine) == first + 2
    assert matches(engine)[4] == ("FT", 3, 3, 14)
    assert "Correcciones propias: 1." in capsys.readouterr().out


def test_a_higher_source_keeps_its_result_and_its_cancellation(source, capsys):
    engine = source.engine
    publish(engine, "api_football", *league_calendar("CANC"), days=1)
    source.refresh()
    assert source.run("--apply") == 0
    rows = league_rows()
    rows[0] = played(0, 1, 2, score=(7, 7))
    source.refresh(league=rows, commit="b" * 40)
    capsys.readouterr()
    assert source.run("--apply") == 0
    printed = capsys.readouterr().out
    assert "Resultados nuevos: ninguno." in printed and "Discrepancias: 3." in printed
    assert [m[:3] for m in matches(engine)][0] == ("FT", 0, 0)
    assert [m[0] for m in matches(engine)][4:] == ["CANC", "CANC"]
    found = query(
        engine,
        "SELECT DISTINCT provider, field FROM metadata.source_discrepancies "
        "ORDER BY field",
    )
    assert [(d["provider"], d["field"]) for d in found] == [
        ("open_matchday", "kickoff_at"),  # the moved one, among the canceled
        ("open_matchday", "score_90"),
        ("open_matchday", "status"),
    ]


@pytest.mark.parametrize("flip", [False, True])
def test_repeated_rows_are_one_result_and_conflicting_ones_none(source, capsys, flip):
    engine = source.engine
    rows = league_rows()
    rows.append(played(4, 2, 3, day=day(5), time="14:00"))  # same score again
    rows.append(played(5, 3, 2, score=(1, 1), day=day(6)))  # another score
    source.refresh(league=rows[::-1] if flip else rows)
    before = revisions(engine)
    assert source.run("--apply") == 0
    printed = capsys.readouterr().out
    assert "Repetidas: 1." in printed
    assert "DQ_SCORE_CONFLICT: 2" in printed
    assert revisions(engine) == before + 1
    assert matches(engine)[4:] == [("FT", 4, 0, 14), ("NS", None, None, 14)]


def test_only_the_league_phase_of_a_cup_is_published(source, capsys):
    engine = source.engine
    publish_cup(engine)
    pairs = ((1, 2), (2, 1), (3, 1), (1, 3), (2, 3), (3, 2))
    cup = [played(n, *pair) for n, pair in enumerate(pairs)]
    # A repeat in another spelling: not linked, and nothing is lost.
    cup.append(played(3, "Uno United", 3, source="espn"))
    source.refresh(cup=cup)
    assert source.run("--apply") == 0
    printed = capsys.readouterr().out
    assert "League 2: 2" in printed
    assert "Eliminatorias sin publicar: 1." in printed
    assert "Uno United (League 2)" in printed
    assert "DQ_TEAM_MATCH: 1" in printed
    assert [m[0] for m in matches(engine, 2)] == ["FT"] * 6


def test_a_repeat_is_not_a_second_proof_of_a_team(source, capsys):
    """One match and its repeat must not reach the two a link needs."""
    engine = source.engine
    publish_cup(engine)
    cup = [played(n, *pair) for n, pair in enumerate(((1, 2), (2, 1)))]
    cup.append(played(2, "Solo", 1))
    cup.append(played(2, "Solo", "Uno United", source="espn"))
    source.refresh(cup=cup)
    assert source.run("--apply") == 0
    assert "Solo (League 2)" in capsys.readouterr().out
    assert not query(
        engine,
        "SELECT 1 FROM metadata.entity_links WHERE external_id = '2:Solo'",
    )


def test_the_main_source_s_spelling_is_the_one_linked(source):
    """Both spellings appear as often, and the other one sorts first."""
    engine = source.engine
    publish_cup(engine)
    pairs = ((1, 2), (2, 1), (3, 1), (1, 3), (2, 3), (3, 2))
    cup = [played(n, *pair) for n, pair in enumerate(pairs)]
    cup += [
        played(n, *("Aaa Tres" if t == 3 else t for t in pair), source="espn")
        for n, pair in enumerate(pairs)
        if 3 in pair
    ]
    source.refresh(cup=cup)
    assert source.run("--apply") == 0
    linked = query(
        engine,
        "SELECT external_id FROM metadata.entity_links "
        "WHERE external_id IN ('2:Tres FC', '2:Aaa Tres')",
    )
    assert [r["external_id"] for r in linked] == ["2:Tres FC"]
    assert [m[0] for m in matches(engine, 2)] == ["FT"] * 6


def test_pending_calendars_altered_files_and_no_download_are_refused(source, capsys):
    engine = source.engine
    assert source.run("--apply") == 1
    assert "datasets.cli refresh" in capsys.readouterr().err
    source.refresh()
    save(engine, *league_calendar("PST"), season=2026)
    before = state(engine)
    assert source.run("--apply") == 1
    assert "transformation.cli fixtures" in capsys.readouterr().err
    [commit] = (source.root / "open_matchday").iterdir()
    with (commit / f"{LEAGUE}.csv").open("ab") as stream:
        stream.write(b" ")
    assert source.run("--apply") == 1
    assert f"{LEAGUE}.csv" in capsys.readouterr().err
    assert state(engine) == before
    shutil.rmtree(commit)


def downloaded_at(source, instant):
    """As if the files had been fetched then."""
    [manifest] = (source.root / "open_matchday").glob("*/manifest.json")
    document = json.loads(manifest.read_text("utf-8"))
    for entry in document["files"]:
        entry["downloaded_at"] = instant
    manifest.write_text(json.dumps(document), encoding="utf-8")


def kickoffs(engine, league=39):  # noqa: F811
    """(status, day and hour) of each match of a competition."""
    found = query(
        engine,
        "SELECT r.status, r.kickoff_at FROM silver.current_fixture_revisions r "
        "JOIN silver.fixtures f USING (fixture_id) "
        "JOIN silver.seasons s USING (season_id) "
        "JOIN silver.league_external_ids l USING (league_id) "
        f"WHERE l.provider = 'api_football' AND l.external_id = '{league}' "
        "ORDER BY f.fixture_id",
    )
    return [(r["status"], f"{r['kickoff_at']:%m-%d %H}") for r in found]


@pytest.mark.parametrize(
    "late, expected, rejected",
    [(1, ("FT", "09-06 14"), 0), (2, ("NS", "09-06 14"), 1)],
)
def test_an_untimed_row_far_from_its_date_is_a_move_with_no_hour(
    source, capsys, late, expected, rejected
):
    rows = league_rows()
    rows[5] = played(5, 3, 2, time="", day=day(5 + late))
    source.refresh(league=rows)
    assert source.run("--apply") == 0
    assert kickoffs(source.engine)[5] == expected
    assert ("DQ_MOVED_NO_TIME: 1" in capsys.readouterr().out) == bool(rejected)


@pytest.mark.parametrize("flip", [False, True])
def test_a_repeat_with_a_time_dates_the_moved_match(source, capsys, flip):
    rows = league_rows()[:5]
    both = [
        played(5, 3, 2, time="", day=day(8)),
        played(5, 3, 2, time="20:00", day=day(9)),
    ]
    source.refresh(league=rows + (both[::-1] if flip else both))
    assert source.run("--apply") == 0
    assert kickoffs(source.engine)[5] == ("FT", "09-10 19")
    assert "DQ_MOVED" not in capsys.readouterr().out


@pytest.mark.parametrize("time", ["15:00", ""])
def test_a_score_for_a_match_not_started_is_never_a_result(source, capsys, time):
    engine = source.engine
    rows = league_rows()
    rows[5] = played(5, 3, 2, time=time)  # the day after the download
    source.refresh(league=rows)
    downloaded_at(source, "2026-09-05T14:30:00+00:00")
    assert source.run("--apply") == 0
    printed = capsys.readouterr().out
    assert "DQ_NOT_STARTED: 1" in printed
    assert [m[0] for m in kickoffs(engine)] == ["FT"] * 5 + ["NS"]
    before = state(engine)
    parser = OpenMatchdayParser()
    parser.version = "synthetic-again"
    TransformPayloads(
        PostgresRawPayloadStore(engine), PostgresResultStore(engine), (parser,)
    ).execute("open_matchday", "synthetic")
    assert revisions(engine) == before["silver.fixture_revisions"]
    assert [m[0] for m in kickoffs(engine)][5] == "NS"


def test_a_stored_kickoff_after_the_download_is_not_finished(source, capsys):
    source.refresh()  # the source says 13:00, the stored match 14:00
    downloaded_at(source, "2026-09-05T13:30:00+00:00")
    assert source.run("--apply") == 0
    assert "DQ_NOT_STARTED: 2" in capsys.readouterr().out
    assert [m[0] for m in kickoffs(source.engine)][4:] == ["NS", "NS"]


def test_a_league_match_moved_weeks_takes_the_new_kickoff(source):
    rows = league_rows()
    rows[5] = played(5, 3, 2, time="21:00", day=day(20))
    source.refresh(league=rows)
    assert source.run("--apply") == 0
    assert kickoffs(source.engine)[5] == ("FT", "09-21 20")


def test_a_cup_pair_far_from_its_date_is_not_that_match(source, capsys):
    publish_cup(source.engine)
    cup = [played(n, *pair) for n, pair in enumerate(((1, 2), (2, 1), (3, 1)))]
    cup.append(played(3, 1, 3, day=day(9)))
    cup.append(played(5, 3, 2))  # a second match to know team 3 by
    source.refresh(cup=cup)
    assert source.run("--apply") == 0
    assert "DQ_FIXTURE_MATCH: 1" in capsys.readouterr().out
    assert kickoffs(source.engine, 2)[3] == ("NS", "09-04 14")


def test_a_pair_with_no_stored_fixture_is_quarantined(engine, tmp_path, capsys):
    publish(engine, "api_football", *league_calendar()[:5])
    source = Source(engine, tmp_path)
    source.refresh()
    assert source.run("--apply") == 0
    assert "DQ_FIXTURE_MATCH: 1" in capsys.readouterr().out
    assert counts(engine)["silver.fixtures"] == 5
