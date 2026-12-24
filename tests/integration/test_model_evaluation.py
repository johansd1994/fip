"""The model commands on a test database. All data is synthetic."""

import csv
import json
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from src.adapters.db.gold_store import refresh_team_match_metrics
from src.adapters.db.model_registry import PostgresModelRegistry
from src.config.settings import Settings
from src.pipelines.features.build import build_features_table, load_schema
from src.pipelines.manifest import write_manifest
from src.pipelines.models import boosting, cli
from tests.fixture_rows import fixture_row
from tests.integration.test_gold_metrics import (
    CLEAN,
    calendar,
    engine,  # noqa: F401  (fixture: clean test database)
    query,
)
from tests.integration.test_quota_ledger import (
    database,  # noqa: F401  (fixture: guarded, migrated test database)
)
from tests.integration.test_registry_store import clean_registry
from tests.unit.test_boosting_walk import GRIDS

pytestmark = pytest.mark.integration

ROUNDS = 44  # August to June, so the tuning months exist
IDS = (
    "SELECT e.external_id, f.fixture_id FROM silver.fixtures f "
    "JOIN silver.fixture_external_ids e USING (fixture_id)"
)


def season_rows(season, sealed=None):
    rows = []
    for week in range(ROUNDS):
        kickoff = datetime(season, 8, 6, 14, tzinfo=UTC) + timedelta(weeks=week)
        pairs = (((1, 2), (3, 4)), ((1, 3), (4, 2)), ((4, 1), (2, 3)))[week % 3]
        for n, (home, away) in enumerate(pairs):
            score = sealed or ((week + n) % 4, (week * 2 + n) % 3)
            rows.append(
                fixture_row(
                    season * 100 + 2 * week + n,
                    home=home,
                    away=away,
                    fulltime=score,
                    kickoff=(kickoff + timedelta(hours=2 * n)).isoformat(),
                )
            )
    return rows


def seed(engine, sealed=(2, 1)):  # noqa: F811
    for season in (2022, 2023, 2024):
        rows = season_rows(season, sealed if season == 2024 else None)
        calendar(engine, *rows, season=season)
    refresh_team_match_metrics(engine)
    build_features_table(engine, load_schema())


@pytest.fixture
def settings(engine):  # noqa: F811
    return Settings(
        _env_file=None,
        database_url=engine.url.render_as_string(hide_password=False),
    )


def paths(root):
    return ["--out", str(root / "out"), "--artifacts", str(root / "art")]


def manifest(root):
    return json.loads((root / "out" / "manifest.json").read_text("utf-8"))


def predictions(root):
    with (root / "art" / "predictions.csv").open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def external(engine):  # noqa: F811
    return {int(r["external_id"]): r["fixture_id"] for r in query(engine, IDS)}


def test_evaluate_then_predict(engine, settings, tmp_path, capsys):  # noqa: F811
    seed(engine)
    assert cli.main(["evaluate", *paths(tmp_path)], settings=settings) == 0
    assert "Evaluación generada" in capsys.readouterr().out
    found = predictions(tmp_path)
    assert {r["season"] for r in found} == {"2022", "2023"}
    content = manifest(tmp_path)["content"]
    assert content["n"]["comparison"] == 2 * ROUNDS
    row = [r for r in found if r["model"] == "m3"][-1]
    command = ["predict", "--fixture-id", row["fixture_id"], "--model", "m3"]
    assert cli.main([*command, *paths(tmp_path)], settings=settings) == 0
    printed = capsys.readouterr().out
    for key in ("p_home", "p_draw", "p_away"):
        assert f"{float(row[key]):.6f}" in printed
    for text_ in ("Corte", "pre_match-1", "Masa omitida", "Marcadores"):
        assert text_ in printed
    default = ["predict", "--fixture-id", row["fixture_id"], *paths(tmp_path)]
    assert cli.main(default, settings=settings) == 0
    assert f"Modelo: {content['decision']['choice']}" in capsys.readouterr().out


@pytest.fixture
def small_grids(monkeypatch):
    """The full grids take minutes."""
    monkeypatch.setattr(boosting, "DEFAULT_BOOSTING_GRIDS", GRIDS)


def test_evaluate_boosting(
    engine, settings, small_grids, tmp_path, capsys  # noqa: F811
):
    seed(engine)
    assert cli.main(["evaluate-boosting", *paths(tmp_path)], settings=settings) == 0
    assert "Comparación de boosting generada" in capsys.readouterr().out
    assert {r["season"] for r in predictions(tmp_path)} == {"2022", "2023"}
    assert manifest(tmp_path)["content"]["n"]["comparison"] == 2 * ROUNDS


@pytest.mark.parametrize("command", ["evaluate", "evaluate-boosting"])
def test_sealed_results_cannot_change_the_evaluation(
    command, engine, settings, small_grids, tmp_path, capsys  # noqa: F811
):
    seed(engine, sealed=(7, 7))
    assert cli.main([command, *paths(tmp_path / "a")], settings=settings) == 0
    with engine.begin() as connection:
        connection.execute(text(CLEAN))
    seed(engine, sealed=(0, 3))
    assert cli.main([command, *paths(tmp_path / "b")], settings=settings) == 0
    first, second = manifest(tmp_path / "a"), manifest(tmp_path / "b")
    assert first["content_sha256"] == second["content_sha256"]
    assert (tmp_path / "a" / "art" / "predictions.csv").read_bytes() == (
        tmp_path / "b" / "art" / "predictions.csv"
    ).read_bytes()
    if command == "evaluate-boosting":
        return  # predict serves the S05 models only
    capsys.readouterr()
    sealed = external(engine)[2024_00]
    command = ["predict", "--fixture-id", str(sealed), *paths(tmp_path / "b")]
    assert cli.main(command, settings=settings) == 1
    output = capsys.readouterr()
    assert "desconocido" in output.err and output.out == ""


@pytest.fixture
def registry(engine):  # noqa: F811
    clean_registry(engine)
    yield PostgresModelRegistry(engine)
    clean_registry(engine)


def test_register_promote_predict_and_roll_back(
    engine, settings, registry, tmp_path, capsys  # noqa: F811
):
    seed(engine)
    assert cli.main(["evaluate", *paths(tmp_path)], settings=settings) == 0
    # The test tree is dirty, which registering refuses.
    content = manifest(tmp_path)["content"] | {"git": {"commit": "a", "dirty": False}}
    write_manifest(tmp_path / "out", content)
    row = [r for r in predictions(tmp_path) if r["model"] == "m1"][-1]
    root = ["--registry", str(tmp_path / "registry")]
    predict = ["predict", "--fixture-id", row["fixture_id"], *root]

    def run(*arguments):
        capsys.readouterr()
        code = cli.main(list(arguments), settings=settings)
        output = capsys.readouterr()
        return code, output.out + output.err

    assert "No hay un campeón" in run(*predict)[1]
    register = ["register", *paths(tmp_path), *root, "--mlflow", str(tmp_path)]
    assert run(*register)[0] == 0 and run(*register)[0] == 0
    ids = {v.family: v.version_id for v in registry.versions()}
    assert set(ids) == {"m0", "m1", "m2", "m3", "m4"}
    for name in ("m1", "m0"):
        promote = ["promote", "--version", ids[name], "--reason", "prueba"]
        code, printed = run(*promote, "--against-rule", *root)
        assert code == 0, printed
    assert run("rollback", "--reason", "volver", *root)[0] == 0
    code, printed = run(*predict)
    assert code == 0 and f"Versión: {ids['m1']}" in printed
    for key in ("p_home", "p_draw", "p_away"):
        assert f"{float(row[key]):.6f}" in printed
    code, printed = run("list")
    assert code == 0 and "campeón" in printed and "vuelta atrás" in printed


def test_cli_errors(engine, settings, tmp_path, capsys):  # noqa: F811
    seed(engine)
    command = ["predict", "--fixture-id", "1", *paths(tmp_path)]
    assert cli.main(command, settings=settings) == 1
    assert "evaluate" in capsys.readouterr().err
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE gold.match_features"))
    assert cli.main(["evaluate", *paths(tmp_path)], settings=settings) == 1
    assert "build" in capsys.readouterr().err
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE gold.team_match_metrics"))
    assert cli.main(["evaluate", *paths(tmp_path)], settings=settings) == 1
    assert "metrics" in capsys.readouterr().err
    assert not (tmp_path / "out" / "manifest.json").exists()
