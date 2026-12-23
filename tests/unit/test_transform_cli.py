"""Transform CLI composition tests. No database is touched."""

import pytest
from sqlalchemy.exc import OperationalError

from src.application.transform import TransformReport
from src.config.settings import Settings
from src.pipelines.transformation import cli

SECRET_URL = "postgresql+psycopg://synthetic:hunter2@127.0.0.1:1/football_test"


class FakeUseCase:
    report = TransformReport(1, 2, 3, 0, 4, 5)
    error: BaseException | None = None

    def __init__(self, *args):
        pass

    def execute(self, *args):
        if self.error:
            raise self.error
        return self.report


@pytest.fixture(autouse=True)
def fakes(monkeypatch):
    monkeypatch.setattr(cli, "TransformPayloads", FakeUseCase)
    monkeypatch.setattr(FakeUseCase, "error", None)


def run(capsys):
    settings = Settings(_env_file=None, database_url=SECRET_URL)
    code = cli.main(["fixtures"], settings=settings)
    output = capsys.readouterr()
    text = output.out + output.err
    assert "hunter2" not in text and "SELECT" not in text
    return code, text


def test_report_is_printed_in_spanish(capsys):
    code, text = run(capsys)
    assert code == 0
    assert (
        "Payloads procesados: 1. Partidos creados: 2. Revisiones agregadas: 3. "
        "En cuarentena: 0. Revisiones de mapeo: 4. Advertencias: 5." in text
    )


def test_anything_quarantined_exits_failed(capsys, monkeypatch):
    monkeypatch.setattr(FakeUseCase, "report", TransformReport(1, 0, 0, 1, 0, 0))
    code, text = run(capsys)
    assert code == 1 and "cuarentena" in text


@pytest.mark.parametrize(
    "error,expected",
    [
        (OperationalError("SELECT x", {}, Exception(SECRET_URL)), "Base de datos"),
        (RuntimeError(SECRET_URL), "Error inesperado: RuntimeError."),
        (KeyboardInterrupt(), "Interrumpido."),
    ],
)
def test_failures_have_short_messages(capsys, monkeypatch, error, expected):
    monkeypatch.setattr(FakeUseCase, "error", error)
    code, text = run(capsys)
    assert code == 1 and expected in text


def test_invalid_configuration_exits_two(capsys, monkeypatch):
    def broken():
        raise ValueError(SECRET_URL)

    monkeypatch.setattr(cli, "get_settings", broken)
    assert cli.main(["fixtures"]) == 2
    assert "hunter2" not in capsys.readouterr().err


@pytest.mark.parametrize(
    "command,expected",
    [
        ("fixtures", ["fixtures"]),
        ("injuries", ["fixtures", "injuries"]),
        ("details", ["fixtures", "details"]),
        ("all", ["fixtures", "injuries", "details", "metrics"]),
        ("metrics", ["metrics"]),
    ],
)
def test_pending_fixtures_always_go_first(monkeypatch, command, expected):
    """Otherwise good injuries and details would end in quarantine."""
    done = []
    monkeypatch.setattr(cli, "_run", lambda engine, name, step: done.append(name) or 0)
    monkeypatch.setattr(cli, "_run_metrics", lambda engine: done.append("metrics") or 0)
    settings = Settings(_env_file=None, database_url=SECRET_URL)
    assert cli.main([command], settings=settings) == 0
    assert done == expected
