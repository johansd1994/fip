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


# FastAPI drops every null when it encodes the document, examples included.
_NULL = "__null__"


def _swap(value, old, new):
    if isinstance(value, dict):
        return {key: _swap(item, old, new) for key, item in value.items()}
    if isinstance(value, list):
        return [_swap(item, old, new) for item in value]
    return new if value == old else value


def restore_nulls(schema: dict) -> dict:
    return _swap(schema, _NULL, None)


def example(value: dict, status: int = 200) -> dict:
    value = _swap(value, None, _NULL)
    content = {"examples": {"synthetic": {"summary": "Sintético", "value": value}}}
    return {status: {"content": {"application/json": content}}}


_COVERAGE = {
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
}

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
                    "last_result_at": "2024-05-19T15:00:00Z",
                    "coverage": _COVERAGE,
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

LEAGUE_METRICS = {
    "league": _LEAGUE,
    "metric_version": "team_match_metrics-1",
    "kpis": {
        "matches": 1,
        "home_wins": 1,
        "draws": 0,
        "away_wins": 0,
        "goals": 3,
        "goals_avg": {"value": 3.0, "n": 1},
        "home_goals_avg": {"value": 2.0, "n": 1},
        "away_goals_avg": {"value": 1.0, "n": 1},
        "shots_avg": {"value": None, "n": 0},
        "xg_avg": {"value": None, "n": 0},
    },
    "coverage": {"fixtures": 1, "with_metrics": 1, "with_shots": 0, "with_xg": 0},
    **_META,
}

PREDICTION = {
    "fixture_id": 100,
    "prediction": {
        "model_version": "m2-sintetico",
        "family": "m2",
        "is_champion": False,
        "phase": "pre_match",
        "cutoff_at": "2023-08-12T13:00:00Z",
        "kickoff_at": _MATCH["kickoff_at"],
        "evaluation_split": "validation",
        "probabilities": {"home": 0.5, "draw": 0.3, "away": 0.2},
        "expected_goals": {"home": 1.5, "away": 1.0},
        "expected_goals_unavailable_reason": None,
        # A toy grid: real ones have at least eight goals a side.
        "joint_distribution": {
            "model_version": "m2-sintetico",
            "family": "m2",
            "rho": 0.0,
            "matrix": [[0.2, 0.2], [0.3, 0.2]],
            "tail": 0.1,
        },
        "joint_distribution_unavailable_reason": None,
        "feature_version": "pre_match-1",
        "warnings": [],
        "provenance": {
            "block": "comparison-2023-08",
            "evaluation_sha256": "0" * 64,
            "params_sha256": "1" * 64,
            "from_registered_artifact": True,
        },
        "published_at": _OBSERVED,
    },
    "unavailable_reason": None,
}

_UPCOMING = {
    "computed_at": _OBSERVED,
    "published_at": _OBSERVED,
    "trained_through": "2025-01-12T15:00:00Z",
    "warnings": ["low_history"],
    "champion": {
        "model_version": "m1-sintetico",
        "family": "m1",
        "probabilities": {"home": 0.5, "draw": 0.3, "away": 0.2},
    },
    "goals_model": {
        "model_version": "m3-sintetico",
        "family": "m3",
        "probabilities": {"home": 0.45, "draw": 0.3, "away": 0.25},
        "expected_goals": {"home": 1.5, "away": 1.0},
        "likeliest_scores": [
            {"home": 1, "away": 1, "probability": 0.13},
            {"home": 1, "away": 0, "probability": 0.12},
            {"home": 2, "away": 1, "probability": 0.09},
        ],
        "over_2_5": 0.46,
    },
    "clear_favourite": True,
    "models_agree": True,
}

_CARDS_TEAM = {
    "expected_yellows": 2.1,
    "league_mean": 1.9,
    "sheet_date": "2025-01-11T15:00:00Z",
    "players_at_risk": [
        {"player": {"id": 201, "name": "Jugador Sintético"}, "probability": 0.27}
    ],
}
_CARDS = {
    "model_version": "c1",
    "computed_at": _OBSERVED,
    "published_at": _OBSERVED,
    "home": _CARDS_TEAM,
    "away": {**_CARDS_TEAM, "expected_yellows": 2.4, "league_mean": 2.2},
    "expected_total": 4.5,
    "five_or_more": 0.47,
    "league_red_rate": 0.09,
    "warnings": ["low_history"],
}
CARD_PERFORMANCE = {
    "model_version": "c1",
    "matches": 2,
    "enough_sample": False,
    "team_yellows": {
        "n": 4,
        "excluded_unknown": 0,
        "log_loss": 1.68,
        "league_mean_log_loss": 1.7,
    },
    "starters": {
        "n": 36,
        "excluded_unknown": 0,
        "brier": 0.133,
        "league_share_brier": 0.137,
    },
    **_META,
}

UPCOMING = {
    "items": [
        {
            "id": 101,
            "kickoff_at": "2025-01-18T15:00:00Z",
            "league": _LEAGUE,
            "season": "2024",
            "home": _HOME,
            "away": _AWAY,
            "prediction": _UPCOMING,
            "unavailable_reason": None,
            "cards": _CARDS,
        },
        {
            "id": 102,
            "kickoff_at": "2025-01-19T15:00:00Z",
            "league": _LEAGUE,
            "season": "2024",
            "home": _AWAY,
            "away": _HOME,
            "prediction": None,
            "unavailable_reason": "not_computed",
            "cards": None,
        },
    ],
    "next_cursor": None,
    **_META,
}

_SCORES = {"hits": 1, "log_loss": 0.7, "brier": 0.4}

PERFORMANCE = {
    "matches": 2,
    "enough_sample": False,
    "champion": {**_SCORES, "model_version": "m1-sintetico", "family": "m1"},
    "goals_model": {**_SCORES, "model_version": "m3-sintetico", "family": "m3"},
    "league_frequencies": {"hits": 1, "log_loss": 1.1, "brier": 0.66},
    **_META,
}

_LOG_LOSS = {
    "split": "validation",
    "segment": "all",
    "metric": "log_loss",
    "value": 1.0,
    "n": 10,
    "low": 0.9,
    "high": 1.1,
}
_MODEL = {
    "id": "m2-sintetico",
    "family": "m2",
    "target": "result_90",
    "phase": "pre_match",
    "state": "candidate",
    "chosen_by_rule": False,
    "feature_version": "pre_match-1",
    "evaluation_sha256": "0" * 64,
    "code_revision": "0" * 40,
    "created_at": _OBSERVED,
    "log_loss": [_LOG_LOSS],
}
MODELS = {
    "items": [_MODEL],
    "next_cursor": None,
    **_META,
}
MODEL_METRICS = {
    "model": _MODEL,
    "metrics": [
        _LOG_LOSS,
        {
            "split": "test",
            "segment": "new_teams",
            "metric": "brier",
            "value": None,
            "n": 0,
            "low": None,
            "high": None,
        },
    ],
}


def _bin(position: int, predicted: float, observed: float) -> dict:
    filled = position == int(predicted * 10)
    return {
        "lower": position / 10,
        "upper": (position + 1) / 10,
        "n": 1 if filled else 0,
        "mean_predicted": predicted if filled else None,
        "observed_frequency": observed if filled else None,
    }


CALIBRATION = {
    **_META,
    "model_version": "m2-sintetico",
    "family": "m2",
    "split": "validation",
    "availability": "available",
    "calibrated": False,
    "predictions": {
        "published": 2,
        "scored": 1,
        "awarded": 0,
        "not_finished": 1,
        "without_result": 0,
        "superseded": 0,
    },
    "outcomes": [
        {"outcome": name, "bins": [_bin(n, *one) for n in range(10)]}
        for name, one in {
            "home": (0.45, 1.0),
            "draw": (0.25, 0.0),
            "away": (0.3, 0.0),
        }.items()
    ],
}

_PLAYER = {"id": 100, "name": "Jugador Sintético"}


def _collected(*items: dict) -> dict:
    return {
        **_META,
        "as_of": None,
        "fixture_id": 1,
        "availability": "available",
        "items": list(items),
    }


INJURIES = _collected(
    {
        "team": _HOME,
        "player": _PLAYER,
        "report_kind": "Questionable",
        "reason": "Motivo sintético",
    }
)

EVENTS = _collected(
    {
        "sequence": 0,
        "team": _HOME,
        "player": _PLAYER,
        "related_player": None,
        "related_role": None,
        "type": "Goal",
        "detail": "Normal Goal",
        "elapsed": 90,
        "extra": 2,
    }
) | {"next_cursor": None}

STATISTICS = _collected(
    {"team": _HOME, "code": "red_cards", "value": None, "unit": "count"}
)

_PLAYER_TEAMS = {
    "current_team": {**_HOME, "last_sheet_at": _MATCH["kickoff_at"]},
    "previous_teams": [{**_AWAY, "seasons": ["2024"]}],
}

TEAM_SQUAD = {
    "team": _HOME,
    "season": "2025",
    "items": [
        {
            "player": _PLAYER,
            "position": None,
            "shirt_number": None,
            "last_sheet_at": _MATCH["kickoff_at"],
            "statistics_matches": 0,
            "minutes": None,
        }
    ],
    **_META,
}

PLAYERS = {
    "items": [{**_PLAYER, **_PLAYER_TEAMS, "statistics_matches": 1}],
    "next_cursor": None,
    **_META,
}

PLAYER_METRICS = {
    **_META,
    "player": _PLAYER,
    **_PLAYER_TEAMS,
    "availability": "available",
    "matches": 1,
    "minutes": {"total": 45.0, "n": 1},
    "statistics": [
        {
            "code": "shots.total",
            "unit": "count",
            "total": 1.0,
            "average": {"value": 1.0, "n": 1},
            "per90": {"value": 2.0, "n": 1, "minutes": 45.0},
        }
    ],
    "coverage": {"fixtures_collected": 1},
}

RUNS = {
    **_META,
    "items": [
        {
            "run_id": "00000000-0000-0000-0000-000000000001",
            "provider": "api_football",
            "command": "transform details",
            "state": "succeeded",
            "started_at": _OBSERVED,
            "finished_at": _OBSERVED,
            "request_count": 0,
            "stored_count": 4,
            "error_code": None,
        }
    ],
    "next_cursor": None,
}

COVERAGE = {
    **_META,
    "items": [
        {
            "league": _LEAGUE,
            "season": "2023",
            "fixtures": 380,
            "coverage": _COVERAGE,
        }
    ],
    "next_cursor": None,
}

QUOTA = {
    **_META,
    "provider": "api_football",
    "utc_day": "2025-01-15",
    "attempted_utc_day": 3,
    "daily_limit": 90,
    "per_minute_limit": 8,
    "attempted_last_24h": 3,
    "attempted_last_minute": 0,
    "remaining_last_24h": 87,
    "blocked_until": None,
    "observed": {"at": _OBSERVED, "daily_remaining": 97, "minute_remaining": 9},
}

_JOB_ID = "00000000-0000-0000-0000-000000000001"
JOB_ACCEPTED = {"job_id": _JOB_ID, "state": "queued"}
JOB = {
    "job_id": _JOB_ID,
    "type": "refresh_metrics",
    "state": "succeeded",
    "attempts": 1,
    "max_attempts": 3,
    "created_at": _OBSERVED,
    "updated_at": _OBSERVED,
    "started_at": _OBSERVED,
    "finished_at": _OBSERVED,
    "error_code": None,
}

_IN_PLAY = {
    "model_version": "in_play-sintetico",
    "probabilities": {"home": 0.62, "draw": 0.25, "away": 0.13},
    "computed_at": _OBSERVED,
}
_SCORE = {"home": 1, "away": 0}
_NO_RED = {"home": 0, "away": 0}

LIVE = {
    "date": "2025-01-15",
    "generated_at": _OBSERVED,
    "synthetic": True,
    "stale": False,
    "last_sequence": 12,
    "worker": {
        "state": "active",
        "alive": True,
        "heartbeat_at": _OBSERVED,
        "interval_seconds": 300,
        "next_poll_at": "2025-01-15T12:05:00Z",
        "error_code": None,
    },
    "quota": {"used": 3, "limit": 50, "remaining": 47, "blocked_until": None},
    "items": [
        {
            "id": 100,
            "kickoff_at": "2025-01-15T11:00:00Z",
            "league": _LEAGUE,
            "season": "2024",
            "home": _HOME,
            "away": _AWAY,
            "status": "2H",
            "phase": "in_play",
            "stale": False,
            "result": None,
            "live": {
                "status": "2H",
                "minute": 57,
                "added_time": None,
                "score": _SCORE,
                "red_cards": _NO_RED,
                "observed_at": _OBSERVED,
                "changed_at": _OBSERVED,
                "corrected": False,
                "minute_regressed": False,
            },
            "prediction": _IN_PLAY,
            "unavailable_reason": None,
            "pre_match": None,
        }
    ],
    "as_of": _OBSERVED,
    "source": ["synthetic_replay"],
}

LIVE_HISTORY = {
    **_META,
    "source": ["synthetic_replay"],
    "fixture_id": 100,
    "synthetic": True,
    "items": [
        {
            "revision_no": 1,
            "status": "2H",
            "minute": 57,
            "added_time": None,
            "score": _SCORE,
            "red_cards": _NO_RED,
            "observed_at": _OBSERVED,
            "corrected": False,
            "minute_regressed": False,
            "prediction": _IN_PLAY,
            "unavailable_reason": None,
        }
    ],
    "next_cursor": None,
}
