"""Synthetic examples for OpenAPI. Invented ids, names and figures."""

_OBSERVED = "2025-01-15T12:00:00Z"
_META = {
    "as_of": _OBSERVED,
    "source": ["api_football"],
    "freshness": {"status": "closed", "observed_at": _OBSERVED},
}
_LEAGUE = {"id": 1, "name": "Liga Sintética"}
_HOME = {"id": 10, "name": "Club Sintético A"}
_AWAY = {"id": 11, "name": "Club Sintético B"}
_MATCH = {
    "kickoff_at": "2023-08-12T14:00:00Z",
    "status": "FT",
    "round": "Regular Season - 1",
    "stage": "regular_season",
}


def example(value: dict) -> dict:
    content = {"examples": {"synthetic": {"summary": "Sintético", "value": value}}}
    return {200: {"content": {"application/json": content}}}


LEAGUES = {
    "items": [
        {
            **_LEAGUE,
            "country": "País Sintético",
            "seasons": [
                {
                    "season": "2023",
                    "fixtures": 380,
                    "first_kickoff_at": "2023-08-12T14:00:00Z",
                    "last_kickoff_at": "2024-05-19T15:00:00Z",
                    "coverage": {
                        "injuries": None,
                        "events": {
                            "covered": 1,
                            "total": 380,
                            "observed_at": _OBSERVED,
                            "provider": "api_football",
                        },
                        "statistics": None,
                        "lineups": None,
                        "players": None,
                    },
                }
            ],
        }
    ],
    "next_cursor": None,
    **_META,
}

FIXTURES = {
    "items": [
        {
            "id": 100,
            **_MATCH,
            "league": _LEAGUE,
            "season": "2023",
            "home": _HOME,
            "away": _AWAY,
            "score": {"home": 2, "away": 1},
            "observed_at": _OBSERVED,
        }
    ],
    "next_cursor": None,
    **_META,
}

FIXTURE = {
    "id": 100,
    "league": _LEAGUE,
    "season": "2023",
    "home": _HOME,
    "away": _AWAY,
    "revision": {
        "revision_no": 1,
        **_MATCH,
        "venue": {"name": "Estadio Sintético", "city": None},
        "score": {"home": 2, "away": 1},
        "extra_time": None,
        "penalties": None,
        "observed_at": _OBSERVED,
        "available_at": _OBSERVED,
    },
    "unavailable_reason": None,
    **_META,
}

TEAMS = {"items": [_HOME, _AWAY], "next_cursor": None, **_META}

TEAM_METRICS = {
    "team": _HOME,
    "metric_version": "team_match_metrics-1",
    "kpis": {
        "matches": 1,
        "wins": 1,
        "draws": 0,
        "losses": 0,
        "points": 3,
        "goals_for": 2,
        "goals_against": 1,
        "points_avg": {"value": 3.0, "n": 1},
        "goals_for_avg": {"value": 2.0, "n": 1},
        "goals_against_avg": {"value": 1.0, "n": 1},
        "shots_avg": {"value": None, "n": 0},
        "xg_avg": {"value": None, "n": 0},
    },
    "series": [
        {
            "fixture_id": 100,
            "kickoff_at": _MATCH["kickoff_at"],
            "league_id": 1,
            "season": "2023",
            "opponent": _AWAY,
            "is_home": True,
            "goals_for": 2,
            "goals_against": 1,
            "points": 3,
            "shots": None,
            "xg": None,
            "xg_provider": None,
        }
    ],
    "coverage": {"fixtures": 1, "with_metrics": 1, "with_shots": 0, "with_xg": 0},
    **_META,
}
