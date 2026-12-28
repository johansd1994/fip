"""Synthetic rows of a live answer. Invented ids and names only.

The shape of the inline events is assumed: no real live answer has been seen.
"""

from tests.fixture_rows import team


def live_row(
    fixture_id=1000,
    *,
    home=1,
    away=2,
    league=39,
    status="1H",
    elapsed=10,
    extra=None,
    goals=(0, 0),
    events=(),
):
    """events=None leaves the array out of the row."""
    row = {
        "fixture": {
            "id": fixture_id,
            "status": {"short": status, "elapsed": elapsed, "extra": extra},
        },
        "league": {"id": league, "season": 2026},
        "teams": {"home": team(home), "away": team(away)},
        "goals": {"home": goals[0], "away": goals[1]},
    }
    if events is not None:
        row["events"] = list(events)
    return row


def card(team_id, player_id, detail="Red Card"):
    return {
        "type": "Card",
        "detail": detail,
        "team": {"id": team_id},
        "player": {"id": player_id},
    }
