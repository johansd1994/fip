"""Migration 0010 and the PostgreSQL model registry. All data is synthetic."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from time import sleep

import pytest
from alembic import command
from sqlalchemy import inspect, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from src.adapters.db.model_registry import PostgresModelRegistry
from src.application.model_registry import RegistryError, promote, rollback
from src.application.ports import ModelMetric, ModelState, PromotionKind
from tests.database_name import require_test_database
from tests.fake_registry import version
from tests.integration.test_quota_ledger import (
    database,  # noqa: F401  (fixture: guarded, migrated test database)
)

pytestmark = pytest.mark.integration

TABLES = ("model_metrics", "model_promotions", "model_versions")
# Append-only tables: only a test may clear them, with the triggers off.
HISTORY = (
    "upcoming_cards",
    "upcoming_predictions",
    "live_predictions",
    "predictions",
    "season_opening_results",
    "season_openings",
    "model_promotions",
)
LOSS = ModelMetric("validation", "all", "log_loss", 0.98, 1752, 0.96, 1.0)
CLEAN = (
    *(f"ALTER TABLE ml.{t} DISABLE TRIGGER USER" for t in HISTORY),
    f"TRUNCATE {', '.join(f'ml.{t}' for t in HISTORY)}, "
    "ml.model_metrics, ml.model_versions",
    *(f"ALTER TABLE ml.{t} ENABLE TRIGGER USER" for t in HISTORY),
)


def clean_registry(engine):
    require_test_database(engine.url.database)
    with engine.begin() as connection:
        for statement in CLEAN:
            connection.execute(text(statement))


@pytest.fixture
def engine(database):  # noqa: F811
    engine = database[0]
    clean_registry(engine)
    yield engine
    clean_registry(engine)


@pytest.fixture
def registry(engine):
    registry = PostgresModelRegistry(engine)
    names = ("a", "b", "c")
    registry.add(
        [
            (version(name, evaluation_sha256=name.ljust(64, "0")), [LOSS])
            for name in names
        ]
    )
    return registry


def execute(engine, statement):
    with engine.begin() as connection:
        connection.execute(text(statement))


def champions(registry):
    return [v.version_id for v in registry.versions() if v.state == "champion"]


def crown(registry, name):
    return promote(
        registry, name, "motivo", against_rule=False, check=lambda found: None
    )


def test_versions_and_metrics_round_trip_once(registry):
    found = {v.version_id: v for v in registry.versions()}
    assert set(found) == {"a", "b", "c"}
    stored = found["a"]
    assert stored.state is ModelState.CANDIDATE and stored.created_at is not None
    expected = version("a", evaluation_sha256="a".ljust(64, "0"))
    assert stored.hyperparameters == expected.hyperparameters
    assert stored.artifact_sha256 == expected.artifact_sha256
    assert registry.metrics("all", "log_loss", "validation")["a"] == LOSS
    assert registry.champion("result_90", "pre_match") is None
    assert registry.add([(expected, [LOSS])]) == []
    assert len(registry.versions()) == 3


def test_a_later_registration_only_adds_the_mlflow_run(registry):
    for run in ("run-1", "run-2"):
        again = version("a", evaluation_sha256="a".ljust(64, "0"), mlflow_run_id=run)
        assert registry.add([(again, [LOSS])]) == []
    found = {v.version_id: v.mlflow_run_id for v in registry.versions()}
    assert found == {"a": "run-1", "b": None, "c": None}


def test_a_failed_insert_leaves_no_row(registry, engine):
    bad = ModelMetric("validation", "all", "brier", 0.5, -1, None, None)
    with pytest.raises(IntegrityError):
        registry.add([(version("d"), [LOSS]), (version("e"), [bad])])
    assert {v.version_id for v in registry.versions()} == {"a", "b", "c"}


def test_promotion_rollback_and_history(registry):
    crown(registry, "a")
    crown(registry, "b")
    assert champions(registry) == ["b"]
    back = rollback(registry, "volver", check=lambda found: None)
    assert back.version_id == "a" and champions(registry) == ["a"]
    history = registry.history("result_90", "pre_match")
    assert [(c.previous_version_id, c.version_id) for c in history] == [
        (None, "a"),
        ("a", "b"),
        ("b", "a"),
    ]
    assert history[-1].kind is PromotionKind.ROLLBACK
    assert history[-1].reason == "volver" and history[-1].promoted_at is not None


def test_a_failed_check_leaves_the_champion(registry):
    crown(registry, "a")

    def refuse(found):
        raise RegistryError("roto")

    with pytest.raises(RegistryError):
        promote(registry, "b", "motivo", against_rule=False, check=refuse)
    assert champions(registry) == ["a"]
    assert len(registry.history("result_90", "pre_match")) == 1


def test_two_promotions_at_once_are_serialised(registry):
    ready = Barrier(2)

    def one(name):
        ready.wait()
        # The pause keeps both inside their transaction if nothing serialises them.
        return promote(
            registry,
            name,
            "motivo",
            against_rule=False,
            check=lambda found: sleep(0.3),
        )

    with ThreadPoolExecutor(2) as pool:
        list(pool.map(one, ("a", "b")))
    first, second = registry.history("result_90", "pre_match")
    assert first.previous_version_id is None
    assert second.previous_version_id == first.version_id
    assert champions(registry) == [second.version_id]


def test_the_database_allows_one_champion(registry, engine):
    crown(registry, "a")
    with pytest.raises(IntegrityError, match="one_champion"):
        execute(
            engine,
            "UPDATE ml.model_versions SET state = 'champion' WHERE version_id = 'b'",
        )


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE ml.model_promotions SET reason = 'otro'",
        "DELETE FROM ml.model_promotions",
        "TRUNCATE ml.model_promotions",
    ],
)
def test_the_history_is_append_only(registry, engine, statement):
    crown(registry, "a")
    with pytest.raises(DBAPIError, match="append-only"):
        execute(engine, statement)
    assert len(registry.history("result_90", "pre_match")) == 1


def test_migration_0010_is_reversible_but_keeps_history(
    registry, engine, database  # noqa: F811
):
    config = database[1]
    crown(registry, "a")
    with pytest.raises(RuntimeError, match="history"):
        command.downgrade(config, "0009")
    clean_registry(engine)
    command.downgrade(config, "0009")
    try:
        assert "ml" not in inspect(engine).get_schema_names()
    finally:
        command.upgrade(config, "head")
    assert set(TABLES) <= set(inspect(engine).get_table_names(schema="ml"))
