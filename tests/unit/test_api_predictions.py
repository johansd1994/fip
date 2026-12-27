"""Predictions and models over HTTP, with fake ports. All data is synthetic."""

import os
import subprocess
import sys

import pytest

from src.config.settings import ROOT
from tests.fake_queries import NOW, model, stored_prediction
from tests.unit.test_api import client, error_of, fake  # noqa: F401  (fixtures)

PATH = "/api/v1/fixtures/5/predictions"


def test_the_champion_answers_by_default(client, fake):  # noqa: F811
    body = client.get(PATH).json()
    assert body["fixture_id"] == 5 and body["unavailable_reason"] is None
    found = body["prediction"]
    assert found["model_version"] == "m2-sintetico" and found["is_champion"] is True
    assert found["probabilities"] == {"home": 0.5, "draw": 0.3, "away": 0.2}
    assert found["expected_goals"] == {"home": 1.5, "away": 1.0}
    assert found["expected_goals_unavailable_reason"] is None
    assert found["joint_distribution"] == {
        "model_version": "m2-sintetico",
        "family": "m2",
        "rho": -0.05,
        "matrix": [[0.4, 0.2], [0.2, 0.1]],
        "tail": 0.1,
    }
    assert found["joint_distribution_unavailable_reason"] is None
    assert found["cutoff_at"] == "2023-08-12T13:00:00Z"
    assert found["evaluation_split"] == "validation"
    assert found["feature_version"] == "pre_match-1"
    assert found["warnings"] == []
    assert found["provenance"] == {
        "block": "comparison-2023-08",
        "evaluation_sha256": "a" * 64,
        "params_sha256": "b" * 64,
        "from_registered_artifact": True,
    }
    assert fake.calls == [("fixture_prediction", 5, None)]


def test_another_version_without_goals(client, fake):  # noqa: F811
    fake.predictions["m1-sintetico"] = stored_prediction(
        "m1-sintetico",
        "m1",
        block="test-2024-08",
        expected_goals=None,
        rho=None,
        matrix=None,
        tail=None,
        warnings=("imputed_features",),
        from_registered_artifact=False,
    )
    found = client.get(PATH, params={"model_version": "m1-sintetico"}).json()
    found = found["prediction"]
    assert found["is_champion"] is False and found["evaluation_split"] == "test"
    assert found["expected_goals"] is None and found["joint_distribution"] is None
    reason = "model_does_not_estimate_goals"
    assert found["expected_goals_unavailable_reason"] == reason
    assert found["joint_distribution_unavailable_reason"] == reason
    assert found["warnings"] == ["imputed_features"]
    assert found["provenance"]["from_registered_artifact"] is False


def test_goals_without_a_score_matrix(client, fake):  # noqa: F811
    fake.predictions["m2-sintetico"] = stored_prediction(
        rho=None, matrix=None, tail=None
    )
    found = client.get(PATH).json()["prediction"]
    assert found["expected_goals"] == {"home": 1.5, "away": 1.0}
    assert found["joint_distribution"] is None
    reason = found["joint_distribution_unavailable_reason"]
    assert reason == "model_without_score_matrix"


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"competition": "2"}, "competition_not_modelled"),
        ({"competition": None}, "competition_not_modelled"),
        ({"competition": "2", "champion": None}, "competition_not_modelled"),
        ({"champion": None}, "no_champion"),
        ({"champion": "m1-sintetico", "published": None}, "not_published"),
        ({"predictions": {}}, "not_published"),
        ({"predictions": {}, "published": (NOW, NOW)}, "outside_published_period"),
    ],
)
def test_no_prediction_is_a_200_with_the_reason(
    client, fake, changes, reason  # noqa: F811
):
    fake.__dict__.update(changes)
    response = client.get(PATH)
    assert response.status_code == 200
    assert response.json() == {
        "fixture_id": 5,
        "prediction": None,
        "unavailable_reason": reason,
    }


def test_unknown_fixture_or_version_is_404(client, fake):  # noqa: F811
    error_of(client.get("/api/v1/fixtures/9/predictions"), 404, "not_found")
    for version in ("m9-otro", "m2-sintetico'; DROP TABLE x"):
        found = client.get(PATH, params={"model_version": version})
        error_of(found, 404, "not_found")
    for query in ({"model_version": "x" * 101}, {"model_version": "a\x00"}):
        error_of(client.get(PATH, params=query), 422, "validation_error")
    error_of(client.get(PATH, params={"as_of": "x"}), 422, "validation_error")


def test_models_and_their_metrics(client, fake):  # noqa: F811
    body = client.get("/api/v1/models").json()
    assert [item["id"] for item in body["items"]] == ["m1-sintetico", "m2-sintetico"]
    first = body["items"][0]
    assert first["family"] == "m1" and first["state"] == "candidate"
    assert first["log_loss"][0]["value"] == 0.98

    body = client.get("/api/v1/models/m2-sintetico/metrics").json()
    assert body["model"]["id"] == "m2-sintetico"
    # Without data the value is null and n is 0, never zero.
    assert body["metrics"][1] == {
        "split": "test",
        "segment": "39",
        "metric": "brier",
        "value": None,
        "n": 0,
        "low": None,
        "high": None,
    }
    query = {"split": "test", "segment": "39"}
    found = client.get("/api/v1/models/m2-sintetico/metrics", params=query).json()
    assert [row["split"] for row in found["metrics"]] == ["test"]
    assert fake.calls[-1] == ("model_metrics", "m2-sintetico", "test", "39")
    error_of(client.get("/api/v1/models/m9/metrics"), 404, "not_found")


def test_a_models_cursor_reaches_the_next_page(client, fake):  # noqa: F811
    fake.models = [model(name) for name in ("a", "b", "c")]
    first = client.get("/api/v1/models", params={"limit": 2}).json()
    cursor = first["next_cursor"]
    second = client.get("/api/v1/models", params={"limit": 2, "cursor": cursor})
    assert [item["id"] for item in second.json()["items"]] == ["c"]


def test_the_api_loads_no_model_library():
    """A request never trains, and serving needs none of the ml dependencies."""
    code = (
        "import sys; from football_api.main import app; app.openapi(); "
        "heavy = ('numpy','scipy','sklearn','xgboost','lightgbm','mlflow');"
        # One pure module of src.ml is shared: the reliability bins of calibration.
        "pure = ('src.ml','src.ml.evaluation','src.ml.evaluation.metrics');"
        "print([m for m in sys.modules if m.split('.')[0] in heavy "
        "or m.startswith('src.pipelines') "
        "or (m.startswith('src.ml') and m not in pure)])"
    )
    env = {"PYTHONPATH": os.pathsep.join([str(ROOT), str(ROOT / "apps/api/src")])}
    found = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        check=True,
        cwd=ROOT,
        env=os.environ | env,
    )
    assert found.stdout.strip() == "[]"
