"""Migration 0011, the opening ledger and test metrics. All data is synthetic."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from alembic import command
from sqlalchemy import inspect, text
from sqlalchemy.exc import DBAPIError

from src.adapters.db.model_registry import PostgresModelRegistry
from src.adapters.db.season_openings import PostgresOpeningLedger
from src.application.model_registry import RegistryError
from src.application.ports import ModelMetric, SeasonOpening
from src.application.season_openings import complete_opening, open_season
from tests.fake_registry import version
from tests.integration.test_quota_ledger import (
    database,  # noqa: F401  (fixture: guarded, migrated test database)
)
from tests.integration.test_registry_store import LOSS, clean_registry, execute

pytestmark = pytest.mark.integration

TEST_LOSS = ModelMetric("test", "all", "log_loss", 1.01, 1700, 0.99, 1.03)


@pytest.fixture
def engine(database):  # noqa: F811
    engine = database[0]
    clean_registry(engine)
    PostgresModelRegistry(engine).add([(version("m1-a"), [LOSS])])
    yield engine
    clean_registry(engine)


@pytest.fixture
def ledger(engine):
    return PostgresOpeningLedger(engine)


def request(setup="1" * 64, repeat_reason=None):
    return SeasonOpening("2024", "medir", "a" * 40, setup, "m1-a", repeat_reason)


def test_openings_and_their_results_round_trip(ledger):
    first = open_season(ledger, request())
    assert first.opening_id and first.opened_at and first.content_sha256 is None
    second = open_season(ledger, request("2" * 64, "cambio"))
    complete_opening(ledger, second, "c" * 64)
    found = ledger.history("2024")
    assert [o.opening_id for o in found] == [first.opening_id, second.opening_id]
    assert found[0] == first
    assert found[1].content_sha256 == "c" * 64
    assert found[1].repeat_reason == "cambio"
    assert ledger.history("2025") == []


def test_two_first_openings_at_once_cannot_both_count(ledger, monkeypatch):
    ready = Barrier(2)
    locked = ledger.locked

    def one(setup):
        ready.wait()
        try:
            return open_season(ledger, request(setup))
        except RegistryError:
            return None

    def slow(season):
        # The pause keeps both inside their transaction if nothing serialises them.
        class Slow:
            def __enter__(self):
                self.context = locked(season)
                transaction = self.context.__enter__()
                history = transaction.history

                def paused():
                    found = history()
                    transaction._connection.execute(text("SELECT pg_sleep(0.3)"))
                    return found

                transaction.history = paused
                return transaction

            def __exit__(self, *error):
                return self.context.__exit__(*error)

        return Slow()

    monkeypatch.setattr(ledger, "locked", slow)
    with ThreadPoolExecutor(2) as pool:
        found = list(pool.map(one, ("1" * 64, "2" * 64)))
    assert sum(o is not None for o in found) == 1
    assert len(ledger.history("2024")) == 1


@pytest.mark.parametrize("table", ["season_openings", "season_opening_results"])
@pytest.mark.parametrize("verb", ["UPDATE", "DELETE", "TRUNCATE"])
def test_the_ledger_is_append_only(engine, ledger, table, verb):
    complete_opening(ledger, open_season(ledger, request()), "c" * 64)
    statement = {
        "UPDATE": f"UPDATE ml.{table} SET opening_id = opening_id",
        "DELETE": f"DELETE FROM ml.{table}",
        "TRUNCATE": f"TRUNCATE ml.{table} CASCADE",
    }[verb]
    if table == "season_openings" and verb == "UPDATE":
        statement = "UPDATE ml.season_openings SET reason = 'otro'"
    with pytest.raises(DBAPIError, match="append-only"):
        execute(engine, statement)
    [found] = ledger.history("2024")
    assert found.reason == "medir" and found.content_sha256 == "c" * 64


def test_migration_0011_is_reversible_but_keeps_openings(
    engine, ledger, database  # noqa: F811
):
    config = database[1]
    open_season(ledger, request())
    with pytest.raises(RuntimeError, match="openings"):
        command.downgrade(config, "0010")
    clean_registry(engine)
    command.downgrade(config, "0010")
    tables = set(inspect(engine).get_table_names(schema="ml"))
    command.upgrade(config, "head")
    assert not tables & {"season_openings", "season_opening_results"}
    assert "model_versions" in tables
    assert {"season_openings", "season_opening_results"} <= set(
        inspect(engine).get_table_names(schema="ml")
    )


def test_test_metrics_are_added_once_and_never_overwritten(engine):
    registry = PostgresModelRegistry(engine)
    entries = {"m1-a": [TEST_LOSS]}
    assert registry.add_metrics(entries) == []
    assert registry.add_metrics(entries) == []
    other = {"m1-a": [ModelMetric("test", "all", "log_loss", 0.5, 10, None, None)]}
    assert registry.add_metrics(other) == ["m1-a"]
    assert registry.metrics("all", "log_loss", "test") == {"m1-a": TEST_LOSS}
    assert registry.metrics("all", "log_loss", "validation") == {"m1-a": LOSS}
