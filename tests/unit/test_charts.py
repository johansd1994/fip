"""Charts with enough match dates to draw intervals. All data is synthetic."""

from dataclasses import replace
from datetime import date

import pytest

from src.analytics import eda
from src.analytics.cohort import COHORT, Group, Role, Season
from src.analytics.eda import MatchResult, summarise
from src.analytics.stats import MIN_DATES
from src.pipelines.reporting import charts

LABELS = ("2022", "2023", "2024")


@pytest.fixture
def three_open_seasons(monkeypatch):
    seasons = tuple(Season(label, Role.TRAIN) for label in LABELS)
    cohort = replace(COHORT, seasons=seasons)
    monkeypatch.setattr(eda, "COHORT", cohort)
    monkeypatch.setattr(charts, "COHORT", cohort)


def september(dates, shift=0):
    return [
        MatchResult(
            "39",
            season,
            Group.MAIN,
            date(int(season), 9, day + 1),
            (day + shift) % 4,
            day % 2,
            0,
            0,
        )
        for season in LABELS
        for day in range(dates)
    ]


def test_intervals_and_months_are_drawn_the_same_way_twice(three_open_seasons):
    matches = september(MIN_DATES)
    assert summarise(matches[:MIN_DATES]).goals.low is not None
    first = charts.render_charts(matches)
    assert first == charts.render_charts(matches)
    other = charts.render_charts(september(MIN_DATES, shift=1))
    assert first["goals_by_month.png"] != other["goals_by_month.png"]


def test_a_month_with_too_few_dates_is_not_drawn(three_open_seasons):
    few = charts.render_charts(september(MIN_DATES - 1))
    other = charts.render_charts(september(MIN_DATES - 1, shift=1))
    assert few["goals_by_month.png"] == other["goals_by_month.png"]
