"""The cohort and the sealed season, plus aggregates on hand-computed matches."""

from datetime import date

import pytest

from src.adapters.providers.api_football import LEAGUE_IDS
from src.analytics.cohort import COHORT, Group, Role, SealedSeason
from src.analytics.eda import MatchResult, summarise


def test_roles_and_the_sealed_season():
    assert {s.label: s.role for s in COHORT.seasons} == {
        "2022": Role.TRAIN,
        "2023": Role.VALIDATION,
        "2024": Role.TEST,
    }
    assert COHORT.open_seasons == ("2022", "2023")
    COHORT.require_open("2023")
    for label in ("2024", "2025"):  # sealed, and not in the cohort at all
        with pytest.raises(SealedSeason):
            COHORT.require_open(label)


def test_groups():
    assert {int(c.external_id) for c in COHORT.competitions} == set(LEAGUE_IDS.values())
    assert COHORT.group("39", "regular_season") is Group.MAIN
    assert COHORT.group("78", "relegation") is Group.RELEGATION
    assert COHORT.group("2", "knockout") is Group.CUPS
    assert COHORT.group("3", "regular_season") is Group.CUPS
    assert COHORT.group("39", "unknown") is Group.OTHER
    assert COHORT.group("999", "regular_season") is Group.OTHER


def match(day, home, away, *, season="2023", points=None):
    points = points or ((3, 0) if home > away else (0, 3) if away > home else (1, 1))
    return MatchResult(
        "39", season, Group.MAIN, date(2024, 1, day), home, away, *points
    )


def test_a_sealed_result_cannot_even_be_built():
    with pytest.raises(SealedSeason):
        match(1, 1, 0, season="2024")


def test_summary_of_toy_matches():
    found = summarise([match(1, 2, 0), match(1, 1, 1), match(8, 0, 3), match(8, 4, 1)])
    assert found.matches == 4
    assert found.goals.value == 3.0 and found.goals.n == 4
    assert [(r.numerator, r.denominator) for r in (found.home, found.draw)] == [
        (2, 4),
        (1, 4),
    ]
    assert found.away.numerator == 1
    assert found.goal_difference.value == 0.5  # 2, 0, -3, 3
    assert found.home_points.value == 1.75 and found.away_points.value == 1.0


def test_summary_without_matches_is_unknown():
    found = summarise([])
    assert found.matches == 0 and found.goals.value is None and found.home.value is None
