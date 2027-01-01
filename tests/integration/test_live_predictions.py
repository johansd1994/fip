"""In-play predictions on a test database, with synthetic data only."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from src.adapters.db.live_predictions import PostgresLivePredictions
from src.adapters.db.live_store import LIVE_LOCK_KEY
from src.adapters.db.model_registry import PostgresModelRegistry
from src.adapters.providers.api_football_fixtures import ApiFootballDateFixtureParser
from src.application.live_predictions import PredictLive
from src.domain.fixtures import Score
from src.domain.in_play import forecast
from src.pipelines.in_play.cli import load_model
from src.pipelines.in_play.fit import params_of
from src.pipelines.live import cli
from tests.fake_registry import version
from tests.fixture_rows import fixture_row
from tests.integration.test_live_store import (
    count,
    engine,  # noqa: F401
    publish,
    rows,
    save,
    see,
    wipe,
)
from tests.integration.test_live_worker import Clock, settings_for
from tests.integration.test_quota_ledger import database  # noqa: F401
from tests.integration.test_silver_store import NOW
from tests.live_rows import live_row

pytestmark = pytest.mark.integration

MODEL = load_model()
PARAMS = params_of(MODEL)
EXPECTED = (1.6, 1.1)
# Ahead of the real clock: publication is stamped by the database.
AHEAD = datetime.now(UTC) + timedelta(days=2)
START = datetime(2098, 1, 2, 12, 0, tzinfo=UTC)
_FORECAST = """
INSERT INTO ml.upcoming_predictions (fixture_id, version_id, computed_at,
    kickoff_at, p_home, p_draw, p_away, base_home, base_draw, base_away,
    expected_home, expected_away, trained_matches, inputs_sha256, warnings)
SELECT fixture_id, 'm3-test', clock_timestamp(),
    GREATEST(kickoff_at, clock_timestamp() + interval '1 day'),
    0.4, 0.3, 0.3, 0.4, 0.3, 0.3, :home, :away, 0, repeat('a', 64), '{}'
FROM silver.current_fixture_revisions
"""


def register(engine):  # noqa: F811
    PostgresModelRegistry(engine).add(
        [
            (version("m3-test", family="m3", evaluation_sha256="3" * 64), []),
            (version(MODEL["version"], family="in_play", phase="in_play"), []),
        ]
    )


def pre_match(engine, expected=EXPECTED):  # noqa: F811
    with engine.begin() as connection:
        home, away = expected
        connection.execute(text(_FORECAST), {"home": home, "away": away})


def predict(engine, provider="api_football"):  # noqa: F811
    store = PostgresLivePredictions(engine, provider)
    return PredictLive(store, MODEL["version"], PARAMS).execute()


def predictions(engine, external=1000):  # noqa: F811
    return rows(
        engine,
        "SELECT s.*, p.p_home, p.p_draw, p.p_away, p.unavailable_reason "
        "FROM ml.live_predictions p JOIN silver.live_states s USING (state_id) "
        "JOIN silver.fixture_external_ids e USING (fixture_id) "
        f"WHERE e.external_id = '{external}' ORDER BY s.revision_no",
    )


def probabilities(row):
    return row["p_home"], row["p_draw"], row["p_away"]


def wanted(minute, score, sent_off=(0, 0)):
    found = forecast(PARAMS, EXPECTED, minute, Score(*score), sent_off)
    return pytest.approx(found.probabilities)


def calendar(engine, kickoff=AHEAD, league=39, minutes=0):  # noqa: F811
    day = [
        fixture_row(
            fixture_id,
            home=home,
            away=home + 1,
            status="NS",
            fulltime=(None, None),
            season=2026,
            kickoff=kickoff.isoformat(),
        )
        for fixture_id, home in ((1000, 1), (1001, 3))
    ]
    for row in day:
        row["league"]["id"] = league
    observed = NOW + timedelta(minutes=minutes)
    save(engine, "fixtures/date", {"date": "2027-01-02"}, day, observed)
    publish(engine, ApiFootballDateFixtureParser())


def playing(**changes):
    return live_row(**({"status": "2H", "elapsed": 60, "goals": (1, 0)} | changes))


def test_an_unregistered_version_stores_nothing(engine):  # noqa: F811
    calendar(engine)
    see(engine, 1, playing())
    assert predict(engine) is None
    assert count(engine, "ml.live_predictions") == 0


def test_the_latest_state_is_predicted_once_and_announced(engine):  # noqa: F811
    calendar(engine)
    register(engine)
    pre_match(engine, (3.0, 0.2))
    pre_match(engine)  # the latest publication counts
    see(engine, 1, playing(elapsed=50))
    see(engine, 2, playing())
    assert predict(engine) == 1
    assert predict(engine) == 0
    [row] = predictions(engine)
    assert row["revision_no"] == 2 and row["unavailable_reason"] is None
    assert probabilities(row) == wanted(60, (1, 0))
    changes = rows(
        engine,
        "SELECT fixture_id FROM metadata.live_changes "
        "WHERE change_type = 'prediction'",
    )
    assert [c["fixture_id"] for c in changes] == [row["fixture_id"]]


def test_a_forecast_published_after_the_kickoff_is_never_used(engine):  # noqa: F811
    calendar(engine)
    register(engine)
    pre_match(engine)
    # The calendar then says the match had started before that publication.
    calendar(engine, kickoff=NOW, minutes=1)
    see(engine, 2, playing())
    assert predict(engine) == 1
    [row] = predictions(engine)
    assert (row["p_home"], row["unavailable_reason"]) == (None, "no_pre_match_forecast")


def test_a_cup_match_has_its_own_reason(engine):  # noqa: F811
    calendar(engine, league=2)
    register(engine)
    pre_match(engine)
    see(engine, 1, playing(league=2))
    assert predict(engine) == 1
    assert predictions(engine)[0]["unavailable_reason"] == "cup_match"


def test_another_provider_s_matches_are_left_alone(engine):  # noqa: F811
    calendar(engine)
    register(engine)
    see(engine, 1, playing())
    assert predict(engine, "synthetic_replay") == 0


def test_a_failed_calculation_holds_back_no_other_match(engine):  # noqa: F811
    calendar(engine)
    register(engine)
    pre_match(engine)
    see(engine, 1, playing(), playing(fixture_id=1001, home=3, away=4))
    calls = []

    def breaks_on_the_first(state):
        calls.append(state)
        if len(calls) == 1:
            raise RuntimeError("synthetic")
        return forecast(PARAMS, None, 1, Score(0, 0), (0, 0))

    store = PostgresLivePredictions(engine, "api_football")
    with pytest.raises(RuntimeError):
        store.predict(MODEL["version"], breaks_on_the_first)
    assert len(calls) == 2 and count(engine, "ml.live_predictions") == 1
    assert predict(engine) == 1


def test_it_waits_for_the_writer_of_the_live_changes(engine):  # noqa: F811
    calendar(engine)
    register(engine)
    see(engine, 1, playing())
    with ThreadPoolExecutor(1) as pool, engine.connect() as holder:
        with holder.begin():
            holder.execute(
                text("SELECT pg_advisory_xact_lock(:key)"), {"key": LIVE_LOCK_KEY}
            )
            running = pool.submit(predict, engine)
            with pytest.raises(TimeoutError):
                running.result(timeout=1)
        assert running.result(timeout=10) == 1


def empty(engine):  # noqa: F811
    wipe(engine)
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE metadata.quota_ledger"))


@pytest.fixture
def replayed(database, monkeypatch):  # noqa: F811
    """The synthetic day with its pre-match forecasts, seeded by the test only."""
    engine = database[0]  # noqa: F811
    empty(engine)
    register(engine)
    publisher, seeded = cli._publisher, []

    def seeding(*arguments):
        publish_calendar = publisher(*arguments)

        def publish_and_seed():
            publish_calendar()
            if not seeded and count(engine, "silver.fixtures"):
                pre_match(engine)
                seeded.append(True)

        return publish_and_seed

    monkeypatch.setattr(cli, "_publisher", seeding)
    clock = Clock(START)
    settings = settings_for(engine)
    assert cli.main(["replay"], settings=settings, clock=clock, sleep=clock.sleep) == 0
    yield engine
    empty(engine)


def test_the_synthetic_day_recalculates_after_a_red_card_and_a_taken_back_goal(
    replayed,
):
    def of(number):
        return predictions(replayed, int(START.strftime("%Y%m%d")) * 100 + number)

    # Match 3: the away side loses a player at minute 75 with the score level.
    sent_off = next(
        r for r in of(3) if r["away_red_cards"] == 1 and r["status"] == "2H"
    )
    assert sent_off["elapsed"] < 90
    assert probabilities(sent_off) == wanted(sent_off["elapsed"], (0, 0), (0, 1))
    assert probabilities(sent_off) != wanted(sent_off["elapsed"], (0, 0))
    # Match 2: the goal of minute 20 is taken back.
    var = of(2)
    index = next(i for i, r in enumerate(var) if r["score_corrected"])
    before, after = var[index - 1], var[index]
    assert (before["home_goals"], after["home_goals"]) == (1, 0)
    assert probabilities(before) == wanted(before["elapsed"], (1, 0))
    assert probabilities(after) == wanted(after["elapsed"], (0, 0))
    reasons = {n: {r["unavailable_reason"] for r in of(n)} for n in range(1, 9)}
    assert reasons[5] == {"cup_match"}
    assert "status_not_in_play" in reasons[6]
    assert "minute_regressed" in reasons[7]
    assert "unknown_cards" in reasons[8] and None not in reasons[8]
    # Every state that was the latest after a poll has its prediction.
    [left] = rows(
        replayed,
        "SELECT count(*) AS n FROM silver.current_live_states c "
        "LEFT JOIN ml.live_predictions p USING (state_id) WHERE p.state_id IS NULL",
    )
    assert left["n"] == 0
