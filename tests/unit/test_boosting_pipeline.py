"""The files of `evaluate-boosting`, without a database."""

import csv
import json
import math
import re
from dataclasses import asdict

import pytest

from src.ml.boosting.evaluation import DEFAULT_BOOSTING_GRIDS
from src.ml.boosting.models import SEED
from src.pipelines.models import cli
from src.pipelines.models.boosting import write_boosting
from src.pipelines.models.report import two_value_note
from tests.synthetic_models import world
from tests.unit.test_boosting_walk import GRIDS
from tests.unit.test_model_pipeline import SCHEMA


def write(data, path, workers):
    return write_boosting(
        data, path / "out", path / "art", SCHEMA, GRIDS, workers=workers
    )


@pytest.fixture(scope="module")
def done(tmp_path_factory):
    data = world(leagues=("39",), first_fixture=9_000_000)
    path = tmp_path_factory.mktemp("boosting")
    return data, path, write(data, path, 2)


def test_the_outputs_and_their_manifest(done):
    data, path, manifest = done
    out = path / "out"
    content = manifest["content"]
    assert json.loads((out / "manifest.json").read_text("utf-8")) == manifest
    for name in ("log_loss.png", "calibration.png", "runtime.md", "report.md"):
        assert (out / name).stat().st_size > 0
    assert {p.name for p in out.glob("model_card_*")} == {
        "model_card_m5.md",
        "model_card_m6.md",
    }
    assert [s["candidate"] for s in content["decision"]["steps"]] == ["m5", "m6"]
    assert content["decision"]["steps"][0]["current"] == "m1"
    assert content["decision"]["choice"] in ("m1", "m5", "m6")
    assert {"xgboost", "lightgbm"} <= set(content["libraries"])
    assert content["seeds"]["model"] == SEED
    assert len(content["grids"]["xgboost"]) == len(GRIDS.xgboost)
    assert len(content["dataset_sha256"]) == len(content["model_source_sha256"]) == 64
    assert content["git"].keys() == {"commit", "dirty"}
    assert content["n"]["comparison"] == sum(
        m.split == "validation" for m in data.matches
    )
    models = {r["model"] for r in content["metrics"]}
    assert models == {"m0", "m1", "m5", "m6"}  # never the ablation
    assert {r["metric"] for r in content["metrics"] if r["model"] == "m5"} == {
        "log_loss",
        "brier",
        "log_loss_calibrated",
        "brier_calibrated",
    }
    assert "report.md" in content["outputs"]
    assert "runtime.md" not in content["outputs"]
    assert "artifacts/params/m6_all/comparison-2023-08.json" in content["outputs"]


def test_the_ablation_table_matches_the_stored_predictions(done):
    _, path, manifest = done
    with (path / "art" / "predictions.csv").open(encoding="utf-8") as file:
        rows = [r for r in csv.DictReader(file) if r["season"] == "2023"]
    rows = [r for r in rows if r["block"].startswith("comparison")]

    def loss(name):
        found = [
            float(r[{"H": "p_home", "D": "p_draw", "A": "p_away"}[r["result"]]])
            for r in rows
            if r["model"] == name
        ]
        return pytest.approx(-sum(map(math.log, found)) / len(found))

    ablation = manifest["content"]["ablation"]
    assert [row["model"] for row in ablation] == [
        "m5_elo",
        "m5",
        "m5_all",
        "m6_elo",
        "m6",
        "m6_all",
    ]
    for row in ablation:
        assert row["log_loss"]["value"] == loss(row["model"])
        if row["model"] in ("m5", "m6"):
            assert row["difference"] is None
        else:
            base = loss(row["model"][:2]).expected
            assert row["difference"]["value"] == pytest.approx(
                row["log_loss"]["value"] - base
            )


def test_the_report_states_its_limits_and_publishes_no_fixtures(done):
    data, path, manifest = done
    out = path / "out"
    report = (out / "report.md").read_text("utf-8")
    for text in (
        "Ablación",
        "sólo informativa",
        "borde de su grilla",
        "Regla de decisión",
        "Calibración",
        "2024/25",
        "apuestas",
        "runtime.md",
    ):
        assert text in report
    assert "## Goles" not in report
    published = report + json.dumps(manifest)
    published += "".join(p.read_text("utf-8") for p in out.glob("model_card_*"))
    assert "fixture_id" not in published
    assert not {str(m.fixture_id) for m in data.matches} & set(
        re.findall(r"\b\d{7}\b", published)
    )
    assert not {f"{m.kickoff:%Y-%m-%d}" for m in data.matches} & set(
        re.findall(r"\d{4}-\d{2}-\d{2}", published)
    )


def test_the_content_depends_on_neither_workers_nor_time(done, tmp_path):
    data, _, first = done
    second = write(data, tmp_path, 1)
    assert second["content_sha256"] == first["content_sha256"]


def test_it_does_not_share_folders_with_s05():
    parser = cli._parser()
    old = parser.parse_args(["evaluate"])
    new = parser.parse_args(["evaluate-boosting"])
    assert new.out != old.out and new.artifacts != old.artifacts
    assert old.out.name == old.artifacts.name == "models"


def test_the_command_reports_its_outcome(done, tmp_path, monkeypatch, capsys):
    from src.pipelines.models import boosting

    monkeypatch.setattr(cli, "run_with_engine", lambda _, action: action(None))
    monkeypatch.setattr(cli, "load_data", lambda *_: done[0])
    monkeypatch.setattr(
        boosting, "DEFAULT_BOOSTING_GRIDS", GRIDS
    )  # the full grids take minutes
    command = ["evaluate-boosting", "--out", str(tmp_path / "out")]
    assert cli.main([*command, "--artifacts", str(tmp_path)], settings=object()) == 0
    printed = capsys.readouterr().out
    assert "Comparación de boosting generada" in printed
    assert done[2]["content_sha256"] in printed


def test_the_note_about_two_valued_hyperparameters_follows_the_grid():
    both = (
        "En M5 y M6, la profundidad y el mínimo por hoja sólo tienen dos valores: "
        "cualquiera que se elija queda en un borde."
    )
    assert two_value_note(asdict(DEFAULT_BOOSTING_GRIDS)) == both

    def grid(depths, leaves):
        rows = [{"depth": d, "min_leaf": v} for d in depths for v in leaves]
        return {"xgboost": rows, "lightgbm": rows}

    assert two_value_note(grid((2, 3), (20, 40, 60))) == (
        "En M5 y M6, la profundidad sólo tiene dos valores: cualquiera que se "
        "elija queda en un borde."
    )
    assert two_value_note(grid((2, 3, 4), (20, 40, 60))) is None
