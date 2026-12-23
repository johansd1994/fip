"""Bronze to silver on football_test. All data is synthetic."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier

import pytest
from alembic import command
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from src.adapters.db.raw_payload_store import PostgresRawPayloadStore
from src.adapters.db.silver_store import PostgresSilverStore
from src.adapters.providers.api_football_fixtures import ApiFootballFixtureParser
from src.application.ports import PayloadSource, RawPayload
from src.application.transform import TransformPayloads
from src.config.settings import Settings
from src.pipelines.transformation import cli
from tests.database_name import require_test_database
from tests.fixture_rows import fixture_row
from tests.integration.test_quota_ledger import (
    database,  # noqa: F401  (fixture: guarded, migrated football_test)
)

pytestmark = pytest.mark.integration

NOW = datetime(2026, 1, 10, 12, 0, tzinfo=UTC)
SILVER = (
    "silver.leagues",
    "silver.seasons",
    "silver.teams",
    "silver.team_names",
    "silver.venues",
    "silver.fixtures",
    "silver.fixture_revisions",
    "silver.fixture_observations",
    "silver.league_external_ids",
    "silver.team_external_ids",
    "silver.venue_external_ids",
    "silver.fixture_external_ids",
)
CLEAN = (
    f"TRUNCATE {', '.join(SILVER)}, metadata.payload_transforms, "
    "metadata.mapping_reviews, metadata.data_quality_results, bronze.quarantine, "
    "bronze.raw_payloads, metadata.ingestion_runs RESTART IDENTITY CASCADE"
)


@pytest.fixture
def engine(database):  # noqa: F811
    engine = database[0]
    require_test_database(engine.url.database)

    def clean():
        with engine.begin() as connection:
            connection.execute(text(CLEAN))

    clean()
    yield engine
    clean()


def query(engine, statement):
    with engine.connect() as connection:
        return connection.execute(text(statement)).mappings().all()


def counts(engine):
    tables = (*SILVER, "bronze.quarantine", "metadata.mapping_reviews")
    return {t: query(engine, f"SELECT count(*) AS n FROM {t}")[0]["n"] for t in tables}


def save(engine, *rows, days=0, results=None, season=2024, stored=True):
    store = PostgresRawPayloadStore(engine)
    run_id = store.start_run("api_football", "synthetic")
    assert stored is store.save(
        run_id,
        RawPayload(
            "api_football",
            "fixtures",
            {"league": 39, "season": season},
            NOW + timedelta(days=days),
            PayloadSource.API,
            len(rows) if results is None else results,
            list(rows),
        ),
    )


def transform(engine):
    use_case = TransformPayloads(
        PostgresRawPayloadStore(engine),
        PostgresSilverStore(engine),
        (ApiFootballFixtureParser(),),
    )
    return use_case.execute("api_football", "transform fixtures")


CURRENT = "SELECT * FROM silver.current_fixture_revisions"


def test_replay_changes_no_count(engine):
    save(engine, fixture_row(), fixture_row(1001, home=3, away=4, venue_id=None))
    first = transform(engine)
    before = counts(engine)
    second = transform(engine)
    assert (first.payloads, first.created, first.added) == (1, 2, 2)
    assert (second.payloads, second.added) == (0, 0)
    assert counts(engine) == before
    assert before["silver.fixtures"] == 2 and before["silver.teams"] == 4
    assert before["silver.venues"] == 1
    # A new observation of the same content adds no revision either.
    save(
        engine, fixture_row(1001, home=3, away=4, venue_id=None), fixture_row(), days=1
    )
    third = transform(engine)
    assert (third.payloads, third.added) == (1, 0)
    # Only the lineage grows: the new observation is recorded.
    observed = {"silver.fixture_observations": 4}
    assert counts(engine) == before | observed


def test_a_parser_version_change_reprocesses_without_duplicates(engine):
    save(engine, fixture_row())
    transform(engine)
    parser = ApiFootballFixtureParser()
    parser.version = "synthetic-next"
    report = TransformPayloads(
        PostgresRawPayloadStore(engine), PostgresSilverStore(engine), (parser,)
    ).execute("api_football", "synthetic")
    assert (report.payloads, report.added) == (1, 0)


def test_a_correction_adds_revision_two_and_keeps_revision_one(engine):
    save(engine, fixture_row(fulltime=(2, 1)))
    save(engine, fixture_row(fulltime=(2, 2)), days=1)
    report = transform(engine)
    assert (report.created, report.added) == (1, 2)
    revisions = query(
        engine, "SELECT * FROM silver.fixture_revisions ORDER BY revision_no"
    )
    assert [(r["revision_no"], r["ft_away"]) for r in revisions] == [(1, 1), (2, 2)]
    assert [r["available_at"] for r in revisions] == [NOW, NOW + timedelta(days=1)]
    assert [r["observed_at"] for r in revisions] == [
        r["available_at"] for r in revisions
    ]


def test_an_older_payload_processed_later_is_not_current(engine):
    save(engine, fixture_row(fulltime=(3, 0), home_name="New Name"), days=5)
    transform(engine)
    save(engine, fixture_row(fulltime=(1, 0)))
    assert transform(engine).added == 1
    [current] = query(engine, CURRENT)
    assert current["ft_home"] == 3 and current["revision_no"] == 1


def test_a_late_payload_does_not_override_a_later_repeat_of_old_content(engine):
    save(engine, fixture_row(fulltime=(1, 0)))
    save(
        engine, fixture_row(fulltime=(1, 0)), fixture_row(1001, home=3, away=4), days=2
    )
    transform(engine)
    save(engine, fixture_row(fulltime=(9, 0)), days=1)
    assert transform(engine).added == 2
    [current] = query(
        engine,
        "SELECT r.* FROM silver.current_fixture_revisions r "
        "JOIN silver.fixture_external_ids x USING (fixture_id) "
        "WHERE x.external_id = '1000'",
    )
    assert current["ft_home"] == 1
    assert current["observed_at"] == NOW + timedelta(days=2)
    history = query(
        engine,
        "SELECT ft_home FROM silver.fixture_revisions WHERE fixture_id = "
        f"{current['fixture_id']} ORDER BY observed_at",
    )
    assert [r["ft_home"] for r in history] == [1, 9, 1]


def test_same_name_with_two_ids_stays_separate_and_is_reviewed_once(engine):
    save(engine, fixture_row(home_name="Atlético Ejemplo", away_name="Other"))
    save(
        engine,
        fixture_row(1001, home=3, away=2, home_name="atletico ejemplo"),
        days=1,
    )
    save(
        engine,
        fixture_row(1002, home=3, away=1, away_name="ATLETICO EJEMPLO"),
        days=2,
    )
    report = transform(engine)
    assert counts(engine)["silver.teams"] == 3
    [review] = query(engine, "SELECT * FROM metadata.mapping_reviews")
    assert review["entity_type"] == "team"
    assert review["normalized_name"] == "atletico ejemplo"
    assert report.mapping_reviews == 1 and report.quarantined == 0


def test_one_id_with_two_names_is_one_team_and_the_latest_match_names_it(engine):
    save(
        engine,
        fixture_row(home_name="Later FC", kickoff="2024-09-01T12:00:00+00:00"),
        fixture_row(1001, home_name="Earlier FC"),
    )
    transform(engine)
    assert counts(engine)["silver.teams"] == 2
    assert len(query(engine, "SELECT * FROM silver.team_names WHERE team_id = 1")) == 2
    [name] = query(
        engine,
        "SELECT t.name FROM silver.teams t JOIN silver.team_external_ids x "
        "USING (team_id) WHERE x.external_id = '1'",
    )
    assert name["name"] == "Later FC"
    assert counts(engine)["metadata.mapping_reviews"] == 0


def named_row(label, kickoff, *, country="Nowhere", city="Town", fixture_id=1000):
    row = fixture_row(
        fixture_id, home_name=f"{label} Club", kickoff=f"2024-{kickoff}T12:00:00+00:00"
    )
    row["league"] |= {"name": f"{label} League", "country": country}
    row["fixture"]["venue"] |= {"name": f"{label} Ground", "city": city}
    return row


def current_names(engine):
    [league] = query(engine, "SELECT name, country FROM silver.leagues")
    [venue] = query(engine, "SELECT name, city FROM silver.venues")
    [team] = query(
        engine,
        "SELECT t.name FROM silver.teams t JOIN silver.team_external_ids x "
        "USING (team_id) WHERE x.external_id = '1'",
    )
    return (*league.values(), *venue.values(), team["name"])


def test_a_later_match_renames_league_venue_and_team(engine):
    save(engine, named_row("Old", "08-01"))
    transform(engine)
    save(engine, named_row("New", "09-01", country="Elsewhere", city="City"), days=1)
    transform(engine)
    expected = ("New League", "Elsewhere", "New Ground", "City", "New Club")
    assert current_names(engine) == expected


def test_a_late_older_payload_renames_nothing(engine):
    save(engine, named_row("New", "09-01"), days=5)
    transform(engine)
    save(engine, named_row("Old", "08-01", country="Elsewhere", city="City"))
    transform(engine)
    expected = ("New League", "Nowhere", "New Ground", "Town", "New Club")
    assert current_names(engine) == expected


@pytest.mark.parametrize("same_payload", [True, False])
def test_a_newer_null_does_not_erase_country_or_city(engine, same_payload):
    older = named_row("Old", "08-01")
    newer = named_row("New", "09-01", country=None, city=None, fixture_id=1001)
    if same_payload:
        save(engine, older, newer)
    else:
        save(engine, older)
        save(engine, newer, days=1)
    transform(engine)
    expected = ("New League", "Nowhere", "New Ground", "Town", "New Club")
    assert current_names(engine) == expected


def test_an_older_payload_fills_an_unknown_country_and_city(engine):
    save(engine, named_row("New", "09-01", country=None, city=None), days=5)
    transform(engine)
    save(engine, named_row("Old", "08-01"))
    transform(engine)
    expected = ("New League", "Nowhere", "New Ground", "Town", "New Club")
    assert current_names(engine) == expected


def test_null_venue_null_score_and_zero_are_kept_apart(engine):
    save(
        engine,
        fixture_row(venue_id=None, fulltime=(0, 0)),
        fixture_row(1001, status="NS", goals=(None, None), fulltime=(None, None)),
        fixture_row(1002, status="AET", fulltime=(1, 1), extratime=(1, 0)),
        fixture_row(
            1003, status="PEN", fulltime=(0, 0), extratime=(0, 0), penalty=(5, 4)
        ),
    )
    transform(engine)
    found = {
        r["external_id"]: r
        for r in query(
            engine,
            "SELECT x.external_id, r.* FROM silver.fixture_revisions r "
            "JOIN silver.fixture_external_ids x USING (fixture_id)",
        )
    }
    columns = ("ft_home", "ft_away", "et_home", "et_away", "pen_home", "pen_away")
    scores = {k: tuple(v[c] for c in columns) for k, v in found.items()}
    assert scores == {
        "1000": (0, 0, None, None, None, None),
        "1001": (None, None, None, None, None, None),
        "1002": (1, 1, 1, 0, None, None),
        "1003": (0, 0, 0, 0, 5, 4),
    }
    assert found["1000"]["venue_id"] is None


def test_invalid_rows_are_quarantined_and_never_published(engine):
    missing = fixture_row(1004, home=7, away=8)
    del missing["fixture"]["date"]
    save(
        engine,
        fixture_row(),
        fixture_row(1001, home=3, away=4, fulltime=(-1, 0)),
        fixture_row(1002, home=5, away=6, fulltime=("2", 0)),
        fixture_row(1003, home=9, away=9),
        missing,
    )
    report = transform(engine)
    assert (report.created, report.quarantined) == (1, 4)
    assert counts(engine)["silver.fixtures"] == 1
    assert counts(engine)["silver.teams"] == 2
    assert [
        r["external_id"]
        for r in query(engine, "SELECT external_id FROM silver.fixture_external_ids")
    ] == ["1000"]
    found = query(engine, "SELECT * FROM bronze.quarantine ORDER BY row_index")
    assert [(r["row_index"], r["rule_id"]) for r in found] == [
        (1, "DQ02"),
        (2, "DQ03"),
        (3, "DQ01"),
        (4, "DQ01"),
    ]
    assert {r["parser_version"] for r in found} == {ApiFootballFixtureParser.version}
    quality = {
        r["rule_id"]: r
        for r in query(engine, "SELECT * FROM metadata.data_quality_results")
    }
    assert (quality["DQ01"]["failed"], quality["DQ01"]["passed"]) == (2, False)
    assert (quality["DQ02"]["failed"], quality["DQ02"]["checked"]) == (1, 5)
    assert (quality["DQ_STAGE"]["failed"], quality["DQ_STAGE"]["passed"]) == (0, True)
    [run] = query(
        engine,
        "SELECT * FROM metadata.ingestion_runs WHERE command = 'transform fixtures'",
    )
    assert (run["state"], run["error_code"]) == ("failed", "InvalidFixture")


def test_an_invalid_envelope_quarantines_the_whole_payload(engine):
    save(engine, fixture_row(), results=2)
    report = transform(engine)
    assert (report.payloads, report.quarantined) == (1, 1)
    assert counts(engine)["silver.fixtures"] == 0
    [rejected] = query(engine, "SELECT * FROM bronze.quarantine")
    assert rejected["row_index"] is None
    quality = query(engine, "SELECT checked, failed FROM metadata.data_quality_results")
    assert all(r["failed"] <= r["checked"] == 1 for r in quality)
    assert transform(engine).payloads == 0


def test_a_fixture_id_that_changes_teams_is_quarantined(engine):
    save(engine, fixture_row())
    save(engine, fixture_row(home=3, away=4), days=1)
    report = transform(engine)
    assert (report.added, report.quarantined) == (1, 1)
    [rejected] = query(engine, "SELECT * FROM bronze.quarantine")
    assert (rejected["row_index"], rejected["rule_id"]) == (0, "DQ01")
    assert counts(engine)["silver.teams"] == 2


def test_a_failure_inside_a_payload_leaves_nothing_behind(engine, monkeypatch):
    save(engine, fixture_row())

    def explode(*args, **kwargs):
        raise RuntimeError("synthetic")

    with monkeypatch.context() as patch:
        patch.setattr(PostgresSilverStore, "_checkpoint", explode)
        with pytest.raises(RuntimeError):
            transform(engine)
    assert set(counts(engine).values()) == {0}
    assert query(engine, "SELECT * FROM metadata.payload_transforms") == []
    assert query(engine, "SELECT * FROM metadata.data_quality_results") == []
    assert transform(engine).created == 1


def test_concurrent_runs_do_not_duplicate(engine):
    for day in range(5):
        save(
            engine,
            *[fixture_row(n, fulltime=(day, 0)) for n in range(1000, 1050)],
            days=day,
        )
    barrier = Barrier(3, timeout=10)

    def run(_):
        barrier.wait()
        return transform(engine)

    with ThreadPoolExecutor(3) as pool:
        reports = list(pool.map(run, range(3)))
    assert sum(r.payloads for r in reports) == 5
    assert sum(r.created for r in reports) == 50
    found = counts(engine)
    assert found["silver.fixtures"] == 50 and found["silver.teams"] == 2
    assert found["silver.fixture_revisions"] == 250


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE silver.fixtures SET away_team_id = home_team_id",
        "UPDATE silver.fixtures SET home_team_id = 999",
        "UPDATE silver.fixture_revisions SET ft_home = -1",
        "UPDATE silver.fixture_revisions SET ft_home = NULL",
        "UPDATE silver.fixture_revisions SET revision_no = 0",
        "UPDATE silver.fixture_revisions SET stage = 'bogus'",
        "UPDATE silver.team_external_ids SET team_id = 999",
        "INSERT INTO silver.team_external_ids VALUES ('api_football', '1', 1)",
        "INSERT INTO metadata.payload_transforms SELECT * "
        "FROM metadata.payload_transforms",
        "INSERT INTO silver.fixture_revisions (fixture_id, revision_no, kickoff_at, "
        "status, round, stage, observed_at, available_at, payload_id) "
        "SELECT fixture_id, revision_no, kickoff_at, status, round, stage, "
        "observed_at, available_at, payload_id FROM silver.fixture_revisions",
    ],
)
def test_constraints(engine, statement):
    save(engine, fixture_row())
    transform(engine)
    with pytest.raises(IntegrityError), engine.begin() as connection:
        connection.execute(text(statement))


def test_cli_end_to_end(engine, capsys):
    save(engine, fixture_row(), fixture_row(1001, home=3, away=3))
    settings = Settings(
        _env_file=None,
        database_url=engine.url.render_as_string(hide_password=False),
    )
    assert cli.main(["fixtures"], settings=settings) == 1
    assert "Partidos creados: 1." in capsys.readouterr().out
    assert cli.main(["fixtures"], settings=settings) == 0
    assert "Payloads procesados: 0." in capsys.readouterr().out


def test_migration_down_and_up(database):  # noqa: F811
    engine, config = database

    def state():
        inspector = inspect(engine)
        return (
            "silver" in inspector.get_schema_names(),
            inspector.has_table("quarantine", schema="bronze"),
            inspector.has_table("payload_transforms", schema="metadata"),
            inspector.has_table("raw_payloads", schema="bronze"),
        )

    command.downgrade(config, "0003")
    assert state() == (False, False, False, True)
    command.upgrade(config, "head")
    assert state() == (True, True, True, True)


def test_a_reverted_result_is_a_third_revision_and_current(engine):
    for day, away in enumerate((1, 2, 1)):
        save(engine, fixture_row(fulltime=(2, away)), days=day)
    assert transform(engine).added == 3
    revisions = query(
        engine, "SELECT * FROM silver.fixture_revisions ORDER BY revision_no"
    )
    assert [(r["revision_no"], r["ft_away"]) for r in revisions] == [
        (1, 1),
        (2, 2),
        (3, 1),
    ]
    [current] = query(engine, CURRENT)
    assert (current["revision_no"], current["ft_away"]) == (3, 1)


@pytest.mark.parametrize("transform_between", [False, True])
def test_a_late_payload_after_a_discarded_repeat_is_not_current(
    engine, transform_between
):
    save(engine, fixture_row(fulltime=(2, 1)))
    save(engine, fixture_row(fulltime=(2, 1)), days=3, stored=False)
    if transform_between:
        transform(engine)
    save(engine, fixture_row(fulltime=(2, 2)), days=1)
    transform(engine)
    [current] = query(engine, CURRENT)
    assert current["ft_away"] == 1
    assert current["observed_at"] == NOW + timedelta(days=3)
    history = query(
        engine, "SELECT ft_away FROM silver.fixture_revisions ORDER BY observed_at"
    )
    assert [r["ft_away"] for r in history] == [1, 2, 1]
