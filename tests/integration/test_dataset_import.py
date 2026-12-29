"""The dataset import command end to end, and the sealing of what it loads."""

# The imported fixtures are used as parameters.
# ruff: noqa: F811

import hashlib
import io
import json
import lzma
import sys

import pytest
from sqlalchemy import text

from src.adapters.db.dataset_import import ImportReport
from src.adapters.db.eda_queries import open_results
from src.adapters.db.feature_store import read_inputs, read_labels
from src.adapters.db.gold_store import refresh_team_match_metrics
from src.adapters.db.silver_store import PostgresSilverStore
from src.analytics.cohort import COHORT, SealedSeason
from src.config.settings import Settings
from src.pipelines.datasets import cli
from tests.eleven_rows import database as footy_database
from tests.eleven_rows import match
from tests.fixture_rows import fixture_row
from tests.integration.test_quota_ledger import (
    database,  # noqa: F401  (fixture: guarded, migrated test database)
)
from tests.integration.test_silver_providers import (
    engine,  # noqa: F401
    publish,
    silver_engine,  # noqa: F401
)
from tests.integration.test_silver_store import counts, query, save

pytestmark = pytest.mark.integration

# A round robin of three teams: each pair meets at home once, on its own day.
ROUNDS = ((1, 2), (2, 1), (1, 3), (3, 1), (2, 3), (3, 2))


def day(season, number):
    return f"{season}-09-{number + 1:02d}T14:00:00"


def api_rows(season):
    return [
        fixture_row(
            season * 10 + n,
            home=home,
            away=away,
            season=season,
            kickoff=day(season, n) + "+00:00",
            fulltime=(n, 0),
        )
        for n, (home, away) in enumerate(ROUNDS)
    ]


def footy_rows(season):
    return [
        match(
            season * 10 + n,
            season=season,
            home=900 + home,
            away=900 + away,
            kickoff_utc=day(season, n) + "Z",
            home_goals=n,
            away_goals=0,
        )
        for n, (home, away) in enumerate(ROUNDS)
    ]


def build(tmp_path, *extra, teams=""):
    """Pinned synthetic files where the command expects them."""
    newcomer = match(
        1, home=901, away=904, away_name="Club 1", kickoff_utc=day(2025, 20) + "Z"
    )
    (tmp_path / "pl.db").unlink(missing_ok=True)
    built = footy_database(
        tmp_path / "pl.db", *footy_rows(2022), *footy_rows(2025), newcomer, *extra
    )
    control = [
        {
            "date": day(2025, n)[:10],
            "team1": f"Team {home}",
            "team2": f"Team {away}",
            "score": [n, 0],
        }
        for n, (home, away) in enumerate(ROUNDS)
    ]
    control[5] |= {"score": None, "status": "canceled"}
    files = {
        "eleven_footy/v1/pl.db.xz": lzma.compress(built.read_bytes()),
        "openfootball/c1/en.json": json.dumps({"matches": control}).encode(),
    }
    for name, content in files.items():
        path = tmp_path / "external" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    digests = [hashlib.sha256(c).hexdigest() for c in files.values()]
    config = tmp_path / "datasets.yaml"
    config.write_text(
        "eleven_footy: {version: v1, url: 'https://github.com/{version}/{name}', "
        f"files: {{pl.db.xz: {{sha256: {digests[0]}}}}}}}\n"
        "openfootball: {version: c1, url: 'https://github.com/{version}/{name}', "
        f"files: {{en.json: {{sha256: {digests[1]}, competition: PL}}}}}}\n"
        "leagues: {PL: 39}\n" + teams,
        encoding="utf-8",
    )
    return config, tmp_path / "external"


@pytest.fixture
def sources(tmp_path):
    return build(tmp_path)


def run(engine, sources, *args):  # noqa: F811
    settings = Settings(
        _env_file=None,
        database_url=engine.url.render_as_string(hide_password=False),
    )
    config, root = sources
    return cli.main(["import", *args], settings=settings, config=config, external=root)


def state(engine):  # noqa: F811
    extra = ("bronze.raw_payloads", "metadata.entity_links")
    found = {t: query(engine, f"SELECT count(*) AS n FROM {t}")[0] for t in extra}
    return counts(engine) | found


def test_a_dry_run_writes_nothing_and_apply_is_repeatable(engine, sources, capsys):
    publish(engine, "api_football", *api_rows(2022))
    before = state(engine)
    revisions = query(engine, "SELECT * FROM silver.fixture_revisions")
    assert run(engine, sources) == 0
    printed = capsys.readouterr().out
    assert "Simulación" in printed and "Partidos nuevos: 6." in printed
    assert "DQ_CONTROL: 1" in printed and "team: 3" in printed
    assert "Posibles duplicados: Club 1." in printed
    assert state(engine) == before
    assert run(engine, sources, "--apply") == 0
    after = state(engine)
    assert after["silver.fixtures"] == 12 and after["silver.teams"] == 4
    # A shared name is for a person to decide: two teams and one review.
    assert after["metadata.mapping_reviews"] == 1
    # The evaluated season is used for the links and left as it was.
    kept = "SELECT r.* FROM silver.fixture_revisions r WHERE r.observed_at < now() "
    assert query(engine, kept + "AND kickoff_at < '2023-01-01'") == revisions
    methods = query(
        engine, "SELECT DISTINCT entity_type, method FROM metadata.entity_links"
    )
    assert {(m["entity_type"], m["method"]) for m in methods} == {
        ("league", "configuration"),
        ("team", "calendar"),
    }
    assert run(engine, sources, "--apply") == 0
    assert state(engine) == after


def test_a_failure_halfway_leaves_nothing(engine, sources, monkeypatch):
    publish(engine, "api_football", *api_rows(2022))
    before = state(engine)
    real = PostgresSilverStore._checkpoint
    calls = []

    def explode(self, *args):
        calls.append(1)
        if len(calls) == 2:
            raise RuntimeError("synthetic")
        real(self, *args)

    monkeypatch.setattr(PostgresSilverStore, "_checkpoint", explode)
    assert run(engine, sources, "--apply") == 1
    assert len(calls) == 2 and state(engine) == before


def test_pending_calendars_and_altered_files_are_refused(engine, sources, capsys):
    save(engine, *api_rows(2022), season=2022)
    assert run(engine, sources, "--apply") == 1
    assert "transformation.cli fixtures" in capsys.readouterr().err
    with (sources[1] / "openfootball/c1/en.json").open("ab") as stream:
        stream.write(b" ")
    assert run(engine, sources, "--apply") == 1
    assert "en.json" in capsys.readouterr().err
    assert counts(engine)["silver.fixtures"] == 0


def test_no_cohort_reader_sees_the_new_seasons(engine):
    for season in (2023, 2025, 2026):
        publish(engine, "api_football", *api_rows(season))
    refresh_team_match_metrics(engine)
    with engine.connect() as connection:
        stored = read_inputs(connection)
        labels = read_labels(connection)
        results = open_results(connection)
        loaded = connection.execute(
            text("SELECT count(*) FROM gold.team_match_metrics")
        ).scalar_one()
    assert loaded == 36
    assert {r.season for r in stored.revisions} == {"2023"}
    assert {r.season for r in stored.requests} == {"2023"}
    assert {r.season for r in results} == {"2023"} and len(labels) == 6
    for season in ("2025", "2026"):
        with pytest.raises(SealedSeason):
            COHORT.require_open(season)


def test_a_console_that_cannot_spell_a_name_does_not_fail(engine, sources, monkeypatch):
    publish(engine, "api_football", *api_rows(2022))
    narrow = io.TextIOWrapper(io.BytesIO(), encoding="ascii")
    monkeypatch.setattr(sys, "stdout", narrow)
    monkeypatch.setattr(
        cli,
        "import_matches",
        lambda *args, **kwargs: ImportReport(
            {}, 0, 0, 0, 0, 0, {}, ["Žalgiris"], [], [], []
        ),
    )
    assert run(engine, sources) == 0
    narrow.flush()
    assert b"?algiris" in narrow.buffer.getvalue()


# The shape the rehearsal found: a team API-Football only has in a match of the
# current season that has not started, spelled alike or not.
def current_match():
    return fixture_row(
        777,
        home=5,
        away=1,
        season=2026,
        kickoff=day(2026, 0) + "+00:00",
        status="NS",
        goals=(None, None),
        fulltime=(None, None),
    )


def footy_current(name):
    values = {"home_name": name, "away_goals": None, "home_goals": None}
    return (
        match(
            1,
            season=2026,
            home=905,
            away=901,
            status="scheduled",
            kickoff_utc=day(2026, 0) + "Z",
            **values,
        )
        | {"match_id": 26001},
        # It also played the season before, which is published afterwards.
        match(
            25900,
            home=905,
            away=902,
            kickoff_utc=day(2025, 25) + "Z",
            home_name=name,
        ),
        # A team nobody knows visits the same opponent months later.
        match(
            26002,
            season=2026,
            home=906,
            away=901,
            status="scheduled",
            kickoff_utc="2027-03-01T14:00:00Z",
            home_goals=None,
            away_goals=None,
        ),
    )


def teams_of(engine, provider, external):  # noqa: F811
    found = query(
        engine,
        "SELECT team_id FROM silver.team_external_ids "
        f"WHERE provider = '{provider}' AND external_id = '{external}'",
    )
    return [r["team_id"] for r in found]


@pytest.mark.parametrize("api_first", [True, False])
@pytest.mark.parametrize("name", ["Club 5", "Nombre Distinto"])
def test_a_current_api_only_team_is_never_duplicated(engine, tmp_path, api_first, name):
    files = build(tmp_path, *footy_current(name))
    publish(engine, "api_football", *api_rows(2022))
    if api_first:
        publish(engine, "api_football", current_match())
    assert run(engine, files, "--apply") == 0
    if not api_first:
        publish(engine, "api_football", current_match())
    assert teams_of(engine, "api_football", 5) == teams_of(engine, "eleven_footy", 905)
    assert teams_of(engine, "eleven_footy", 906) != teams_of(
        engine, "eleven_footy", 905
    )
    # 1, 2, 3, the one in question, the 2025 newcomer and the unknown one.
    assert counts(engine)["silver.teams"] == 6
    # 6 of 2022, 5 of 2025 (one denied), the newcomer and footy_current's three.
    assert counts(engine)["silver.fixtures"] == 15
    assert counts(engine)["bronze.quarantine"] == 1  # DQ_CONTROL


def test_reviewed_pairs_link_first_and_never_contradict(engine, tmp_path, capsys):
    publish(engine, "api_football", *api_rows(2022))
    publish(engine, "api_football", fixture_row(888, home=7, away=1))
    extra = match(25901, home=907, away=901, home_name="Otra Grafia")
    pairs = "teams: {907: 7, 999: 4242}\n"
    assert run(engine, build(tmp_path, extra, teams=pairs), "--apply") == 0
    assert teams_of(engine, "eleven_footy", 907) == teams_of(engine, "api_football", 7)
    [made] = query(
        engine,
        "SELECT method, evidence FROM metadata.entity_links "
        "WHERE entity_type = 'team' AND external_id = '907'",
    )
    assert made["method"] == "configuration"
    assert made["evidence"] == {"api_football_id": 7}
    printed = capsys.readouterr().out
    assert "Parejas sin aplicar: 999: 4242." in printed
    before = state(engine)
    for wrong in ("teams: {907: 2}\n", "teams: {950: 7}\n"):
        assert run(engine, build(tmp_path, extra, teams=wrong), "--apply") == 1
        assert "contradice" in capsys.readouterr().err
    assert state(engine) == before


def test_a_calendar_that_arrives_while_reading_stops_the_import(
    engine, sources, monkeypatch, capsys
):
    publish(engine, "api_football", *api_rows(2022))
    real = cli._read

    def read(*args):
        save(engine, *api_rows(2023), season=2023)
        return real(*args)

    monkeypatch.setattr(cli, "_read", read)
    before = counts(engine)
    assert run(engine, sources, "--apply") == 1
    assert "transformation.cli fixtures" in capsys.readouterr().err
    assert counts(engine) == before
