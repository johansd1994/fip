"""Local experiment history in MLflow. PostgreSQL, not this, decides the champion.

mlflow is imported only here and only when a run is logged: its first import
takes about 20 s.
"""

import logging
import os
from pathlib import Path
from time import time
from typing import Any

from src.application.ports import EvaluationRun

_EXPERIMENT = "fip-pre-match"
_OFF = {
    "MLFLOW_DISABLE_TELEMETRY": "true",
    "DO_NOT_TRACK": "true",
    "MLFLOW_DISABLE_AGENT_HINT": "1",
}
_BATCH = 1000  # metrics per request


def _import_mlflow() -> Any:
    """No telemetry, and no setting from the environment: it could be remote."""
    for name in [n for n in os.environ if n.startswith("MLFLOW_")]:
        del os.environ[name]
    os.environ.update(_OFF)
    import mlflow

    for name in ("mlflow", "alembic"):  # silence the database setup
        logging.getLogger(name).setLevel(logging.ERROR)
    return mlflow


class MlflowRunStore:
    def __init__(self, folder: Path) -> None:
        self._folder = folder.resolve()

    def log(self, run: EvaluationRun) -> tuple[str, bool]:
        mlflow = _import_mlflow()
        self._folder.mkdir(parents=True, exist_ok=True)
        uri = f"sqlite:///{(self._folder / 'mlflow.db').as_posix()}"
        mlflow.set_tracking_uri(uri)
        client = mlflow.MlflowClient(tracking_uri=uri, registry_uri=uri)
        experiment = client.get_experiment_by_name(_EXPERIMENT)
        experiment_id = (
            experiment.experiment_id
            if experiment
            else client.create_experiment(
                _EXPERIMENT, artifact_location=(self._folder / "files").as_uri()
            )
        )
        found = client.search_runs(
            [experiment_id],
            filter_string=(
                f"tags.evaluation_sha256 = '{run.evaluation_sha256}' "
                "and attributes.status = 'FINISHED'"
            ),
        )
        if found:
            return found[0].info.run_id, False
        run_id = client.create_run(
            experiment_id,
            tags={"evaluation_sha256": run.evaluation_sha256},
            run_name=run.evaluation_sha256[:12],
        ).info.run_id
        status = "FAILED"
        try:
            now = int(time() * 1000)
            metrics = [
                mlflow.entities.Metric(key, value, now, 0)
                for key, value in run.metrics.items()
            ]
            for start in range(0, len(metrics), _BATCH):
                client.log_batch(run_id, metrics=metrics[start : start + _BATCH])
            for key, value in run.params.items():
                client.log_param(run_id, key, value)
            for path in run.files:
                client.log_artifact(run_id, str(path))
            status = "FINISHED"
        finally:
            client.set_terminated(run_id, status)
        return run_id, True
