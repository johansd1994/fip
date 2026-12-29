from datetime import UTC, datetime

import pytest

from src.domain.fixtures import Score
from src.domain.providers import (
    API_FOOTBALL,
    ELEVEN_FOOTY,
    OPEN_MATCHDAY,
    Observation,
    differences,
    higher_than,
    is_primary,
    may_create,
    may_write,
)

KICKOFF = datetime(2025, 9, 1, 14, 0, tzinfo=UTC)


def seen(provider, status, score=(None, None), kickoff=KICKOFF):
    return Observation(provider, status, kickoff, Score(*score))


@pytest.mark.parametrize(
    "incoming, incoming_status, stored, stored_status, expected",
    [
        (ELEVEN_FOOTY, "NS", ELEVEN_FOOTY, "FT", True),  # its own correction
        (API_FOOTBALL, "NS", ELEVEN_FOOTY, "NS", True),
        (API_FOOTBALL, "FT", ELEVEN_FOOTY, "FT", True),
        (API_FOOTBALL, "NS", ELEVEN_FOOTY, "FT", False),
        (API_FOOTBALL, "PST", OPEN_MATCHDAY, "AET", False),
        (ELEVEN_FOOTY, "FT", API_FOOTBALL, "NS", True),
        (OPEN_MATCHDAY, "PEN", ELEVEN_FOOTY, "PST", True),
        (ELEVEN_FOOTY, "FT", API_FOOTBALL, "FT", False),
        (ELEVEN_FOOTY, "NS", API_FOOTBALL, "NS", False),
        (OPEN_MATCHDAY, "NS", ELEVEN_FOOTY, "FT", False),
    ],
)
def test_priority(incoming, incoming_status, stored, stored_status, expected):
    assert (
        may_write("2025", incoming, incoming_status, (stored, stored_status))
        is expected
    )


@pytest.mark.parametrize("season", ["2022", "2023", "2024"])
def test_only_api_football_touches_the_evaluated_seasons(season):
    for provider in (ELEVEN_FOOTY, OPEN_MATCHDAY):
        assert not may_create(season, provider)
        assert not may_write(season, provider, "FT", (API_FOOTBALL, "NS"))
        assert not may_write(season, provider, "FT", (provider, "NS"))
    assert may_create(season, API_FOOTBALL)
    assert may_write(season, API_FOOTBALL, "FT", (API_FOOTBALL, "NS"))
    assert may_create("2025", OPEN_MATCHDAY)


def test_priority_order_and_unknown_providers():
    assert higher_than(API_FOOTBALL) == ()
    assert higher_than(OPEN_MATCHDAY) == (API_FOOTBALL, ELEVEN_FOOTY)
    with pytest.raises(ValueError):
        higher_than("somebody")


def test_the_synthetic_replay_stands_in_for_api_football():
    assert is_primary("synthetic_replay") and is_primary(API_FOOTBALL)
    assert not is_primary(ELEVEN_FOOTY)
    assert may_create("2024", "synthetic_replay")
    assert higher_than("synthetic_replay") == ()


def test_a_stand_in_and_its_provider_revise_each_other():
    assert may_write("2025", API_FOOTBALL, "NS", ("synthetic_replay", "FT"))
    assert may_write("2025", "synthetic_replay", "NS", (API_FOOTBALL, "FT"))


def test_differences_name_the_fields_that_differ():
    stored = seen(API_FOOTBALL, "NS")
    assert differences(stored, seen(ELEVEN_FOOTY, "NS")) == []
    later = KICKOFF.replace(day=2)
    incoming = seen(ELEVEN_FOOTY, "FT", (0, 1), later)
    assert differences(stored, incoming) == [
        ("status", "NS", "FT"),
        ("score_90", None, "0-1"),
        ("kickoff_at", KICKOFF.isoformat(), later.isoformat()),
    ]
