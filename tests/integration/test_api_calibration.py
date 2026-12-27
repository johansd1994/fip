"""Calibration over stored predictions on a test database. All data is synthetic."""

from dataclasses import replace
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from football_api import dependencies
from football_api.main import app
from src.adapters.db.model_registry import PostgresModelRegistry
from src.adapters.db.prediction_store import PostgresPredictionStore
from src.adapters.db.read_engine import create_read_engine
from tests.fake_registry import version
from tests.fixture_rows import fixture_row
from tests.integration.test_gold_metrics import (
    calendar,
    engine,  # noqa: F401  (fixture: cleaned test database)
)
from tests.integration.test_predictions import matches, published
from tests.integration.test_quota_ledger import (
    database,  # noqa: F401  (fixture: guarded, migrated test database)
)
from tests.integration.test_registry_store import LOSS, clean_registry

pytestmark = pytest.mark.integration

# external id: (status, 90-minute score, published home probability)
MATCHES = {
    1000: ("FT", (2, 0), 0.0),
    1001: ("FT", (0, 1), 1.0),
    1002: ("FT", (1, 1), 0.1),
    1003: ("AET", (0, 0), 0.3),
    1004: ("PEN", (2, 2), 0.7),
    1005: ("NS", (None, None), 0.5),
    1006: ("AWD", (3, 0), 0.5),
    1007: ("2H", (1, 0), 0.5),
}


def row(external, status, score):
    team = external - 900
    return fixture_row(
        external, home=team, away=team + 50, status=status, fulltime=score
    )


def chances(home):
    rest = (1 - home) / 2
    return (home, rest, rest)


@pytest.fixture
def seeded(engine):  # noqa: F811
    clean_registry(engine)
    calendar(engine, *[row(k, s, f) for k, (s, f, _) in MATCHES.items()])
    PostgresModelRegistry(engine).add(
        [
            (version("m1-a", family="m1"), [LOSS]),
            (version("m3-a", family="m3", evaluation_sha256="3" * 64), [LOSS]),
        ]
    )
    PostgresPredictionStore(engine).publish(
        [
            published(engine, external=k, probabilities=chances(p))
            for k, (_, _, p) in MATCHES.items()
        ],
        write=True,
    )
    yield engine
    clean_registry(engine)


@pytest.fixture
def client(seeded):
    reader = create_read_engine(seeded.url.render_as_string(hide_password=False))
    app.dependency_overrides[dependencies.get_engine] = lambda: reader
    yield TestClient(app, base_url="http://127.0.0.1")
    app.dependency_overrides.clear()
    reader.dispose()


def read(client, split="validation", version_id="m1-a"):
    response = client.get(
        f"/api/v1/models/{version_id}/calibration", params={"split": split}
    )
    assert response.status_code == 200, response.text
    return response.json()


def home(body):
    return body["outcomes"][0]["bins"]


def test_bins_edges_and_exclusions(client):
    body = read(client)
    assert body["predictions"] == {
        "published": 8,
        "scored": 5,
        "awarded": 1,
        "not_finished": 2,
        "without_result": 0,
        "superseded": 0,
    }
    assert [b["n"] for b in home(body)] == [1, 1, 0, 1, 0, 0, 0, 1, 0, 1]
    # 0 won by the home side, 1 lost by it: both ends are counted.
    assert home(body)[0]["observed_frequency"] == 1.0
    assert home(body)[9]["observed_frequency"] == 0.0
    assert home(body)[1]["mean_predicted"] == 0.1
    assert home(body)[1]["observed_frequency"] == 0.0
    draws = body["outcomes"][1]["bins"]
    assert sum(b["n"] for b in draws) == 5
    assert home(body)[2]["mean_predicted"] is None
    assert body["as_of"] and body["source"] == ["api_football"]
    assert body["freshness"]["status"] == "stale"  # an unfinished match long past
    assert body["freshness"]["observed_at"] == body["as_of"]


def test_freshness_is_that_of_the_measured_matches(client, seeded):
    before = read(client)["as_of"]
    for external in (1005, 1007):
        calendar(seeded, row(external, "FT", (1, 0)), days=4)
    after = read(client)
    assert after["freshness"]["status"] == "closed" and after["as_of"] > before


def test_a_corrected_result_is_the_one_measured(client, seeded):
    assert home(read(client))[0]["observed_frequency"] == 1.0
    calendar(seeded, row(1000, "FT", (0, 3)), days=2)
    after = read(client)
    assert home(after)[0]["observed_frequency"] == 0.0
    assert after["outcomes"][2]["bins"][5]["observed_frequency"] == 1.0
    calendar(seeded, row(1000, "PST", (None, None)), days=3)
    assert read(client)["predictions"]["not_finished"] == 3


def test_splits_are_never_mixed_and_the_latest_cutoff_counts(client, seeded):
    _, kickoff = matches(seeded)[1001]
    later = published(
        seeded,
        external=1001,
        probabilities=chances(0.9),
        cutoff_at=kickoff - timedelta(minutes=5),
    )
    test = replace(
        published(seeded, external=1000, probabilities=chances(0.4)),
        block="test-2024-08",
        cutoff_at=matches(seeded)[1000][1] - timedelta(hours=3),
    )
    PostgresPredictionStore(seeded).publish([later, test], write=True)
    validation = read(client)
    assert validation["predictions"]["superseded"] == 1
    assert validation["predictions"]["published"] == 9
    assert validation["predictions"]["scored"] == 5
    assert home(validation)[9]["mean_predicted"] == pytest.approx(0.9)
    found = read(client, "test")
    assert found["predictions"]["published"] == 1
    assert [b["n"] for b in home(found)] == [0, 0, 0, 0, 1, 0, 0, 0, 0, 0]


def test_unpublished_and_unknown_versions(client):
    body = read(client, version_id="m3-a")
    assert body["availability"] == "not_published" and body["outcomes"] is None
    assert body["freshness"]["status"] == "unknown" and body["source"] == []
    assert read(client, "test")["availability"] == "not_published"
    response = client.get("/api/v1/models/nope/calibration?split=test")
    assert response.status_code == 404
