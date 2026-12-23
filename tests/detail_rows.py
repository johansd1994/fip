"""Synthetic injury and match detail rows. Invented ids and names only."""


def _team(team_id):
    return {"id": team_id, "name": f"Club {team_id}"}


def _player(player_id, name=None):
    if player_id is None:
        return {"id": None, "name": name}
    return {"id": player_id, "name": name or f"Player Number{player_id}"}


def injury(
    player=10,
    *,
    fixture=1000,
    team=1,
    kind="Missing Fixture",
    reason="Knee",
    name=None,
    league=39,
    season=2024,
):
    return {
        "player": _player(player, name) | {"type": kind, "reason": reason},
        "team": _team(team),
        "fixture": {"id": fixture},
        "league": {"id": league, "season": season},
    }


def event(
    player=10,
    *,
    team=1,
    kind="Goal",
    detail="Normal Goal",
    assist=None,
    elapsed=10,
    extra=None,
):
    return {
        "time": {"elapsed": elapsed, "extra": extra},
        "team": _team(team),
        "player": _player(player),
        "assist": _player(assist),
        "type": kind,
        "detail": detail,
        "comments": None,
    }


def stats(team=1, **values):
    """Keyword names are provider stat types, passed through a dict."""
    return {
        "team": _team(team),
        "statistics": [{"type": k, "value": v} for k, v in values.items()],
    }


def lineup(team=1, starters=(10,), substitutes=(11,), formation="4-3-3"):
    def entry(player, grid):
        return {"player": _player(player) | {"number": 7, "pos": "M", "grid": grid}}

    return {
        "team": _team(team),
        "formation": formation,
        "startXI": [entry(p, "1:1") for p in starters],
        "substitutes": [entry(p, None) for p in substitutes],
    }


def player_stats(player=10, **groups):
    statistics = {
        "games": {
            "minutes": 90,
            "number": 7,
            "position": "M",
            "rating": "7",
            "captain": False,
            "substitute": False,
        },
        "offsides": None,
        "passes": {"total": 30, "key": None, "accuracy": "25"},
    }
    return {"player": _player(player), "statistics": [statistics | groups]}


def team_players(team=1, *players):
    return {"team": _team(team), "players": list(players or [player_stats()])}
