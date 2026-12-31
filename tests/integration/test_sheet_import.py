"""The import-players command end to end. Synthetic files and names."""

# The imported fixtures are used as parameters.
# ruff: noqa: F811

import hashlib
import lzma
import re
from datetime import UTC, datetime

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text

from src.adapters.db.league_queries import PostgresLeagueQueries
from src.adapters.db.match_queries import PostgresMatchQueries
from src.adapters.db.player_queries import PostgresPlayerQueries
from src.adapters.db.raw_payload_store import PostgresRawPayloadStore
from src.adapters.db.silver_snapshot_store import PostgresSnapshotStore
from src.adapters.providers.api_football import LINEUPS_ENDPOINT, PLAYERS_ENDPOINT
from src.adapters.providers.api_football_details import (
    ApiFootballLineupParser,
    ApiFootballPlayerParser,
)
from src.application.ports import PayloadSource, RawPayload, RunState
from src.application.queries.common import utc_now
from src.application.queries.leagues import CoverageFilters
from src.application.queries.players import ListPlayers
from src.application.queries.teams import MetricFilters
from src.application.transform import TransformPayloads
from src.config.settings import ROOT, Settings
from src.pipelines.datasets import cli
from tests.detail_rows import player_stats, team_players
from tests.eleven_rows import line, match, players_database, sheet_tables
from tests.fixture_rows import fixture_row
from tests.integration.test_dataset_import import api_rows, build, day, footy_rows
from tests.integration.test_quota_ledger import (
    database,  # noqa: F401  (fixture: guarded, migrated test database)
)
from tests.integration.test_silver_providers import (
    engine,  # noqa: F401
    publish,
    silver_engine,  # noqa: F401
)
from tests.integration.test_silver_store import query
from tests.matchday_rows import (
    FOLDERS,
    PLAYER_COLUMNS,
    appearance,
    config_text,
    csv_bytes,
    server,
)

pytestmark = pytest.mark.integration

PLAYERS = [
    (100, "Ada Uno", "A. Uno"),
    (101, "Bea Dos", "B. Dos"),
    (102, "Bo Dos", "B. Dos"),
    (104, "Carl Own", "C. Own"),
    (105, "Twin Both", "T. Both"),
    (106, "Caio Tres", "C. Tres"),
]
LINES = [
    # 2022, only to link the stored players.
    line(20221, 902, 100),
    line(20221, 901, 101),
    line(20221, 901, 102),
    # Club 1 - Club 2, 0-0; 103 was merged into 100.
    line(20250, 901, 101),
    line(20250, 901, 102),
    line(20250, 902, 103, shirt=9),
    # Club 1 - Club 3, 2-0.
    line(20252, 901, 101, goals=1),
    line(20252, 901, 102, started=0, position="SUB"),
    line(20252, 903, 104, own_goals=1, fouls_committed=1),
    # A player on both teams, and a match the control denies.
    line(20253, 901, 105),
    line(20253, 903, 105),
    line(20255, 903, 105),
    line(20255, 902, 100),
    # Club 1 - Club 3 of 2026, 2-0.
    line(20262, 901, 101, goals=2),
    line(20262, 903, 106, shots=1),
]


def appeared(number, home, away, side, key, name, **values):
    return appearance(home, away, day(2026, number)[:10], side, key, name, **values)


# Club 1 - Club 3 (11footy has it), Club 3 - Club 1 3-0 and Club 2 - Club 3 4-0.
MATCHDAY = [
    appeared(2, "Club 1", "Club 3", "H", 501, "Bea Dos", goals=9),
    appeared(3, "Club Tres", "Club 1", "A", 501, "Beá Dos"),
    appeared(
        3, "Club Tres", "Club 1", "H", 502, "Dan New", goals=3, position="G", saves=2
    ),
    appeared(3, "Club Tres", "Club 1", "H", 504, "Caio Tres"),
    appeared(3, "Club Tres", "Club 1", "H", 505, "Caio Tres"),
    appeared(4, "Club 2", "Club 3", "H", 503, "Ada Uno", goals=1),
    appeared(4, "Club 2", "Club 3", "A", 502, "Dan New"),
    appeared(5, "Club Nine", "Club 3", "H", 506, "Eva Cinco"),
]


def api_lineups(engine, fixture, *teams):
    """teams: (team, (player id, name), ...), as API-Football would send them."""
    response = [
        {
            "team": {"id": team, "name": f"Club {team}"},
            "formation": "4-4-2",
            "startXI": [
                {"player": {"id": i, "name": name, "number": 7, "pos": "M"}}
                for i, name in people
            ],
            "substitutes": [],
        }
        for team, *people in teams
    ]
    api_detail(engine, LINEUPS_ENDPOINT, ApiFootballLineupParser(), fixture, response)


def api_statistics(engine, fixture, *teams):
    """teams: (team, player id, ...)."""
    response = [
        team_players(team, *(player_stats(i) for i in ids)) for team, *ids in teams
    ]
    api_detail(engine, PLAYERS_ENDPOINT, ApiFootballPlayerParser(), fixture, response)


def api_detail(engine, endpoint, parser, fixture, response):
    raw = PostgresRawPayloadStore(engine)
    run_id = raw.start_run("api_football", "test")
    raw.save(
        run_id,
        RawPayload(
            "api_football",
            endpoint,
            {"fixture": fixture},
            datetime.now(UTC),
            PayloadSource.API,
            len(response),
            response,
        ),
    )
    TransformPayloads(raw, PostgresSnapshotStore(engine), (parser,)).execute(
        "api_football", "test"
    )
    raw.finish_run(run_id, RunState.SUCCEEDED, 0, 0)


class Source:
    def __init__(self, engine, tmp_path):
        self.engine = engine
        self.tmp_path = tmp_path
        # A 2023 match of a club nothing links to a stored team.
        stranger = match(
            20230, season=2023, home=901, away=909, home_goals=0, away_goals=0
        )
        self.config, self.root = build(tmp_path, *footy_rows(2026), stranger)
        self.document = self.config.read_text("utf-8")
        self.matches = (tmp_path / "pl.db").read_bytes()
        self.settings = Settings(
            _env_file=None,
            database_url=engine.url.render_as_string(hide_password=False),
        )
        self.release("v1", LINES)

    def release(self, version, lines):
        """Publishes and pins these sheets as a release of the source."""
        work = self.tmp_path / f"build-{version}"
        work.mkdir()
        built = work / "pl.db"
        built.write_bytes(self.matches)
        sheet_tables(built, lines, formations=[(20252, 901, "4-4-2")])
        players = players_database(work / "players.db", PLAYERS, [(103, 100)])
        directory = self.root / "eleven_footy" / version
        directory.mkdir(exist_ok=True)
        digests = {}
        for name, path in (("pl.db.xz", built), ("players.db.xz", players)):
            content = lzma.compress(path.read_bytes())
            (directory / name).write_bytes(content)
            digests[name] = hashlib.sha256(content).hexdigest()
        document = re.sub(
            r"pl\.db\.xz: \{sha256: \w+\}\}",
            f"pl.db.xz: {{sha256: {digests['pl.db.xz']}}}}}, players: "
            f"{{name: players.db.xz, sha256: {digests['players.db.xz']}}}",
            self.document.replace("version: v1", f"version: {version}"),
        )
        self.config.write_text(document, encoding="utf-8")

    def matchday(self, commit="a" * 40, rows=MATCHDAY, download=True):
        """Links the team names, as import-results does, and downloads the files."""
        with self.engine.begin() as connection:
            for number in (1, 2, 3):
                connection.execute(
                    text(
                        "INSERT INTO silver.team_external_ids "
                        "SELECT 'open_matchday', :external, team_id "
                        "FROM silver.team_external_ids WHERE provider = "
                        "'api_football' AND external_id = :api "
                        "ON CONFLICT DO NOTHING"
                    ),
                    {"external": f"39:Club {number}", "api": str(number)},
                )
        document = self.config.read_text("utf-8").split("open_matchday:")[0]
        daily = config_text(players=True, aliases="{39: {Club Tres: Club 3}}")
        self.config.write_text(document + daily, encoding="utf-8")
        if not download:
            return
        files = {folder: csv_bytes([]) for folder in FOLDERS}
        for folder in FOLDERS:
            played = rows if "ENG" in folder else []
            files[f"{folder}/players"] = csv_bytes(played, PLAYER_COLUMNS)
        transport = server(files, commit)
        paths = {"config": self.config, "external": self.root}
        assert cli.main(["refresh"], transport=transport, **paths) == 0

    def run(self, *args):
        return cli.main(
            list(args),
            settings=self.settings,
            config=self.config,
            external=self.root,
        )


@pytest.fixture
def source(engine, tmp_path):
    # The other modules leave players behind.
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE silver.players RESTART IDENTITY CASCADE"))
    for season in (2022, 2026):  # a payload holds one season
        publish(engine, "api_football", *api_rows(season))
    source = Source(engine, tmp_path)
    assert source.run("import", "--apply") == 0
    api_lineups(engine, 20221, (2, (10, "A. Uno")), (1, (20, "B. Dos")))
    return source


def player(engine, external, provider="eleven_footy"):
    found = query(
        engine,
        "SELECT player_id FROM silver.player_external_ids "
        f"WHERE provider = '{provider}' AND external_id = '{external}'",
    )
    return found[0]["player_id"] if found else None


def statistics(engine, fixture, code="goals.total"):
    """(provider, player id) to value, of the preferred detail of a match."""
    found = query(
        engine,
        "SELECT s.provider, s.player_id, s.value "
        "FROM silver.preferred_player_statistics s "
        "JOIN silver.fixture_external_ids x USING (fixture_id) "
        f"WHERE x.provider = 'api_football' AND x.external_id = '{fixture}' "
        f"AND s.stat_code = '{code}'",
    )
    if not found:  # imported matches have no API-Football id
        found = query(
            engine,
            "SELECT s.provider, s.player_id, s.value "
            "FROM silver.preferred_player_statistics s "
            "JOIN silver.fixture_external_ids x USING (fixture_id) "
            f"WHERE x.provider = 'eleven_footy' AND x.external_id = '{fixture}' "
            f"AND s.stat_code = '{code}'",
        )
    return {(r["provider"], r["player_id"]): r["value"] for r in found}


def report(printed, season):
    """The line of a season in the command's report."""
    [found] = [row for row in printed.splitlines() if f" {season}: " in row]
    return found


def open_quarantine(engine, fixture):
    found = query(
        engine,
        "SELECT q.rule_id FROM bronze.quarantine q "
        "JOIN bronze.raw_payloads p USING (payload_id) "
        "WHERE q.resolved_at IS NULL AND p.endpoint = 'sheets' "
        f"AND p.canonical_params->>'fixture' = '{fixture}'",
    )
    return [r["rule_id"] for r in found]


TABLES = (
    "bronze.raw_payloads",
    "bronze.raw_observations",
    "bronze.quarantine",
    "metadata.ingestion_runs",
    "metadata.entity_links",
    "metadata.mapping_reviews",
    "metadata.coverage",
    "silver.players",
    "silver.player_names",
    "silver.player_external_ids",
    "silver.snapshots",
    "silver.fixture_lineups",
    "silver.player_statistics",
)


def state(engine):
    return {
        t: query(
            engine,
            f"SELECT count(*) AS n, md5(string_agg(x::text, '' ORDER BY x::text)) "
            f"AS h FROM {t} x",
        )[0]
        for t in TABLES
    }


def test_a_dry_run_writes_nothing_and_apply_is_repeatable(source, capsys):
    engine = source.engine
    before = state(engine)
    assert source.run("import-players") == 0
    printed = capsys.readouterr().out
    assert "Simulación" in printed and state(engine) == before

    assert source.run("import-players", "--apply") == 0
    applied = capsys.readouterr().out
    assert applied.splitlines() == printed.splitlines()[1:]
    for rule in ("DQ_BOTH_TEAMS: 1", "DQ_FIXTURE_MATCH: 1"):
        assert rule in applied
    after = state(engine)

    assert source.run("import-players", "--apply") == 0
    assert state(engine) == after


def test_players_are_linked_created_or_left_for_review(source):
    engine = source.engine
    [stored] = query(
        engine,
        "SELECT player_id FROM silver.player_external_ids "
        "WHERE provider = 'api_football' AND external_id = '10'",
    )
    ada = stored["player_id"]
    assert source.run("import-players", "--apply") == 0

    assert player(engine, 100) == ada and player(engine, 103) is None
    names = query(
        engine, f"SELECT name FROM silver.player_names WHERE player_id = {ada}"
    )
    assert {n["name"] for n in names} == {"A. Uno", "Ada Uno"}
    [link] = query(
        engine,
        "SELECT method, evidence FROM metadata.entity_links "
        "WHERE entity_type = 'player' AND provider = 'eleven_footy'",
    )
    assert link["method"] == "initial_surname"
    reviews = query(
        engine,
        "SELECT first_id, second_id FROM metadata.mapping_reviews "
        "WHERE entity_type = 'player'",
    )
    [doubted] = query(
        engine,
        "SELECT player_id FROM silver.player_external_ids "
        "WHERE provider = 'api_football' AND external_id = '20'",
    )
    assert {(r["first_id"], r["second_id"]) for r in reviews} == {
        (doubted["player_id"], player(engine, 101)),
        (doubted["player_id"], player(engine, 102)),
    }


def test_zeros_nobody_collected_are_not_stored(source, capsys):
    engine = source.engine
    assert source.run("import-players", "--apply") == 0
    printed = capsys.readouterr().out
    # 2-0 on the sheet of 20252 against one goal and one own goal.
    for season in (2025, 2026):
        assert "goles que no cuadran: 0;" in report(printed, season)
    bea, caio = player(engine, 101), player(engine, 106)
    assert ("eleven_footy", bea) not in statistics(engine, 20262, "shots.total")
    assert statistics(engine, 20262)["eleven_footy", bea] == 2
    assert statistics(engine, 20262, "shots.total")["eleven_footy", caio] == 1
    codes = query(engine, "SELECT DISTINCT stat_code FROM silver.player_statistics")
    assert "shots.faced" not in {r["stat_code"] for r in codes}


def test_a_new_release_settles_what_the_previous_one_left(source, capsys):
    engine = source.engine
    assert source.run("import-players", "--apply") == 0
    assert open_quarantine(engine, 20253) == ["DQ_BOTH_TEAMS"]
    assert open_quarantine(engine, 20255) == ["DQ_FIXTURE_MATCH"]
    capsys.readouterr()

    # 20253 is corrected, 20255 is not, and 20250 gives a goal to a 0-0.
    lines = [row for row in LINES if row["match_id"] not in (20250, 20253)]
    lines += [
        line(20253, 901, 105),
        line(20253, 903, 104, goals=3),
        line(20250, 901, 101, goals=1),
        line(20250, 902, 103),
    ]
    source.release("v2", lines)
    assert source.run("import-players", "--apply") == 0
    printed = capsys.readouterr().out
    assert "goles que no cuadran: 1;" in report(printed, 2025)
    assert "goles que no cuadran: 0;" in report(printed, 2026)
    assert open_quarantine(engine, 20253) == []
    assert open_quarantine(engine, 20255) == ["DQ_FIXTURE_MATCH"]
    after = state(engine)
    assert source.run("import-players", "--apply") == 0
    assert state(engine) == after


def test_an_abbreviated_player_is_shown_with_the_full_name(source):
    engine = source.engine
    assert source.run("import-players", "--apply") == 0
    ada = player(engine, 100)
    shown = f"SELECT name FROM silver.players WHERE player_id = {ada}"
    assert query(engine, shown)[0]["name"] == "Ada Uno"
    # The main provider seeing them again does not bring the initial back.
    api_lineups(engine, 20221, (2, (10, "A. Uno")), (1, (21, "C. Dos")))
    assert query(engine, shown)[0]["name"] == "Ada Uno"
    for search in ("ada uno", "a. uno"):
        rows, _ = PostgresPlayerQueries(engine).list_players(search, None, 5)
        assert [r.id for r in rows] == [ada]

    assert source.run("unlink-player", "--player-id", str(ada), "--apply") == 0
    assert query(engine, shown)[0]["name"] == "A. Uno"
    names = f"SELECT name FROM silver.player_names WHERE player_id = {ada}"
    assert {r["name"] for r in query(engine, names)} == {"A. Uno"}


def test_each_match_reads_the_detail_of_one_provider(source):
    engine = source.engine
    assert source.run("import-players", "--apply") == 0
    bea, own = player(engine, 101), player(engine, 104)

    assert statistics(engine, 20252)["eleven_footy", bea] == 1
    assert statistics(engine, 20252, "goals.own")["eleven_footy", own] == 1
    # The unused substitute is on the sheet and has no statistics.
    assert ("eleven_footy", player(engine, 102)) not in statistics(engine, 20252)
    assert {p for p, _ in statistics(engine, 20262)} == {"eleven_footy"}
    queries = PostgresMatchQueries(engine)
    found = queries.player_matches(bea, MetricFilters(None, None, None))
    assert "eleven_footy" in found.scope.sources
    assert found.fixtures_collected == 4
    players = ListPlayers(PostgresPlayerQueries(engine), utc_now)
    rows = players.execute("bea dos", None, 5).items
    assert [(r.id, r.statistics_matches) for r in rows] == [(bea, 4)]
    # A sheet of the main provider without statistics hides nothing.
    api_lineups(engine, 20262, (1, (20, "B. Dos")), (3, (30, "Z. Otro")))
    assert statistics(engine, 20262)["eleven_footy", bea] == 2
    found = queries.player_matches(bea, MetricFilters(None, None, None))
    assert found.fixtures_collected == 4
    assert len({r.fixture_id for r in found.rows}) == 4
    # Without statistics of anyone, the main provider's sheet is the one read.
    api_lineups(engine, 20220, (1, (10, "A. Uno")), (2, (21, "C. Dos")))
    shown = query(
        engine,
        "SELECT DISTINCT l.provider FROM silver.preferred_fixture_lineups l "
        "JOIN silver.fixture_external_ids x USING (fixture_id) "
        "WHERE x.external_id = '20220'",
    )
    assert [r["provider"] for r in shown] == ["api_football"]


def test_a_link_can_be_undone_and_stays_undone(source):
    engine = source.engine
    assert source.run("import-players", "--apply") == 0
    ada = player(engine, 100)

    def imported(player_id):
        return [
            query(
                engine,
                f"SELECT count(*) AS n FROM silver.{table} r "
                "JOIN silver.snapshots s USING (snapshot_id) "
                f"WHERE player_id = {player_id} AND s.provider = 'eleven_footy'",
            )[0]["n"]
            for table in ("fixture_lineups", "player_statistics")
        ]

    held = imported(ada)
    assert all(held)

    assert source.run("unlink-player", "--player-id", str(ada)) == 0
    assert player(engine, 100) == ada
    assert source.run("unlink-player", "--player-id", str(ada), "--apply") == 0

    other = player(engine, 100)
    assert other != ada
    assert imported(ada) == [0, 0] and imported(other) == held
    [name] = query(engine, f"SELECT name FROM silver.players WHERE player_id={other}")
    assert name["name"] == "Ada Uno"
    after = state(engine)
    assert source.run("import-players", "--apply") == 0
    assert state(engine) == after


def test_open_matchday_fills_only_the_matches_without_detail(source, capsys):
    engine = source.engine
    source.matchday()
    capsys.readouterr()
    before = state(engine)
    assert source.run("import-players") == 0
    printed = capsys.readouterr().out
    assert state(engine) == before
    assert source.run("import-players", "--apply") == 0
    assert capsys.readouterr().out.splitlines() == printed.splitlines()[1:]

    [line_] = [row for row in printed.splitlines() if "(Open Matchday;" in row]
    assert "1 de otra fuente): 2 partidos" in line_
    assert "goles que no cuadran: 1; cuarentena: DQ_TEAM: 1." in line_
    assert "sin vincular: 39:Club Nine." in printed
    bea, caio = player(engine, 101), player(engine, 106)
    om = {key: player(engine, key, "open_matchday") for key in range(501, 507)}
    assert om[501] == bea and om[506] is None
    # Two claims on one name, and a namesake of another season, stay apart.
    ada = player(engine, 100)
    assert caio not in (om[504], om[505]) and om[503] != ada
    reviews = query(engine, "SELECT first_id, second_id FROM metadata.mapping_reviews")
    found = {frozenset((r["first_id"], r["second_id"])) for r in reviews}
    assert {
        frozenset((om[504], caio)),
        frozenset((om[505], caio)),
        frozenset((om[503], ada)),
    } <= found

    assert {p for p, _ in statistics(engine, 20262)} == {"eleven_footy"}
    assert statistics(engine, 20263)["open_matchday", om[502]] == 3
    assert statistics(engine, 20263, "goals.saves") == {("open_matchday", om[502]): 2}
    [covered], _ = PostgresLeagueQueries(engine).list_coverage(
        CoverageFilters(None, "2026"), None, 5
    )
    assert covered.coverage["players"].covered == 3

    # A new commit with the same rows changes nothing.
    after = state(engine)
    source.matchday(commit="b" * 40)
    assert source.run("import-players", "--apply") == 0
    assert state(engine) == after

    # Bea is 11footy's: only Open Matchday's id leaves, and stays apart.
    assert source.run("unlink-player", "--player-id", str(bea), "--apply") == 0
    other = player(engine, 501, "open_matchday")
    assert other != bea and player(engine, 101) == bea
    assert statistics(engine, 20263)["open_matchday", other] == 0
    undone = state(engine)
    assert source.run("import-players", "--apply") == 0
    assert state(engine) == undone

    # 11footy arriving later for a match is the one read.
    source.release("v2", [*LINES, line(20263, 903, 106), line(20263, 901, 101)])
    assert source.run("import-players", "--apply") == 0
    assert {p for p, _ in statistics(engine, 20263, "goals.total")} == {"eleven_footy"}


def test_eleven_footy_does_not_wait_for_an_open_matchday_download(source, capsys):
    source.matchday(download=False)
    capsys.readouterr()
    assert source.run("import-players", "--apply") == 0
    printed = capsys.readouterr().out
    assert "Open Matchday no se importa: no hay una descarga completa" in printed
    assert player(source.engine, 101)

    # What was downloaded and then altered is not skipped in silence.
    source.matchday()
    [altered] = (source.root / "open_matchday").glob("*/ENG*_players.csv")
    altered.write_bytes(b"altered")
    before = state(source.engine)
    assert source.run("import-players", "--apply") == 1
    assert state(source.engine) == before


def test_a_refused_match_is_settled_when_eleven_footy_covers_it(source):
    engine = source.engine
    one_side = appeared(1, "Club 2", "Club 1", "H", 507, "Fay Seis")
    source.matchday(rows=[*MATCHDAY, one_side])
    assert source.run("import-players", "--apply") == 0
    refused = f"39:{day(2026, 1)[:10]}:Club 2:Club 1"
    assert open_quarantine(engine, refused) == ["DQ_TEAM"]

    source.release("v2", [*LINES, line(20261, 902, 100), line(20261, 901, 101)])
    source.matchday(commit="b" * 40, rows=[*MATCHDAY, one_side])
    assert source.run("import-players", "--apply") == 0
    assert open_quarantine(engine, refused) == []


def test_undoing_a_link_moves_both_lower_sources(source):
    engine = source.engine
    source.release("v2", [*LINES, line(20260, 902, 100), line(20260, 901, 101)])
    source.matchday()
    assert source.run("import-players", "--apply") == 0
    ada = player(engine, 100)
    assert player(engine, 503, "open_matchday") == ada
    assert player(engine, 10, "api_football") == ada

    assert source.run("unlink-player", "--player-id", str(ada), "--apply") == 0
    other = player(engine, 100)
    assert other != ada and player(engine, 503, "open_matchday") == other
    assert player(engine, 10, "api_football") == ada
    assert statistics(engine, 20264)["open_matchday", other] == 1
    assert ("eleven_footy", other) in statistics(engine, 20260)
    after = state(engine)
    assert source.run("import-players", "--apply") == 0
    assert state(engine) == after


def test_the_views_are_not_dropped_while_there_is_imported_detail(source, database):
    assert source.run("import-players", "--apply") == 0
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["database_url"] = source.settings.database_url
    with pytest.raises(RuntimeError, match="imported detail"):
        command.downgrade(config, "0016")


def test_the_evaluated_seasons_only_gain_an_id_and_their_sheets(source, capsys):
    engine = source.engine
    api_statistics(engine, 20223, (3, 30), (1, 20))
    # A later result of the main provider that the sheet of 20224 contradicts.
    changed = fixture_row(
        20224,
        home=2,
        away=3,
        season=2022,
        kickoff=day(2022, 4) + "+00:00",
        fulltime=(9, 0),
    )
    publish(engine, "api_football", changed, days=1)
    source.release(
        "v2",
        [
            *LINES,
            line(20223, 903, 106),
            line(20223, 901, 101),
            line(20224, 902, 100),
            line(20224, 903, 106),
            line(20230, 901, 101),
            line(20230, 909, 106),
        ],
    )
    kept = (
        "silver.fixtures",
        "silver.fixture_revisions",
        "silver.teams",
        "silver.team_names",
        "silver.team_external_ids",
    )

    def untouched():
        return [query(engine, f"SELECT * FROM {t} x ORDER BY x::text") for t in kept]

    before, ids = untouched(), state(engine)
    assert source.run("import-players") == 0
    assert state(engine) == ids
    capsys.readouterr()
    assert source.run("import-players", "--apply") == 0
    printed = capsys.readouterr().out

    assert untouched() == before
    assert "Partidos vinculados: 2." in printed
    assert "2022 (1 de otra fuente): 1 partidos" in printed
    linked = query(
        engine,
        "SELECT x.external_id, l.method FROM silver.fixture_external_ids x "
        "JOIN metadata.entity_links l ON l.provider = x.provider "
        "AND l.entity_type = 'fixture' AND l.external_id = x.external_id "
        "AND l.entity_id = x.fixture_id "
        "WHERE x.external_id LIKE '202_' || '_' AND x.external_id < '2025' "
        "AND x.provider = 'eleven_footy' ORDER BY 1",
    )
    assert [(r["external_id"], r["method"]) for r in linked] == [
        ("20221", "season_and_teams"),
        ("20223", "season_and_teams"),
    ]
    assert {p for p, _ in statistics(engine, 20221)} == {"eleven_footy"}
    # The main provider's players keep the match, and no second sheet is stored.
    read = statistics(engine, 20223, "games.minutes")
    assert {p for p, _ in read} == {"api_football"}
    assert open_quarantine(engine, 20223) == []
    assert open_quarantine(engine, 20224) == ["DQ_SCORE"]
    assert open_quarantine(engine, 20230) == ["DQ_TEAM"]
    after = state(engine)
    assert source.run("import-players", "--apply") == 0
    assert state(engine) == after


def test_a_reviewed_pair_gives_a_team_its_id(source):
    engine = source.engine
    stored = fixture_row(
        20230,
        home=1,
        away=9,
        season=2023,
        kickoff="2023-08-17T14:00:00+00:00",
        fulltime=(0, 0),
    )
    publish(engine, "api_football", stored)
    source.release("v2", [*LINES, line(20230, 901, 101), line(20230, 909, 106)])
    assert source.run("import-players", "--apply") == 0
    assert open_quarantine(engine, 20230) == ["DQ_TEAM"]
    teams = query(engine, "SELECT * FROM silver.teams ORDER BY team_id")

    with source.config.open("a", encoding="utf-8") as config:
        config.write("teams: {909: 9}\n")
    assert source.run("import-players", "--apply") == 0

    assert open_quarantine(engine, 20230) == []
    assert {p for p, _ in statistics(engine, 20230)} == {"eleven_footy"}
    assert query(engine, "SELECT * FROM silver.teams ORDER BY team_id") == teams
    after = state(engine)
    assert source.run("import-players", "--apply") == 0
    assert state(engine) == after


def test_a_covered_match_whose_sheet_disagrees_says_why_it_has_no_id(source):
    engine = source.engine
    api_statistics(engine, 20224, (2, 20), (3, 30))
    changed = fixture_row(
        20224,
        home=2,
        away=3,
        season=2022,
        kickoff=day(2022, 4) + "+00:00",
        fulltime=(9, 0),
    )
    publish(engine, "api_football", changed, days=1)
    source.release("v2", [*LINES, line(20224, 902, 100), line(20224, 903, 106)])

    assert source.run("import-players", "--apply") == 0

    assert open_quarantine(engine, 20224) == ["DQ_SCORE"]
    read = statistics(engine, 20224, "games.minutes")
    assert {p for p, _ in read} == {"api_football"}
    after = state(engine)
    assert source.run("import-players", "--apply") == 0
    assert state(engine) == after
