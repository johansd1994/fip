"""The guards of the live command. No database is reached."""

from contextlib import nullcontext

import pytest

from src.config.settings import Settings
from src.pipelines.live import cli

# Port 1: a connection attempt would fail rather than reach anything.
SETTINGS = Settings(
    _env_file=None, database_url="postgresql+psycopg://x@127.0.0.1:1/guard_test"
)


@pytest.mark.parametrize("speed", ["inf", "nan", "0", "-1"])
def test_the_speed_is_finite_and_positive(speed, monkeypatch, capsys):
    monkeypatch.setattr(cli, "run_with_engine", lambda *_: pytest.fail("ran"))
    assert cli.main(["replay", "--speed", speed], settings=SETTINGS) == 2
    assert "--speed debe ser un número finito y mayor que cero." in (
        capsys.readouterr().err
    )


class Elsewhere:
    """An engine whose server says it opened another database."""

    def __init__(self):
        self.statements = []

    def connect(self):
        return nullcontext(self)

    def execute(self, statement, *_):
        self.statements.append(str(statement))
        return self

    def scalar_one(self):
        return "not_for_tests"


def test_replay_checks_the_database_the_server_opened(monkeypatch, capsys):
    engine = Elsewhere()
    monkeypatch.setattr(cli, "run_with_engine", lambda _, action: action(engine))
    assert cli.main(["replay"], settings=SETTINGS) == 2
    assert "_test" in capsys.readouterr().err
    assert engine.statements == ["SELECT current_database()"]
