"""The forecasts the in-play validation reads. All data is synthetic."""

from datetime import timedelta

import pytest
from sqlalchemy import text

from src.adapters.db.eda_queries import read_only
from src.adapters.db.in_play_queries import read_forecasts
from src.adapters.db.prediction_store import PostgresPredictionStore
from tests.integration.test_predictions import (
    database,  # noqa: F401  (fixture: guarded, migrated test database)
    engine,  # noqa: F401  (fixture: cleaned test database)
    matches,
    published,
    seeded,  # noqa: F401  (fixture: matches and two model versions)
)

pytestmark = pytest.mark.integration


def test_each_match_comes_with_both_forecasts_and_its_events_id(seeded):  # noqa: F811
    PostgresPredictionStore(seeded).publish(
        [published(seeded), published(seeded, "m3-a")], write=True
    )
    fixture_id = matches(seeded)[1000][0]
    with seeded.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO silver.fixture_external_ids (provider, external_id, "
                "fixture_id) VALUES ('eleven_footy', '555', :id)"
            ),
            {"id": fixture_id},
        )
    with read_only(seeded) as connection:
        [row] = read_forecasts(connection, "m3-a", "m1-a")
    assert (row["fixture_id"], row["match_id"], row["season"]) == (
        fixture_id,
        "555",
        "2023",
    )
    assert (row["expected_home"], row["expected_away"]) == (1.5, 1.0)
    assert (row["champion_home"], row["m3_draw"]) == (0.5, 0.3)
    with read_only(seeded) as connection:
        assert read_forecasts(connection, "m1-b", "m1-a") == []


def test_only_the_latest_cutoff_and_its_own_champion_row_are_read(seeded):  # noqa: F811
    first, kickoff = matches(seeded)[1000]
    earlier = kickoff - timedelta(hours=24)
    PostgresPredictionStore(seeded).publish(
        [
            published(seeded, "m3-a", cutoff_at=earlier, expected_goals=(9.0, 9.0)),
            published(seeded, "m3-a"),
            # The champion has no row at the latest cutoff of this match.
            published(seeded, cutoff_at=earlier),
            # Another block is not the walk-forward comparison.
            published(seeded, "m3-a", 1001, block="test-2023-08"),
        ],
        write=True,
    )
    with read_only(seeded) as connection:
        [row] = read_forecasts(connection, "m3-a", "m1-a")
    assert (row["fixture_id"], row["expected_home"]) == (first, 1.5)
    assert row["champion_home"] is None and row["match_id"] is None
    with seeded.begin() as connection:
        connection.execute(text("UPDATE silver.seasons SET label = '2022'"))
    with read_only(seeded) as connection:
        assert read_forecasts(connection, "m3-a", "m1-a") == []
