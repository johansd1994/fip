"""docs/api/openapi.json is the contract S08 builds on: changes must be visible."""

import pytest

from football_api import examples, schemas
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


@pytest.mark.parametrize(
    ("model", "value"),
    [
        (schemas.LeagueCollection, examples.LEAGUES),
        (schemas.FixtureCollection, examples.FIXTURES),
        (schemas.FixtureDetail, examples.FIXTURE),
        (schemas.TeamCollection, examples.TEAMS),
        (schemas.TeamMetrics, examples.TEAM_METRICS),
    ],
)
def test_examples_match_their_schema(model, value):
    assert model.model_validate(value).model_dump(mode="json") == value
