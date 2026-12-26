"""Migration 0012, publication and the two new read adapters. All data is synthetic."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import inspect, text
from sqlalchemy.exc import DBAPIError

from football_api import dependencies
from football_api.main import app
from src.adapters.db.model_registry import PostgresModelRegistry
from src.adapters.db.prediction_store import PostgresPredictionStore
from src.adapters.db.read_engine import create_read_engine
from src.application.model_registry import RegistryError, promote
from src.application.ports import ModelMetric, PublishedPrediction
from tests.fake_registry import version
from tests.fixture_rows import fixture_row
from tests.integration.test_gold_metrics import (
    calendar,
    engine,  # noqa: F401  (fixture: cleaned test database)
)
from tests.integration.test_quota_ledger import (
    database,  # noqa: F401  (fixture: guarded, migrated test database)
)
from tests.integration.test_registry_store import LOSS, clean_registry

pytestmark = pytest.mark.integration

EMPTY = ModelMetric("test", "new_teams", "log_loss", None, 0, None, None)
IDS = (
    "SELECT external_id, f.fixture_id, r.kickoff_at FROM silver.fixture_external_ids f "
    "JOIN silver.current_fixture_revisions r ON r.fixture_id = f.fixture_id"
)


@pytest.fixture
def seeded(engine):  # noqa: F811
    """A league match, a later one without prediction, and a cup match."""
    clean_registry(engine)
    calendar(engine, fixture_row(1000), fixture_row(1001, home=3, away=4))
    cup = fixture_row(2000, home=30, away=31)
    cup["league"]["name"] = "League 2"
    calendar(engine, cup, league=2)
    PostgresModelRegistry(engine).add(
        [
            (version("m1-a", family="m1"), [LOSS, EMPTY]),
            (version("m3-a", family="m3", evaluation_sha256="3" * 64), [LOSS]),
        ]
    )
    yield engine
    clean_registry(engine)


def matches(engine):  # noqa: F811
    with engine.connect() as connection:
        found = connection.execute(text(IDS)).all()
    return {int(row[0]): (row[1], row[2]) for row in found}


def published(engine, version_id="m1-a", external=1000, **changes):  # noqa: F811
    fixture_id, kickoff = matches(engine)[external]
    row = PublishedPrediction(
        fixture_id=fixture_id,
        league="39",
        season="2023",
        version_id=version_id,
        cutoff_at=kickoff - timedelta(hours=1),
        kickoff_at=kickoff,
        probabilities=(0.5, 0.3, 0.2),
        expected_goals=None,
        rho=None,
        matrix=None,
        tail=None,
        warnings=(),
        block="comparison-2023-08",
        params_sha256="b" * 64,
        from_registered_artifact=True,
        evaluation_sha256="a" * 64,
    )
    if version_id == "m3-a":
        row = replace(
            row,
            expected_goals=(1.5, 1.0),
            rho=-0.05,
            matrix=[[0.4, 0.2], [0.2, 0.1]],
            tail=0.1,
            warnings=("rho_clipped",),
        )
    return replace(row, **changes)


def count(engine):  # noqa: F811
    with engine.connect() as connection:
        return connection.execute(text("SELECT count(*) FROM ml.predictions")).scalar()


def test_publishing_is_idempotent_and_dry_runs_write_nothing(seeded):
    store = PostgresPredictionStore(seeded)
    rows = [published(seeded), published(seeded, "m3-a")]
    assert store.publish(rows, write=False) == 2 and count(seeded) == 0
    assert store.publish(rows, write=True) == 2 and count(seeded) == 2
    assert store.publish(rows, write=True) == 0 and count(seeded) == 2
    # Another run of the same numbers keeps the first provenance.
    again = [replace(r, evaluation_sha256="c" * 64) for r in rows]
    assert store.publish(again, write=True) == 0


def test_a_rehearsal_refuses_a_repeated_prediction(seeded):
    rows = [published(seeded), published(seeded)]
    with pytest.raises(RegistryError, match="repetida"):
        PostgresPredictionStore(seeded).publish(rows, write=False)


@pytest.mark.parametrize(
    "change",
    [
        {"probabilities": (0.4, 0.4, 0.2)},
        {"warnings": ("imputed_features",)},
        {"params_sha256": "c" * 64},
    ],
)
def test_a_stored_prediction_is_never_changed_nor_skipped_quietly(seeded, change):
    store = PostgresPredictionStore(seeded)
    store.publish([published(seeded)], write=True)
    rows = [published(seeded, "m3-a"), replace(published(seeded), **change)]
    with pytest.raises(RegistryError, match="distinta"):
        store.publish(rows, write=True)
    assert count(seeded) == 1


@pytest.mark.parametrize(
    "change",
    [
        {"league": "140"},
        {"season": "2022"},
        {"fixture_id": 10**12},
        # Same competition, another match: what a rebuilt database would give.
        {"kickoff_at": datetime(2023, 9, 1, 19, 0, tzinfo=UTC)},
    ],
)
def test_a_fixture_that_is_not_that_match_publishes_nothing(seeded, change):
    rows = [published(seeded, "m3-a"), replace(published(seeded), **change)]
    with pytest.raises(RegistryError, match="partido"):
        PostgresPredictionStore(seeded).publish(rows, write=True)
    assert count(seeded) == 0


@pytest.mark.parametrize(
    "change",
    [
        {"probabilities": (0.5, 0.3, 0.3)},
        {"probabilities": (1.2, -0.2, 0.0)},
        {"probabilities": (float("nan"), 0.5, 0.5)},
        {"expected_goals": (-1.0, 1.0)},
        {"expected_goals": (float("nan"), 1.0)},
        {"cutoff_at": None},
        {"version_id": "m9-a"},
        {"params_sha256": "short"},
        {"matrix": [[1.0]]},
    ],
)
def test_the_table_refuses_impossible_rows(seeded, change):
    row = published(seeded)
    if change == {"cutoff_at": None}:
        change = {"cutoff_at": row.kickoff_at}
    with pytest.raises(DBAPIError):
        PostgresPredictionStore(seeded).publish([replace(row, **change)], write=True)
    assert count(seeded) == 0


@pytest.mark.parametrize("verb", ["UPDATE", "DELETE", "TRUNCATE"])
def test_predictions_are_insert_only(seeded, verb):
    PostgresPredictionStore(seeded).publish([published(seeded)], write=True)
    statement = {
        "UPDATE": "UPDATE ml.predictions SET p_home = p_home",
        "DELETE": "DELETE FROM ml.predictions",
        "TRUNCATE": "TRUNCATE ml.predictions",
    }[verb]
    with pytest.raises(DBAPIError, match="append-only"):
        with seeded.begin() as connection:
            connection.execute(text(statement))
    assert count(seeded) == 1


def test_migration_0012_is_reversible_but_keeps_predictions(
    seeded, database  # noqa: F811
):
    config = database[1]
    PostgresPredictionStore(seeded).publish([published(seeded)], write=True)
    with pytest.raises(RuntimeError, match="predictions"):
        command.downgrade(config, "0011")
    clean_registry(seeded)
    command.downgrade(config, "0011")
    tables = set(inspect(seeded).get_table_names(schema="ml"))
    command.upgrade(config, "head")
    assert "predictions" not in tables and "season_openings" in tables
    assert "predictions" in inspect(seeded).get_table_names(schema="ml")


@pytest.fixture
def client(seeded):
    reader = create_read_engine(seeded.url.render_as_string(hide_password=False))
    app.dependency_overrides[dependencies.get_engine] = lambda: reader
    yield TestClient(app, base_url="http://127.0.0.1")
    app.dependency_overrides.clear()
    reader.dispose()


def test_predictions_over_http(seeded, client):
    old = fixture_row(1002, home=5, away=6, kickoff="2022-08-13T14:00:00+00:00")
    calendar(seeded, old)
    ids = {external: found[0] for external, found in matches(seeded).items()}

    def get(external, **params):
        response = client.get(
            f"/api/v1/fixtures/{ids[external]}/predictions", params=params
        )
        assert response.status_code == 200, response.text
        return response.json()

    assert get(1000)["unavailable_reason"] == "no_champion"
    earlier = published(seeded, "m3-a")
    later = replace(
        earlier,
        cutoff_at=earlier.cutoff_at + timedelta(minutes=30),
        probabilities=(0.2, 0.3, 0.5),
    )
    PostgresPredictionStore(seeded).publish(
        [published(seeded), later, earlier], write=True
    )
    promote(
        PostgresModelRegistry(seeded),
        "m1-a",
        "prueba",
        against_rule=False,
        check=lambda found: None,
    )
    elo = get(1000)["prediction"]
    assert elo["model_version"] == "m1-a" and elo["is_champion"] is True
    assert elo["probabilities"] == {"home": 0.5, "draw": 0.3, "away": 0.2}
    assert elo["expected_goals"] is None and elo["joint_distribution"] is None
    poisson = get(1000, model_version="m3-a")["prediction"]
    # Two cutoffs for one match: the later one.
    assert poisson["probabilities"]["home"] == 0.2
    assert poisson["joint_distribution"]["matrix"] == [[0.4, 0.2], [0.2, 0.1]]
    assert poisson["joint_distribution"]["tail"] == 0.1
    assert poisson["warnings"] == ["rho_clipped"]
    assert get(1001)["unavailable_reason"] == "not_published"
    assert get(1002)["unavailable_reason"] == "outside_published_period"
    assert get(2000)["unavailable_reason"] == "competition_not_modelled"
    for path in (
        "/api/v1/fixtures/999999999/predictions",
        f"/api/v1/fixtures/{ids[1000]}/predictions?model_version=nada",
        "/api/v1/models/nada/metrics",
    ):
        assert client.get(path).status_code == 404


def test_models_over_http(seeded, client):
    first = client.get("/api/v1/models", params={"limit": 1}).json()
    assert [m["id"] for m in first["items"]] == ["m1-a"]
    assert first["source"] == ["api_football"]
    assert first["freshness"]["status"] == "closed" and first["as_of"]
    params = {"limit": 1, "cursor": first["next_cursor"]}
    second = client.get("/api/v1/models", params=params).json()
    assert [m["id"] for m in second["items"]] == ["m3-a"]
    assert second["next_cursor"] is None
    [loss] = first["items"][0]["log_loss"]
    assert loss["split"] == "validation" and loss["value"] == LOSS.value

    body = client.get("/api/v1/models/m1-a/metrics").json()
    assert len(body["metrics"]) == 2
    params = {"split": "test", "segment": "new_teams"}
    [row] = client.get("/api/v1/models/m1-a/metrics", params=params).json()["metrics"]
    assert row["value"] is None and row["n"] == 0
    params = {"split": "test' OR '1'='1"}
    assert (
        client.get("/api/v1/models/m1-a/metrics", params=params).json()["metrics"] == []
    )
