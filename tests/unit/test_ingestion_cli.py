"""CLI composition tests. No database, network or ledger is touched."""

import pytest
from pydantic import SecretStr
from sqlalchemy.exc import OperationalError

from src.config.settings import Settings
from src.pipelines.ingestion import cli

KEY = "synthetic-secret-key-123"
SECRET_URL = "postgresql+psycopg://synthetic:hunter2@127.0.0.1:1/football_test"


def settings(**overrides):
    values = {
        "database_url": SECRET_URL,
        "api_football_enabled": True,
        "api_football_key": SecretStr(KEY),
    }
    return Settings(_env_file=None, **(values | overrides))


class ReadOnlyStore:
    stored: list = []
    error: Exception | None = None

    def __init__(self, engine):
        pass

    def stored_params(self, provider, endpoint):
        if self.error:
            raise self.error
        return self.stored

    def start_run(self, *args):
        raise AssertionError("a run was created")


def forbidden(*args, **kwargs):
    raise AssertionError("provider or ledger was used")


@pytest.fixture(autouse=True)
def fakes(monkeypatch):
    monkeypatch.setattr(cli, "PostgresRawPayloadStore", ReadOnlyStore)
    monkeypatch.setattr(cli, "PostgresQuotaLedger", forbidden)
    monkeypatch.setattr(cli, "ApiFootballClient", forbidden)
    monkeypatch.setattr(ReadOnlyStore, "stored", [])
    monkeypatch.setattr(ReadOnlyStore, "error", None)


def run(capsys, *argv, **overrides):
    code = cli.main(list(argv), settings=settings(**overrides))
    output = capsys.readouterr()
    text = output.out + output.err
    assert KEY not in text and "hunter2" not in text
    return code, text


def test_dry_run_is_the_default_and_calls_nothing(capsys):
    code, text = run(capsys, "seasons", api_football_enabled=False)
    assert code == 0
    assert "Simulación" in text
    assert "Solicitudes que se usarían: 21" in text
    assert "premier_league 2024" in text


def test_dry_run_omits_stored_seasons(capsys, monkeypatch):
    monkeypatch.setattr(ReadOnlyStore, "stored", [{"league": 39, "season": 2024}])
    code, text = run(capsys, "seasons")
    assert code == 0 and "Solicitudes que se usarían: 20" in text
    assert "premier_league 2024" not in text


@pytest.mark.parametrize(
    "overrides,expected",
    [
        ({"api_football_enabled": False}, "API_FOOTBALL_ENABLED"),
        ({"api_football_key": SecretStr("")}, "API_FOOTBALL_KEY"),
        ({"api_football_key": SecretStr("   ")}, "API_FOOTBALL_KEY"),
    ],
)
def test_execute_requires_enabled_and_key(capsys, overrides, expected):
    code, text = run(capsys, "seasons", "--execute", **overrides)
    assert code == 2 and expected in text


def test_database_failure_has_a_short_message(capsys, monkeypatch):
    error = OperationalError("SELECT secret", {}, Exception(SECRET_URL))
    monkeypatch.setattr(ReadOnlyStore, "error", error)
    code, text = run(capsys, "seasons")
    assert code == 1
    assert "alembic upgrade head" in text and "SELECT" not in text


def test_unexpected_error_prints_only_its_class(capsys, monkeypatch):
    monkeypatch.setattr(ReadOnlyStore, "error", RuntimeError(KEY))
    code, text = run(capsys, "seasons")
    assert code == 1 and "RuntimeError" in text


def test_invalid_policy_is_a_configuration_error(capsys, tmp_path):
    code = cli.main(
        ["seasons"], settings=settings(), policy_path=tmp_path / "absent.yaml"
    )
    assert code == 2 and "policies" in capsys.readouterr().err


def test_import_of_a_missing_directory_is_a_configuration_error(capsys, tmp_path):
    code, _ = run(capsys, "import-local", "--dir", str(tmp_path / "absent"))
    assert code == 2
