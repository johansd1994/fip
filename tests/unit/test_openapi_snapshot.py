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
    "/api/v1/leagues/{league_id}/metrics": "getLeagueMetrics",
    "/api/v1/fixtures": "listFixtures",
    "/api/v1/fixtures/{fixture_id}": "getFixture",
    "/api/v1/teams": "listTeams",
    "/api/v1/teams/{team_id}/metrics": "getTeamMetrics",
    "/api/v1/teams/{team_id}/squad": "getTeamSquad",
    "/api/v1/fixtures/{fixture_id}/predictions": "getFixturePredictions",
    "/api/v1/models": "listModels",
    "/api/v1/predictions/upcoming": "listUpcomingPredictions",
    "/api/v1/predictions/performance": "getPredictionPerformance",
    "/api/v1/predictions/cards/performance": "getCardPerformance",
    "/api/v1/models/{model_version}/metrics": "getModelMetrics",
    "/api/v1/models/{model_version}/calibration": "getModelCalibration",
    "/api/v1/fixtures/{fixture_id}/injuries": "getFixtureInjuries",
    "/api/v1/fixtures/{fixture_id}/events": "getFixtureEvents",
    "/api/v1/fixtures/{fixture_id}/statistics": "getFixtureStatistics",
    "/api/v1/players": "listPlayers",
    "/api/v1/players/{player_id}/metrics": "getPlayerMetrics",
    "/api/v1/data/runs": "listDataRuns",
    "/api/v1/data/coverage": "listDataCoverage",
    "/api/v1/data/quota": "getDataQuota",
    "/api/v1/jobs": "createJob",
    "/api/v1/jobs/{job_id}": "getJob",
    "/api/v1/live": "getLiveBoard",
    "/api/v1/fixtures/{fixture_id}/live": "getFixtureLiveHistory",
}


def test_snapshot_is_up_to_date():
    assert (
        SNAPSHOT.read_text(encoding="utf-8") == render()
    ), f"docs/api/openapi.json is out of date. Regenerate it with: {COMMAND}"


def operation(item):
    [method] = item  # one method per path
    return item[method]


def test_operations_and_errors_are_declared():
    paths = app.openapi()["paths"]
    assert {path: operation(item)["operationId"] for path, item in paths.items()} == (
        OPERATIONS
    )
    for path, item in paths.items():
        found = operation(item)
        assert found["summary"]
        if path in ("/api/v1/health", "/api/v1/ready"):
            continue
        responses = found["responses"]
        success = "202" if "post" in item else "200"
        assert {success, "400", "422", "500", "503"} <= set(responses)
        assert ("404" in responses) == ("{" in path)
        assert ({"403", "409", "413"} <= set(responses)) == ("post" in item)
        schema = responses["422"]["content"]["application/json"]["schema"]
        assert schema == {"$ref": "#/components/schemas/ErrorEnvelope"}
    assert "HTTPValidationError" not in app.openapi()["components"]["schemas"]


MODELS = {
    "listLeagues": schemas.LeagueCollection,
    "getLeagueMetrics": schemas.LeagueMetrics,
    "listFixtures": schemas.FixtureCollection,
    "getFixture": schemas.FixtureDetail,
    "listTeams": schemas.TeamCollection,
    "getTeamMetrics": schemas.TeamMetrics,
    "getFixturePredictions": schemas.FixturePredictions,
    "listModels": schemas.ModelCollection,
    "listUpcomingPredictions": schemas.UpcomingCollection,
    "getPredictionPerformance": schemas.Performance,
    "getCardPerformance": schemas.CardPerformance,
    "getModelMetrics": schemas.ModelMetrics,
    "getModelCalibration": schemas.ModelCalibration,
    "getFixtureInjuries": schemas.FixtureInjuries,
    "getFixtureEvents": schemas.FixtureEvents,
    "getFixtureStatistics": schemas.FixtureStatistics,
    "listPlayers": schemas.PlayerCollection,
    "getPlayerMetrics": schemas.PlayerMetrics,
    "listDataRuns": schemas.RunCollection,
    "listDataCoverage": schemas.CoverageCollection,
    "getDataQuota": schemas.Quota,
    "createJob": schemas.JobAccepted,
    "getJob": schemas.JobStatus,
    "getLiveBoard": schemas.LiveBoard,
    "getFixtureLiveHistory": schemas.LiveHistory,
}


@pytest.mark.parametrize("name", MODELS)
def test_examples_match_their_schema(name):
    """As published: a null must still be there, not only in the source dict."""
    [published] = [
        found
        for item in app.openapi()["paths"].values()
        for found in item.values()
        if found["operationId"] == name
    ]
    success = "202" if name == "createJob" else "200"
    content = published["responses"][success]["content"]["application/json"]
    assert content["examples"]
    for found in content["examples"].values():
        value = found["value"]
        assert MODELS[name].model_validate(value).model_dump(mode="json") == value
