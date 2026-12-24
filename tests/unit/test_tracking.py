"""`models track` on a small synthetic evaluation, in one clean process."""

import json
import os
import subprocess
import sys

import pytest

from src.config.settings import ROOT
from src.pipelines.manifest import sha256, write_manifest
from src.pipelines.models.tracking import (
    TrackingError,
    remember_run,
    track_evaluation,
    tracked_runs,
)

# Variables that would make mlflow disable telemetry by itself and hide a bug.
DISABLERS = ("PYTEST_CURRENT_TEST", "CI", "GITHUB_ACTIONS", "DO_NOT_TRACK", "TF_BUILD")
DEAD = "http://127.0.0.1:9"  # nothing listens: no request can leave

SCRIPT = """
import json, sys
from src.pipelines.models import cli

out, folder = sys.argv[1], sys.argv[2]
command = ["track", "--out", out, "--mlflow", folder]
assert cli.main(command) == 0
assert cli.main(command) == 0

import mlflow
from mlflow.telemetry.client import get_telemetry_client

client = mlflow.MlflowClient(mlflow.get_tracking_uri())
experiments = client.search_experiments()
runs = client.search_runs([e.experiment_id for e in experiments])
run = runs[0]
first = {
    "uri": mlflow.get_tracking_uri(),
    "files": sorted(a.path for a in client.list_artifacts(run.info.run_id)),
}
# A run cut short in the middle of its artifacts, then tried again.
log_artifact = mlflow.MlflowClient.log_artifact
logged = []


def cut(self, *arguments):
    if logged:
        raise KeyboardInterrupt
    logged.append(arguments)
    return log_artifact(self, *arguments)


mlflow.MlflowClient.log_artifact = cut
again = ["track", "--out", out, "--mlflow", folder + "-cut"]
try:
    cli.main(again)
except KeyboardInterrupt:
    pass
mlflow.MlflowClient.log_artifact = log_artifact
assert cli.main(again) == 0
other = mlflow.MlflowClient(mlflow.get_tracking_uri())
cut_runs = other.search_runs(
    [e.experiment_id for e in other.search_experiments()],
    order_by=["attributes.start_time ASC"],
)

print(json.dumps({
    "cut": [
        [r.info.status, len(other.list_artifacts(r.info.run_id))] for r in cut_runs
    ],
    "telemetry_off": get_telemetry_client() is None,
    "uri": first["uri"],
    "runs": [r.info.run_id for r in runs],
    "status": run.info.status,
    "params": run.data.params,
    "metrics": run.data.metrics,
    "files": first["files"],
}))
"""


def evaluation(out):
    out.mkdir()
    files = {
        "report.md": b"# reporte\n",
        "log_loss.png": b"not really a png",
        "model_card_m1.md": b"# m1\n",
    }
    for name, value in files.items():
        (out / name).write_bytes(value)
    metric = {"model": "m1", "segment": "all", "metric": "log_loss"}
    metric |= {"value": 0.98, "n": 10, "low": 0.9, "high": 1.1}
    empty = metric | {"segment": "new_teams", "value": None, "n": 0}
    empty |= {"low": None, "high": None}
    content = {
        "git": {"commit": "a" * 40, "dirty": False},
        "dataset_sha256": "b" * 64,
        "schema_sha256": "c" * 64,
        "model_source_sha256": "d" * 64,
        "feature_version": "pre_match-1",
        "hyperparameters": {"m1": {"k": 20.0}},
        "decision": {"choice": "m1", "steps": []},
        "metrics": [metric, empty],
        "outputs": {name: sha256(value) for name, value in files.items()}
        | {"artifacts/params/m1/comparison-2023-08.json": "e" * 64},
    }
    return write_manifest(out, content)


@pytest.fixture(scope="module")
def tracked(tmp_path_factory):
    path = tmp_path_factory.mktemp("tracking")
    manifest = evaluation(path / "out")
    env = {k: v for k, v in os.environ.items() if k not in DISABLERS}
    env = {k: v for k, v in env.items() if not k.startswith("MLFLOW_")}
    env |= {"MLFLOW_TRACKING_URI": f"{DEAD}/remote", "PYTHONIOENCODING": "utf-8"}
    env |= {"HTTP_PROXY": DEAD, "HTTPS_PROXY": DEAD}
    found = subprocess.run(
        [sys.executable, "-c", SCRIPT, str(path / "out"), str(path / "mlflow")],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=300,
    )
    assert found.returncode == 0, found.stderr[-3000:]
    lines = found.stdout.strip().splitlines()
    return path, manifest, json.loads(lines[-1]), lines


def test_telemetry_is_off_and_no_remote_server_is_used(tracked):
    path, _, seen, _ = tracked
    assert seen["telemetry_off"] is True
    assert seen["uri"].startswith("sqlite:///")
    assert seen["uri"].endswith("mlflow/mlflow.db")
    assert (path / "mlflow" / "mlflow.db").stat().st_size > 0


def test_one_finished_run_per_evaluation(tracked):
    path, manifest, seen, lines = tracked
    assert len(seen["runs"]) == 1 and seen["status"] == "FINISHED"
    run = seen["runs"][0]
    assert sum(run in line for line in lines[:-1]) == 2
    assert any("ya estaba" in line for line in lines[:-1])
    assert tracked_runs(path / "mlflow") == {manifest["content_sha256"]: run}


def test_it_logs_values_and_files_but_no_block_parameters(tracked):
    seen = tracked[2]
    assert seen["params"]["m1.k"] == "20.0"
    assert seen["params"]["dataset_sha256"] == "b" * 64
    assert seen["metrics"]["m1.all.log_loss"] == 0.98
    assert seen["metrics"]["m1.all.log_loss.low"] == 0.9
    assert seen["metrics"]["m1.new_teams.log_loss.n"] == 0
    assert "m1.new_teams.log_loss" not in seen["metrics"]
    assert seen["files"] == [
        "log_loss.png",
        "manifest.json",
        "model_card_m1.md",
        "report.md",
    ]


def test_an_interrupted_run_fails_and_a_retry_completes_one(tracked):
    partial, complete = tracked[2]["cut"]
    assert partial == ["FAILED", 1]
    assert complete == ["FINISHED", 4]


class Never:
    def log(self, run):
        raise AssertionError("nothing to log")


def test_a_damaged_run_index_is_said_and_never_replaced(tmp_path):
    assert tracked_runs(tmp_path) == {}
    remember_run(tmp_path, "a", "1")
    remember_run(tmp_path, "b", "2")
    assert tracked_runs(tmp_path) == {"a": "1", "b": "2"}
    assert [p.name for p in tmp_path.iterdir()] == ["runs.json"]
    (tmp_path / "runs.json").write_text('{"a": ', encoding="utf-8")
    with pytest.raises(TrackingError, match="runs.json"):
        remember_run(tmp_path, "c", "3")
    assert (tmp_path / "runs.json").read_text("utf-8") == '{"a": '


def test_an_altered_evaluation_is_not_logged(tmp_path):
    with pytest.raises(Exception, match="evaluate"):
        track_evaluation(Never(), tmp_path)
    evaluation(tmp_path / "out")
    (tmp_path / "out" / "report.md").write_bytes(b"other")
    with pytest.raises(TrackingError, match="hash"):
        track_evaluation(Never(), tmp_path / "out")
