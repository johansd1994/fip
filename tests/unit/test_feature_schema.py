"""The machine-readable schema and what the builder emits."""

import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from hashlib import sha256

import pytest

from src.adapters.db.feature_store import Stored
from src.analytics.cohort import SealedSeason
from src.domain.feature_schema import SchemaViolation
from src.domain.features import (
    CUTOFF_BEFORE_KICKOFF,
    FEATURE_VERSION,
    FeatureRequest,
    build_features,
)
from src.pipelines.features.build import SCHEMA_PATH, build_rows, load_schema

KICKOFF = datetime(2022, 8, 6, 14, 0, tzinfo=UTC)


def request(season="2022"):
    return FeatureRequest(1, 1, 2, "39", season, KICKOFF)


def row():
    [built] = build_features([], {}, [request()])
    return dict(built.values)


def test_schema_and_builder_names_agree():
    schema = load_schema()
    assert schema.version == FEATURE_VERSION
    assert list(schema.active) == list(row())
    assert len(schema.active) == 23


def test_every_feature_is_fully_described():
    schema = load_schema()
    required = {
        "name",
        "dtype",
        "unit",
        "nullable",
        "window",
        "range",
        "source",
        "availability",
        "status",
    }
    for feature in schema.features:
        assert required <= feature.keys(), feature["name"]
    excluded = {
        f["name"]: f["reason"] for f in schema.features if f["status"] != "active"
    }
    assert set(excluded) == {
        "injuries",
        "lineups",
        "shots_possession_xg",
        "table_position",
        "head_to_head",
    }
    assert all(excluded.values())
    assert [label["name"] for label in schema.labels] == [
        "result_90",
        "goals_home_90",
        "goals_away_90",
    ]
    assert not {label["name"] for label in schema.labels} & set(row())


def test_a_built_row_is_valid():
    load_schema().validate(row())


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"extra": 1}, "extra"),
        ({"home_elo": None}, "home_elo"),
        ({"home_elo": "1500"}, "home_elo"),
        ({"home_elo": float("nan")}, "home_elo"),
        ({"home_matches_known": 1.0}, "home_matches_known"),
        ({"home_matches_known": True}, "home_matches_known"),
        ({"home_points_avg_5": 3.5}, "home_points_avg_5"),
        ({"home_rest_days": -1.0}, "home_rest_days"),
    ],
)
def test_violations_fail_and_name_the_feature(change, message):
    with pytest.raises(SchemaViolation, match=message):
        load_schema().validate(row() | change)


def test_a_missing_key_fails():
    values = row()
    del values["elo_diff"]
    with pytest.raises(SchemaViolation, match="elo_diff"):
        load_schema().validate(values)


@pytest.mark.parametrize("season", ["2024", "2025"])
def test_the_builder_refuses_sealed_or_undeclared_seasons(season):
    inputs = Stored([], {}, [request(season)])
    with pytest.raises(SealedSeason):
        build_rows(inputs, load_schema())


def test_the_builder_validates_what_it_emits():
    inputs = Stored([], {}, [request()])
    [built] = build_rows(inputs, load_schema())
    assert built.fixture_id == 1


def test_a_rejected_row_names_its_fixture():
    schema = load_schema()
    narrow = [
        f | {"range": [0, 1]} if f["name"] == "home_elo" else f for f in schema.features
    ]
    with pytest.raises(SchemaViolation, match="fixture 1: home_elo"):
        build_rows(Stored([], {}, [request()]), replace(schema, features=narrow))


def test_the_documented_cutoff_is_the_one_used():
    minutes = json.loads(SCHEMA_PATH.read_bytes())["cutoff_minutes_before_kickoff"]
    assert timedelta(minutes=minutes) == CUTOFF_BEFORE_KICKOFF


def test_the_schema_hash_is_of_the_file_that_was_read(tmp_path):
    other = tmp_path / "other.json"
    other.write_bytes(SCHEMA_PATH.read_bytes() + b"\n")
    assert load_schema(other).source_sha256 == sha256(other.read_bytes()).hexdigest()
    assert load_schema(other).source_sha256 != load_schema().source_sha256
