"""Calibration of the published predictions, with a fake port. Synthetic data."""

import pytest

from src.application.queries.calibration import CalibrationSource, PublishedOutcome
from src.application.queries.common import Scope
from src.ml.evaluation.metrics import reliability
from tests.unit.test_api import client, error_of, fake  # noqa: F401  (fixtures)

PATH = "/api/v1/models/m2-sintetico/calibration"


def outcome(home, draw, away, score=(1, 0), status="FT"):
    return PublishedOutcome((home, draw, away), status, score)


def source(*matches, published=None, family="m2"):
    scope = Scope(len(matches), 0, None, None, ("api_football",) if matches else ())
    total = len(matches) if published is None else published
    return CalibrationSource(family, total, matches, scope)


def read(client, split="validation"):  # noqa: F811
    response = client.get(PATH, params={"split": split})
    assert response.status_code == 200, response.text
    return response.json()


def bins(body, name):
    [found] = [o for o in body["outcomes"] if o["outcome"] == name]
    return found["bins"]


def test_ten_fixed_bins_per_outcome_with_nulls_when_empty(client, fake):  # noqa: F811
    fake.calibrated = source(
        outcome(0.0, 0.0, 1.0, (0, 1)),
        outcome(1.0, 0.0, 0.0, (2, 0)),
        outcome(0.1, 0.2, 0.7, (1, 1)),
    )
    body = read(client)
    assert [o["outcome"] for o in body["outcomes"]] == ["home", "draw", "away"]
    home = bins(body, "home")
    assert [(b["lower"], b["upper"]) for b in home] == [
        (i / 10, (i + 1) / 10) for i in range(10)
    ]
    # 0 opens the first bin, 1 closes the last one, 0.1 belongs to the second.
    assert [b["n"] for b in home] == [1, 1, 0, 0, 0, 0, 0, 0, 0, 1]
    assert home[0] == {
        "lower": 0.0,
        "upper": 0.1,
        "n": 1,
        "mean_predicted": 0.0,
        "observed_frequency": 0.0,
    }
    assert home[9]["mean_predicted"] == 1.0 and home[9]["observed_frequency"] == 1.0
    assert home[2]["mean_predicted"] is None
    assert home[2]["observed_frequency"] is None
    assert [b["n"] for b in bins(body, "away")][7] == 1
    assert bins(body, "draw")[2]["observed_frequency"] == 1.0


def test_the_bins_mean_what_the_evaluation_report_means(client, fake):  # noqa: F811
    rows = [
        (i / 97, (97 - i) / 194, (97 - i) / 194, (i % 3, (i // 3) % 3))
        for i in range(98)
    ]
    fake.calibrated = source(*(outcome(h, d, a, s) for h, d, a, s in rows))
    body = read(client)
    for index, name in enumerate(("home", "draw", "away")):
        happened = [(h > a, h == a, h < a)[index] for h, a in (row[3] for row in rows)]
        expected = reliability([row[index] for row in rows], happened)
        found = [b for b in bins(body, name) if b["n"]]
        assert [
            (
                b["lower"],
                b["upper"],
                b["n"],
                b["mean_predicted"],
                b["observed_frequency"],
            )
            for b in found
        ] == [(e.low, e.high, e.n, e.predicted, e.observed) for e in expected]


def test_every_published_prediction_is_accounted_for(client, fake):  # noqa: F811
    fake.calibrated = source(
        outcome(0.5, 0.3, 0.2),
        outcome(0.5, 0.3, 0.2, (1, 0), "AET"),
        outcome(0.5, 0.3, 0.2, (0, 0), "PEN"),
        outcome(0.5, 0.3, 0.2, (3, 0), "AWD"),
        outcome(0.5, 0.3, 0.2, (3, 0), "WO"),
        outcome(0.5, 0.3, 0.2, (1, 0), "2H"),
        outcome(0.5, 0.3, 0.2, None, "NS"),
        PublishedOutcome((0.5, 0.3, 0.2), None, None),
        outcome(0.5, 0.3, 0.2, None),
        published=11,
    )
    body = read(client)
    assert body["predictions"] == {
        "published": 11,
        "scored": 3,
        "awarded": 2,
        "not_finished": 3,
        "without_result": 1,
        "superseded": 2,
    }
    assert body["availability"] == "available"
    assert sum(b["n"] for b in bins(body, "home")) == 3
    assert body["calibrated"] is False and body["split"] == "validation"
    assert body["model_version"] == "m2-sintetico" and body["family"] == "m2"
    assert body["source"] == ["api_football"]
    assert body["freshness"]["status"] == "closed"


@pytest.mark.parametrize(
    "found, state",
    [
        (source(), "not_published"),
        (source(outcome(0.5, 0.3, 0.2, None, "NS")), "no_results"),
    ],
)
def test_nothing_to_measure_is_a_state_not_zeros(
    client, fake, found, state  # noqa: F811
):
    fake.calibrated = found
    body = read(client, "test")
    assert body["availability"] == state and body["outcomes"] is None
    assert body["predictions"]["scored"] == 0


def test_the_split_is_asked_of_the_port(client, fake):  # noqa: F811
    read(client, "test")
    assert fake.calls[-1] == ("calibration", "m2-sintetico", "test-")
    read(client, "validation")
    assert fake.calls[-1] == ("calibration", "m2-sintetico", "comparison-")


def test_unknown_version_and_undeclared_parameters(client, fake):  # noqa: F811
    missing = "/api/v1/models/m9/calibration"
    error_of(client.get(missing, params={"split": "test"}), 404, "not_found")
    for query in (
        {},
        {"split": "train"},
        {"split": "test", "segment": "39"},
        {"split": "test", "outcome": "home"},
        {"split": "test", "bins": "5"},
    ):
        error_of(client.get(PATH, params=query), 422, "validation_error")
