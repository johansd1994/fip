"""Evaluation outputs and single predictions, without a database."""

import csv
import json
import math
import re
import shutil
from dataclasses import replace

import pytest

from src.analytics.cohort import SealedSeason
from src.domain.features import FeatureRequest
from src.pipelines.features.build import load_schema
from src.pipelines.manifest import write_manifest
from src.pipelines.models import cli
from src.pipelines.models.artifacts import model_source_sha256
from src.pipelines.models.cli import blocks_with_fallback
from src.pipelines.models.data import assemble
from src.pipelines.models.evaluate import write_evaluation
from src.pipelines.models.predict import (
    PredictionError,
    predict_fixture,
    version_warnings,
)
from src.pipelines.models.report import grid_edges
from tests.synthetic_models import inputs, world
from tests.unit.test_walk import GRIDS

SCHEMA = load_schema()
NAMES = ("m0", "m1", "m2", "m3", "m4")


def write(data, path):
    return write_evaluation(data, path / "out", path / "art", SCHEMA, GRIDS)


def copy(done, target):
    """A finished run to break, without paying for another one."""
    shutil.copytree(done[1], target, dirs_exist_ok=True)
    return done[0]


def predict(data, path, fixture, model=None):
    return predict_fixture(data, path / "out", path / "art", SCHEMA, fixture, model)


def rows(path):
    with (path / "art" / "predictions.csv").open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


@pytest.fixture(scope="module")
def done(tmp_path_factory):
    # Seven digits: a fixture id cannot be mistaken for a count in the report.
    data = world(leagues=("39",), first_fixture=9_000_000)
    path = tmp_path_factory.mktemp("models")
    return data, path, write(data, path)


def test_the_outputs_and_their_manifest(done):
    data, path, manifest = done
    out = path / "out"
    content = manifest["content"]
    assert json.loads((out / "manifest.json").read_text("utf-8")) == manifest
    assert "generated_at" not in content
    for name in ("report.md", "log_loss.png", "calibration.png"):
        assert (out / name).stat().st_size > 0
    for name in NAMES:
        card = (out / f"model_card_{name}.md").read_text("utf-8")
        assert "Limitaciones" in card and "n = " in card
    assert content["decision"]["choice"] in NAMES
    assert len(content["decision"]["steps"]) == 4
    assert content["seeds"] == {"bootstrap": 42, "replicates": 1000}
    assert set(content["libraries"]) == {
        "python",
        "numpy",
        "scipy",
        "scikit-learn",
        "matplotlib",
    }
    assert content["schema_sha256"] == SCHEMA.source_sha256
    assert len(content["dataset_sha256"]) == 64
    assert len(content["tuning_grid"]["m2"]) == len(GRIDS.poisson)
    assert content["n"]["comparison"] == sum(
        m.split == "validation" for m in data.matches
    )
    assert "report.md" in content["outputs"]
    assert "artifacts/predictions.csv" in content["outputs"]
    assert "artifacts/params/m3/comparison-2023-08.json" in content["outputs"]


def metric(content, model, segment, name):
    (row,) = [
        r
        for r in content["metrics"]
        if (r["model"], r["segment"], r["metric"]) == (model, segment, name)
    ]
    return row


def test_the_manifest_holds_the_metrics_as_data(done):
    data, path, manifest = done
    content = manifest["content"]
    validation = [m for m in data.matches if m.split == "validation"]
    for name in NAMES:
        for segment in ("all", "39", "new_teams"):
            for kind in ("log_loss", "brier"):
                row = metric(content, name, segment, kind)
                assert set(row) == {
                    "model",
                    "segment",
                    "metric",
                    "value",
                    "n",
                    "low",
                    "high",
                }
        assert metric(content, name, "all", "log_loss")["n"] == len(validation)
        assert metric(content, name, "all", "brier_calibrated")["value"] > 0
        assert metric(content, name, "all", "log_loss_calibrated")["low"] > 0
    goals = {r["model"] for r in content["metrics"] if r["metric"] == "goals_mae"}
    assert goals == {"m0", "m2", "m3"}
    assert metric(content, "m2", "all", "goals_rmse")["n"] == 2 * len(validation)
    found = [r for r in rows(path) if r["model"] == "m1"]
    found = [r for r in found if r["block"].startswith("comparison")]
    column = {"H": "p_home", "D": "p_draw", "A": "p_away"}
    loss = -sum(math.log(float(r[column[r["result"]]])) for r in found) / len(found)
    assert metric(content, "m1", "all", "log_loss")["value"] == pytest.approx(loss)


def test_the_report_states_its_limits_and_publishes_no_fixtures(done):
    _, path, manifest = done
    report = (path / "out" / "report.md").read_text("utf-8")
    for text in ("medio año", "2024/25", "apuestas", "sin calibrar", "dos pasos"):
        assert text in report
    published = report + json.dumps(manifest)
    published += "".join(
        (path / "out" / f"model_card_{n}.md").read_text("utf-8") for n in NAMES
    )
    assert "fixture_id" not in published
    ids = {str(m.fixture_id) for m in done[0].matches}
    assert not ids & set(re.findall(r"\b\d{7}\b", published))
    days = {f"{m.kickoff:%Y-%m-%d}" for m in done[0].matches}
    assert not days & set(re.findall(r"\d{4}-\d{2}-\d{2}", published))


def test_a_prediction_warns_when_the_model_code_or_the_libraries_changed():
    content = {
        "git": {"commit": "a", "dirty": False},
        "model_source_sha256": "x",
        "libraries": {"python": "3.12.1", "numpy": "2.0", "matplotlib": "3.9"},
    }
    now = {"python": "3.12.1", "numpy": "2.0"}
    clean = {"commit": "b", "dirty": False}  # another commit alone says nothing
    assert version_warnings(content, clean, now, "x") == []
    assert version_warnings(content, clean, now, "y") == [
        "el código de los modelos cambió desde la evaluación"
    ]
    assert version_warnings(content, {**clean, "dirty": True}, now, "x") == [
        "hay cambios sin commit en el árbol actual"
    ]
    dirty = {**content, "git": {"commit": "a", "dirty": True}}
    assert version_warnings(dirty, clean, now, "x") == [
        "la evaluación se hizo con cambios sin commit"
    ]
    changed = version_warnings(content, clean, {**now, "numpy": "2.1"}, "x")
    assert changed == ["otra versión de numpy (2.0 en la evaluación, 2.1 ahora)"]


def test_the_model_source_hash_follows_only_the_model_code(tmp_path):
    for name in (
        "src/ml/a.py",
        "src/domain/features.py",
        "src/pipelines/models/data.py",
        "src/pipelines/models/report.py",
    ):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_bytes(b"one\n")
    first = model_source_sha256(tmp_path)
    (tmp_path / "src/pipelines/models/report.py").write_bytes(b"two\n")
    (tmp_path / "src/ml/a.py").write_bytes(b"one\r\n")  # line endings are not code
    assert model_source_sha256(tmp_path) == first
    for name in (
        "src/ml/a.py",
        "src/domain/features.py",
        "src/pipelines/models/data.py",
    ):
        (tmp_path / name).write_bytes(b"two\n")
        assert model_source_sha256(tmp_path) != first
        (tmp_path / name).write_bytes(b"one\n")
    (tmp_path / "src/ml/new.py").write_bytes(b"")
    assert model_source_sha256(tmp_path) != first


def printed_prediction(done, monkeypatch, capsys, out):
    """The text of `predict`, with the data served without a database."""
    data, path, _ = done
    monkeypatch.setattr(cli, "run_with_engine", lambda _, action: action(None))
    monkeypatch.setattr(cli, "load_data", lambda *_: data)
    command = ["predict", "--fixture-id", str(data.matches[-1].fixture_id)]
    command += ["--out", str(out), "--artifacts", str(path / "art")]
    assert cli.main(command, settings=object()) == 0
    return capsys.readouterr().out


def test_predict_prints_the_version_warnings(done, tmp_path, monkeypatch, capsys):
    manifest = done[2]
    content = manifest["content"]
    assert content["model_source_sha256"] == model_source_sha256()
    monkeypatch.setattr(cli, "git_state", lambda: {"commit": "z", "dirty": False})
    out = done[1] / "out"
    printed = printed_prediction(done, monkeypatch, capsys, out)
    assert "el código de los modelos" not in printed
    monkeypatch.setattr(cli, "model_source_sha256", lambda: "other")
    printed = printed_prediction(done, monkeypatch, capsys, out)
    assert "Aviso de versión: " in printed
    assert "el código de los modelos cambió desde la evaluación" in printed

    old = {k: v for k, v in content.items() if k != "model_source_sha256"}
    write_manifest(tmp_path, old)  # as S05 wrote it
    printed = printed_prediction(done, monkeypatch, capsys, tmp_path)
    assert "no guardó el hash del código de los modelos" in printed


def test_the_report_names_hyperparameters_at_the_edge_of_their_grid(done):
    grid = [
        {"hyperparameters": {"k": k, "home": h, "fixed": 1.0}}
        for k in (10.0, 20.0, 30.0)
        for h in (0.0, 50.0)
    ]
    assert grid_edges({"k": 20.0, "home": 50.0, "fixed": 1.0}, grid) == ["home"]
    assert grid_edges({"k": 10.0, "home": 0.0, "fixed": 1.0}, grid) == ["k", "home"]
    report = (done[1] / "out" / "report.md").read_text("utf-8")
    assert "borde de su grilla" in report


def test_predict_equals_the_evaluation(done):
    data, path, manifest = done
    chosen = manifest["content"]["decision"]["choice"]
    found = rows(path)
    for row in found[:: len(found) // 25]:
        fixture = int(row["fixture_id"])
        result = predict(data, path, fixture, row["model"])
        p = result.prediction.probabilities
        assert [repr(v) for v in p] == [row["p_home"], row["p_draw"], row["p_away"]]
        if row["block"].startswith("comparison"):
            assert repr(result.calibrated[0]) == row["cal_home"]
        else:
            assert result.calibrated is None and row["cal_home"] == ""
    assert predict(data, path, int(found[0]["fixture_id"])).model == chosen


def test_predict_refuses_what_it_cannot_serve(done):
    data, path, _ = done
    with pytest.raises(PredictionError, match="desconocido"):
        predict(data, path, 10**9)
    first = data.matches[0]  # August 2022: before any block
    with pytest.raises(PredictionError, match="sin modelo entrenado"):
        predict(data, path, first.fixture_id)
    changed = world(leagues=("39",), seed=2)
    with pytest.raises(PredictionError, match="cambiaron"):
        predict(changed, path, data.matches[-1].fixture_id)
    with pytest.raises(PredictionError, match="evaluate"):
        predict(data, path / "nothing", data.matches[-1].fixture_id)


def test_predict_checks_the_parameter_hashes(done, tmp_path):
    data = copy(done, tmp_path)
    fixture = data.matches[-1].fixture_id
    block = f"comparison-{data.matches[-1].kickoff:%Y-%m}"
    params = tmp_path / "art" / "params" / "m0" / f"{block}.json"
    params.write_text(params.read_text("utf-8") + " ", encoding="utf-8")
    with pytest.raises(PredictionError, match="hash"):
        predict(data, tmp_path, fixture, "m0")
    manifest = tmp_path / "out" / "manifest.json"
    manifest.write_text(
        manifest.read_text("utf-8").replace('"choice": "m', '"choice": "x'), "utf-8"
    )
    with pytest.raises(PredictionError, match="manifest"):
        predict(data, tmp_path, fixture)


@pytest.mark.parametrize("text", ["[]", "{}", '{"content": {}}', "null"])
def test_predict_rejects_a_manifest_with_another_structure(done, tmp_path, text):
    (tmp_path / "manifest.json").write_text(text, encoding="utf-8")
    with pytest.raises(PredictionError, match="evaluate"):
        predict_fixture(done[0], tmp_path, tmp_path, SCHEMA, 1)


def test_fallbacks_are_counted_once_per_model_and_block():
    records = [
        {"model": "m2", "block": "a", "league": "39", "reason": "x"},
        {"model": "m2", "block": "a", "reason": "total", "n": 4},
        {"model": "m3", "block": "a", "reason": "x"},
    ]
    assert blocks_with_fallback(records) == 2


def test_two_runs_give_the_same_content_hash(done, tmp_path):
    data, path, first = done
    second = write(data, tmp_path)
    assert first["content_sha256"] == second["content_sha256"]
    for name in first["content"]["outputs"]:
        folder, _, rest = name.partition("/")
        a, b = (
            (root / "art" / rest) if folder == "artifacts" else (root / "out" / name)
            for root in (path, tmp_path)
        )
        assert a.read_bytes() == b.read_bytes(), name


def test_an_interrupted_run_leaves_no_manifest(done, tmp_path):
    data = copy(done, tmp_path)
    (tmp_path / "out" / "report.md").unlink()
    (tmp_path / "out" / "report.md").mkdir()
    with pytest.raises(OSError):
        write(data, tmp_path)
    assert not (tmp_path / "out" / "manifest.json").exists()


def test_a_sealed_season_is_rejected_before_it_is_used():
    stored = inputs()
    last = stored.requests[-1]
    sealed = FeatureRequest(
        10**6, last.home, last.away, last.league, "2024", last.kickoff
    )
    with pytest.raises(SealedSeason):
        assemble(
            replace(stored, requests=[*stored.requests, sealed]),
            [],
            {},
            {},
            SCHEMA.active,
        )
