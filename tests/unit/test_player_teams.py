"""Current team, history and squad order (docs/data/07). Synthetic data."""

from datetime import UTC, datetime

from src.application.queries.common import Scope
from src.application.queries.fixtures import Ref
from src.application.queries.player_teams import (
    SeenWith,
    current_team,
    previous_teams,
    season_in_progress,
)
from src.application.queries.teams import (
    GetTeamSquad,
    SquadCandidate,
    SquadSheets,
)

A, B, C = Ref(1, "Club A"), Ref(2, "Club B"), Ref(3, "Club C")


def at(month, day=1, hour=15, year=2025):
    return datetime(year, month, day, hour, tzinfo=UTC)


def seen(team, season="2025", sheet=None, **kwargs):
    return SeenWith(team, season, sheet, **kwargs)


def test_a_season_starts_on_july_first_in_bogota():
    assert season_in_progress(datetime(2026, 7, 1, 4, 59, tzinfo=UTC)) == "2025"
    assert season_in_progress(datetime(2026, 7, 1, 5, 0, tzinfo=UTC)) == "2026"
    assert season_in_progress(at(1, year=2026)) == "2025"


def test_the_latest_sheet_of_the_season_wins_whatever_the_order():
    # A transfer, then a later European cup match with the new club.
    rows = (seen(B, sheet=(at(10), 9)), seen(A, sheet=(at(9), 20)))
    for order in (rows, rows[::-1]):
        found = current_team(order, "2025")
        assert (found.id, found.name, found.last_sheet_at) == (2, "Club B", at(10))
    [left] = previous_teams(rows, found)
    assert (left.id, left.seasons) == (1, ("2025",))


def test_two_matches_at_the_same_instant_go_by_match_and_team():
    rows = (seen(A, sheet=(at(9), 7)), seen(B, sheet=(at(9), 8)))
    assert current_team(rows, "2025").id == 2
    rows = (seen(B, sheet=(at(9), 7)), seen(A, sheet=(at(9), 7)))
    assert current_team(rows, "2025").id == 1


def test_a_report_without_a_sheet_never_defines_the_team():
    rows = (seen(A, sheet=(at(9), 1)), seen(C), seen(C, "2024"))
    assert current_team(rows, "2025").id == 1
    [reported] = previous_teams(rows, current_team(rows, "2025"))
    assert (reported.id, reported.seasons) == (3, ("2025", "2024"))


def test_a_sheet_of_another_season_is_only_history():
    rows = (seen(A, "2024", (at(9, year=2024), 1)), seen(B, "2025"))
    assert current_team(rows, "2025") is None
    assert [t.id for t in previous_teams(rows, None)] == [2, 1]


def test_a_player_loaned_back_has_no_history_with_the_current_club():
    rows = (
        seen(A, "2023"),
        seen(B, "2024", (at(9, year=2024), 1)),
        seen(A, "2025", (at(9), 2)),
    )
    current = current_team(rows, "2025")
    assert current.id == 1
    assert [t.id for t in previous_teams(rows, current)] == [2]


class Squads:
    def __init__(self, *candidates):
        self.candidates = candidates

    def squad_sheets(self, team_id, season):
        assert (team_id, season) == (1, "2025")
        scope = Scope(1, 0, None, at(9), ("api_football",))
        return SquadSheets(A, self.candidates, scope)


def candidate(number, position, *rows):
    return SquadCandidate(
        Ref(number, f"P{number}"), f"p{number}", position, number, rows
    )


def test_the_squad_is_who_is_there_now_by_position_then_name():
    mine = seen(A, sheet=(at(9), 1), statistics=frozenset({1, 2}), minutes=120.0)
    queries = Squads(
        candidate(1, None, mine),
        candidate(2, "CF-L", seen(A, sheet=(at(9), 1))),
        candidate(3, "G", mine, seen(B, sheet=(at(10), 2))),  # left
        candidate(4, "CD-R", mine),
        candidate(5, "G", mine),
        candidate(6, "AM", mine),
        candidate(7, "Sub", mine),
    )
    squad = GetTeamSquad(queries, lambda: at(12)).execute(1)
    assert squad.season == "2025" and squad.team == A
    assert [(p.player.id, p.position) for p in squad.items] == [
        (5, "goalkeeper"),
        (4, "defender"),
        (6, "midfielder"),
        (2, "forward"),
        (1, None),
        (7, None),
    ]
    first, forward = squad.items[0], squad.items[3]
    assert (first.statistics_matches, first.minutes) == (2, 120.0)
    assert (forward.statistics_matches, forward.minutes) == (0, None)
    assert forward.last_sheet_at == at(9) and forward.shirt_number == 2
