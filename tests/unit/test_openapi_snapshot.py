"""docs/api/openapi.json is the contract S08 builds on: changes must be visible."""

import pytest

from football_api import schemas
from football_api.main import app
from ops.scripts.export_openapi import SNAPSHOT, render

COMMAND = "uv run python ops/scripts/export_openapi.py"
OPERATIONS = {
    "/api/v1/health": "getHealth",
    "/api/v1/ready": "getReadiness",
    "/api/v1/leagues": "listLeagues",
    "/api/v1/fixtures": "listFixtures",
    "/api/v1/fixtures/{fixture_id}": "getFixture",
    "/api/v1/teams": "listTeams",
    "/api/v1/teams/{team_id}/metrics": "getTeamMetrics",
    "/api/v1/fixtures/{fixture_id}/predictions": "getFixturePredictions",
    "/api/v1/models": "listModels",
    "/api/v1/models/{model_version}/metrics": "getModelMetrics",
    "/api/v1/fixtures/{fixture_id}/injuries": "getFixtureInjuries",
    "/api/v1/fixtures/{fixture_id}/events": "getFixtureEvents",
    "/api/v1/fixtures/{fixture_id}/statistics": "getFixtureStatistics",
    "/api/v1/players/{player_id}/metrics": "getPlayerMetrics",
    "/api/v1/data/runs": "listDataRuns",
    "/api/v1/data/coverage": "listDataCoverage",
    "/api/v1/data/quota": "getDataQuota",
}


def test_snapshot_is_up_to_date():
    assert (
        SNAPSHOT.read_text(encoding="utf-8") == render()
    ), f"docs/api/openapi.json is out of date. Regenerate it with: {COMMAND}"


def test_operations_and_errors_are_declared():
    paths = app.openapi()["paths"]
    found = {path: item["get"]["operationId"] for path, item in paths.items()}
    assert found == OPERATIONS
    for path, item in paths.items():
        assert item["get"]["summary"]
        if path in ("/api/v1/health", "/api/v1/ready"):
            continue
        responses = item["get"]["responses"]
        assert {"200", "400", "422", "500", "503"} <= set(responses)
        assert ("404" in responses) == ("{" in path)
        schema = responses["422"]["content"]["application/json"]["schema"]
        assert schema == {"$ref": "#/components/schemas/ErrorEnvelope"}
    assert "HTTPValidationError" not in app.openapi()["components"]["schemas"]


MODELS = {
    "listLeagues": schemas.LeagueCollection,
    "listFixtures": schemas.FixtureCollection,
    "getFixture": schemas.FixtureDetail,
    "listTeams": schemas.TeamCollection,
    "getTeamMetrics": schemas.TeamMetrics,
    "getFixturePredictions": schemas.FixturePredictions,
    "listModels": schemas.ModelCollection,
    "getModelMetrics": schemas.ModelMetrics,
    "getFixtureInjuries": schemas.FixtureInjuries,
    "getFixtureEvents": schemas.FixtureEvents,
    "getFixtureStatistics": schemas.FixtureStatistics,
    "getPlayerMetrics": schemas.PlayerMetrics,
    "listDataRuns": schemas.RunCollection,
    "listDataCoverage": schemas.CoverageCollection,
    "getDataQuota": schemas.Quota,
}


@pytest.mark.parametrize("operation", MODELS)
def test_examples_match_their_schema(operation):
    """As published: a null must still be there, not only in the source dict."""
    [published] = [
        item["get"]
        for item in app.openapi()["paths"].values()
        if item["get"]["operationId"] == operation
    ]
    content = published["responses"]["200"]["content"]["application/json"]
    assert content["examples"]
    for found in content["examples"].values():
        value = found["value"]
        assert MODELS[operation].model_validate(value).model_dump(mode="json") == value
