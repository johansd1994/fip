"""The API reads of ml.upcoming_cards. All data is synthetic."""

from datetime import timedelta
from math import lgamma, log

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from football_api import dependencies
from football_api.main import app
from src.adapters.db.read_engine import create_read_engine
from tests.integration.test_gold_metrics import (
    engine,  # noqa: F401  (fixture: cleaned test database)
)
from tests.integration.test_quota_ledger import (
    database,  # noqa: F401  (fixture: guarded, migrated test database)
)
from tests.integration.test_upcoming import ids, kickoff_of, load, row
from tests.integration.test_upcoming_cards import (
    AHEAD,
    seeded,  # noqa: F401  (fixture: matches played and to play)
    sheets,
    stored,
    write,
)

pytestmark = pytest.mark.integration


@pytest.fixture
def api(seeded):  # noqa: F811
    read = create_read_engine(seeded.url.render_as_string(hide_password=False))
    app.dependency_overrides[dependencies.get_engine] = lambda: read
    yield TestClient(app, base_url="http://127.0.0.1")
    app.dependency_overrides.clear()
    read.dispose()


def listed(client, fixture_id):
    items = client.get("/api/v1/predictions/upcoming").json()["items"]
    return {i["id"]: i for i in items}[fixture_id]


def test_the_api_serves_the_latest_forecast_of_the_current_kickoff(
    seeded,  # noqa: F811
    api,
):
    external = ids(seeded)
    path = f"/api/v1/fixtures/{external[AHEAD]}/predictions"
    assert listed(api, external[AHEAD])["cards"] is None
    assert "cards" not in api.get(path).json()
    write(seeded)
    first = listed(api, external[AHEAD])["cards"]
    write(seeded)
    found = listed(api, external[AHEAD])["cards"]
    assert found["computed_at"] > first["computed_at"]
    assert found["model_version"] == "c1"
    home = found["home"]
    assert len(home["players_at_risk"]) == 3
    assert home["players_at_risk"][0]["player"]["name"] == "Player Number101"
    assert home["sheet_date"] is not None
    total = home["expected_yellows"] + found["away"]["expected_yellows"]
    assert found["expected_total"] == pytest.approx(total)
    assert 0 < found["five_or_more"] < 1
    assert "low_history" in found["warnings"]
    assert api.get(path).json()["cards"] == found
    load(seeded, row(AHEAD, kickoff_of(seeded, AHEAD) + timedelta(days=1)))
    assert listed(api, external[AHEAD])["cards"] is None
    assert "cards" not in api.get(path).json()


def test_performance_scores_the_forecasts_of_finished_matches(
    seeded,  # noqa: F811
    api,
):
    path = "/api/v1/predictions/cards/performance"
    write(seeded)
    empty = api.get(path).json()
    assert empty["matches"] == 0 and empty["team_yellows"]["log_loss"] is None
    assert empty["starters"]["brier"] is None
    saved = {r["fixture_id"]: r for r in stored(seeded)}[ids(seeded)[AHEAD]]
    load(seeded, row(AHEAD, kickoff_of(seeded, AHEAD), status="FT", score=(2, 0)))
    # Finished without sheets: unknown, not zero cards.
    body = api.get(path).json()
    assert body["matches"] == 0
    assert body["team_yellows"]["excluded_unknown"] == 2
    sheets(seeded, [(AHEAD, 1, 2)], unknown=(200,))
    body = api.get(path).json()
    assert body["matches"] == 1 and body["enough_sample"] is False
    teams = body["team_yellows"]
    # One booked player at home; the away team has someone without card data.
    assert (teams["n"], teams["excluded_unknown"]) == (1, 1)
    mean = saved["home_expected"]
    assert teams["log_loss"] == pytest.approx(mean - log(mean) + lgamma(2))
    mean = saved["home_mean"]
    assert teams["league_mean_log_loss"] == pytest.approx(mean - log(mean))
    players = body["starters"]
    assert players["n"] == 11
    hits = [(s, s["player_id"] == _external(seeded, 101)) for s in
            saved["home_starters"]]  # fmt: skip
    assert players["brier"] == pytest.approx(
        sum((s["probability"] - hit) ** 2 for s, hit in hits) / 11
    )
    assert players["league_share_brier"] == pytest.approx(
        sum((s["baseline"] - hit) ** 2 for s, hit in hits) / 11
    )
    assert body["source"] == ["api_football"]


def _external(engine, external):  # noqa: F811
    statement = (
        "SELECT player_id FROM silver.player_external_ids WHERE external_id = :id"
    )
    with engine.connect() as connection:
        return connection.execute(text(statement), {"id": str(external)}).scalar_one()
