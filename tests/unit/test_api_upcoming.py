"""Upcoming predictions and their performance over HTTP, with fake ports."""

from datetime import timedelta
from math import log

import pytest

from src.application.queries.upcoming import CountingRows, Measured
from tests.fake_queries import (
    NOW,
    counting_rows,
    stored_upcoming,
    upcoming_row,
)
from tests.unit.test_api import client, error_of, fake  # noqa: F401  (fixtures)

PATH = "/api/v1/predictions/upcoming"
PERFORMANCE = "/api/v1/predictions/performance"


def items(client, **params):  # noqa: F811
    return client.get(PATH, params=params).json()["items"]


def test_a_prediction_says_which_model_gave_each_number(client, fake):  # noqa: F811
    body = client.get(PATH).json()
    assert set(body) == {"items", "next_cursor", "as_of", "source", "freshness"}
    item = body["items"][0]
    assert item["unavailable_reason"] is None
    assert item["home"] == {"id": 10, "name": "Club Sintético A"}
    found = item["prediction"]
    assert found["champion"] == {
        "model_version": "m1-sintetico",
        "family": "m1",
        "probabilities": {"home": 0.5, "draw": 0.2, "away": 0.3},
    }
    goals = found["goals_model"]
    assert goals["model_version"] == "m3-sintetico"
    assert goals["expected_goals"] == {"home": 1.5, "away": 1.0}
    assert goals["probabilities"] == {"home": 0.45, "draw": 0.25, "away": 0.3}
    assert goals["likeliest_scores"] == [
        {"home": 1, "away": 0, "probability": 0.3},
        {"home": 2, "away": 1, "probability": 0.2},
        {"home": 0, "away": 0, "probability": 0.15},
    ]
    assert goals["over_2_5"] == pytest.approx(0.3 / 1.0)
    assert found["computed_at"] == "2026-01-10T12:00:00Z"
    assert found["trained_through"] == "2026-01-08T12:00:00Z"
    assert found["warnings"] == ["stale_results", "rho_clipped"]
    assert found["clear_favourite"] is True and found["models_agree"] is True


def test_favourite_and_agreement_flags(client, fake):  # noqa: F811
    champion = stored_upcoming(probabilities=(0.35, 0.30, 0.35))
    goals = stored_upcoming("m3-sintetico", "m3", probabilities=(0.5, 0.3, 0.2))
    fake.upcoming = [upcoming_row(5, stored=CountingRows(champion, goals))]
    [item] = items(client)
    assert item["prediction"]["clear_favourite"] is False
    assert item["prediction"]["models_agree"] is True


def test_every_reason_for_no_prediction(client, fake):  # noqa: F811
    fake.upcoming = [
        upcoming_row(1, competition="2"),
        upcoming_row(2, stored=None),
        upcoming_row(3, stored=CountingRows(None, None, rescheduled=True)),
    ]
    assert [(i["prediction"], i["unavailable_reason"]) for i in items(client)] == [
        (None, "competition_not_modelled"),
        (None, "not_computed"),
        (None, "kickoff_changed"),
    ]


def test_without_goals_the_champion_still_answers(client, fake):  # noqa: F811
    fake.upcoming = [
        upcoming_row(1, stored=CountingRows(stored_upcoming(), None)),
    ]
    found = items(client)[0]["prediction"]
    assert found["goals_model"] is None and found["models_agree"] is None


def test_a_goals_model_without_matrix(client, fake):  # noqa: F811
    goals = stored_upcoming("m3-sintetico", "m3", expected_goals=(1.5, 1.0))
    fake.upcoming = [upcoming_row(1, stored=CountingRows(stored_upcoming(), goals))]
    found = items(client)[0]["prediction"]["goals_model"]
    assert found["likeliest_scores"] is None and found["over_2_5"] is None
    assert found["expected_goals"] == {"home": 1.5, "away": 1.0}


def test_the_window_league_and_pages(client, fake):  # noqa: F811
    fake.upcoming = [
        upcoming_row(n, kickoff_at=NOW + timedelta(hours=n)) for n in (1, 2, 3)
    ]
    fake.upcoming.append(upcoming_row(4, kickoff_at=NOW))  # started: it leaves
    fake.upcoming.append(upcoming_row(5, kickoff_at=NOW + timedelta(days=8)))
    assert [i["id"] for i in items(client)] == [1, 2, 3]
    body = client.get(PATH, params={"limit": 2}).json()
    rest = items(client, limit=2, cursor=body["next_cursor"])
    assert [i["id"] for i in rest] == [3]
    assert items(client, league=9) == []
    other = client.get(PATH, params={"league": 1, "cursor": body["next_cursor"]})
    error_of(other, 422, "invalid_cursor")


@pytest.mark.parametrize("query", ["league=0", "league=x", "season=2026", "limit=0"])
def test_invalid_query(client, fake, query):  # noqa: F811
    error_of(client.get(f"{PATH}?{query}"), 422, "validation_error")
    assert fake.calls == []


def test_performance_with_no_matches(client, fake):  # noqa: F811
    body = client.get(PERFORMANCE).json()
    assert body["matches"] == 0 and body["enough_sample"] is False
    empty = {"hits": None, "log_loss": None, "brier": None}
    assert body["league_frequencies"] == empty
    assert body["champion"] == {
        "model_version": "m1-sintetico",
        "family": "m1",
        **empty,
    }
    assert body["goals_model"]["model_version"] == "m3-sintetico"
    assert body["as_of"] is None and body["source"] == []
    assert body["freshness"]["status"] == "unknown"


def test_performance_without_a_champion(client, fake):  # noqa: F811
    fake.champion_ref = fake.goals_ref = None
    body = client.get(PERFORMANCE).json()
    assert body["champion"] is None and body["goals_model"] is None
    assert body["matches"] == 0


def test_performance_scores(client, fake):  # noqa: F811
    fake.measured = [
        Measured((0.5, 0.3, 0.2), (0.2, 0.3, 0.5), (0.2, 0.3, 0.5), 0),
        Measured((0.6, 0.3, 0.1), (0.2, 0.3, 0.5), (0.2, 0.3, 0.5), 2),
    ]
    body = client.get(PERFORMANCE).json()
    champion = body["champion"]
    assert body["matches"] == 2 and champion["hits"] == 1
    assert champion["log_loss"] == pytest.approx(-(log(0.5) + log(0.1)) / 2)
    first = 0.5**2 + 0.3**2 + 0.2**2
    second = 0.6**2 + 0.3**2 + 0.9**2
    assert champion["brier"] == pytest.approx((first + second) / 2)
    assert body["goals_model"]["hits"] == 1
    assert body["league_frequencies"]["hits"] == 1


@pytest.mark.parametrize(("count", "enough"), [(99, False), (100, True)])
def test_a_hundred_matches_are_enough(client, fake, count, enough):  # noqa: F811
    row = Measured((0.5, 0.3, 0.2), (0.4, 0.3, 0.3), None, 0)
    fake.measured = [row] * count
    fake.goals_ref = None
    body = client.get(PERFORMANCE).json()
    assert body["enough_sample"] is enough and body["goals_model"] is None


def test_unknown_parameters(client, fake):  # noqa: F811
    error_of(client.get(f"{PERFORMANCE}?x=1"), 422, "validation_error")


def test_the_fixture_endpoint_adds_the_upcoming_prediction(client, fake):  # noqa: F811
    fake.predictions, fake.published = {}, None
    body = client.get("/api/v1/fixtures/5/predictions").json()
    assert "upcoming" not in body
    fake.counting = counting_rows()
    body = client.get("/api/v1/fixtures/5/predictions").json()
    assert body["prediction"] is None
    assert body["unavailable_reason"] == "not_published"
    assert body["upcoming"]["champion"]["model_version"] == "m1-sintetico"
    asked = client.get(
        "/api/v1/fixtures/5/predictions", params={"model_version": "m1-sintetico"}
    )
    assert "upcoming" not in asked.json()


def test_an_evaluated_match_is_unchanged(client, fake):  # noqa: F811
    fake.counting = counting_rows()
    body = client.get("/api/v1/fixtures/5/predictions").json()
    assert body["prediction"] and "upcoming" not in body
