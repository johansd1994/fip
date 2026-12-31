"""The card forecast over HTTP, with fake ports."""

from math import log

import pytest

from src.application.queries.cards import CardMeasured, CardTeamMatch, StarterOutcome
from src.domain.cards import at_least
from tests.fake_queries import counting_rows, stored_cards, upcoming_row
from tests.unit.test_api import client, error_of, fake  # noqa: F401  (fixtures)

PATH = "/api/v1/predictions/cards/performance"


def test_the_list_carries_the_three_most_at_risk(client, fake):  # noqa: F811
    fake.upcoming = [upcoming_row(1, cards=stored_cards()), upcoming_row(2)]
    first, second = client.get("/api/v1/predictions/upcoming").json()["items"]
    assert second["cards"] is None
    found = first["cards"]
    assert found["model_version"] == "c1"
    assert found["computed_at"] == "2026-01-10T12:00:00Z"
    assert found["expected_total"] == pytest.approx(4.5)
    assert found["five_or_more"] == pytest.approx(at_least(5, 4.5))
    assert found["league_red_rate"] == 0.09
    assert found["warnings"] == ["low_history"]
    home = found["home"]
    assert (home["expected_yellows"], home["league_mean"]) == (2.0, 1.9)
    assert home["sheet_date"] == "2026-01-03T12:00:00Z"
    assert [p["player"]["id"] for p in home["players_at_risk"]] == [1, 2, 3]
    assert home["players_at_risk"][0]["probability"] == 0.3
    assert found["away"]["sheet_date"] is None
    assert found["away"]["players_at_risk"] == []


def test_the_fixture_endpoint_adds_cards_only_when_stored(client, fake):  # noqa: F811
    fake.predictions, fake.published = {}, None
    assert "cards" not in client.get("/api/v1/fixtures/5/predictions").json()
    fake.cards, fake.counting = stored_cards(), counting_rows()
    body = client.get("/api/v1/fixtures/5/predictions").json()
    assert body["cards"]["home"]["expected_yellows"] == 2.0 and body["upcoming"]
    asked = client.get(
        "/api/v1/fixtures/5/predictions", params={"model_version": "m1-sintetico"}
    )
    assert "cards" not in asked.json()


def test_performance_without_matches_is_unknown(client, fake):  # noqa: F811
    body = client.get(PATH).json()
    assert body["matches"] == 0 and body["enough_sample"] is False
    assert body["model_version"] == "c1"
    assert body["team_yellows"] == {
        "n": 0,
        "excluded_unknown": 0,
        "log_loss": None,
        "league_mean_log_loss": None,
    }
    assert body["starters"]["brier"] is None
    assert body["freshness"]["status"] == "unknown"


def measured(total=1, booked=True):
    home = CardTeamMatch(
        2.0,
        1.5,
        total,
        (StarterOutcome(0.4, 0.2, booked), StarterOutcome(0.1, 0.2, False)),
    )
    away = CardTeamMatch(2.0, 1.5, None, (StarterOutcome(0.4, 0.2, False),))
    return CardMeasured((home, away))


def test_performance_scores_and_exclusions(client, fake):  # noqa: F811
    fake.card_matches = [measured(), measured(booked=None)]
    body = client.get(PATH).json()
    assert body["matches"] == 2
    teams = body["team_yellows"]
    assert (teams["n"], teams["excluded_unknown"]) == (2, 2)
    assert teams["log_loss"] == pytest.approx(2.0 - log(2.0))
    assert teams["league_mean_log_loss"] == pytest.approx(1.5 - log(1.5))
    players = body["starters"]
    # The away starters follow their unknown team, as in the evaluation.
    assert (players["n"], players["excluded_unknown"]) == (3, 3)
    assert players["brier"] == pytest.approx((0.6**2 + 0.1**2 + 0.1**2) / 3)
    assert players["league_share_brier"] == pytest.approx((0.8**2 + 0.08) / 3)


@pytest.mark.parametrize(("count", "enough"), [(99, False), (100, True)])
def test_a_hundred_matches_are_enough(client, fake, count, enough):  # noqa: F811
    fake.card_matches = [measured()] * count
    assert client.get(PATH).json()["enough_sample"] is enough


def test_unknown_parameters(client, fake):  # noqa: F811
    error_of(client.get(f"{PATH}?x=1"), 422, "validation_error")
