"""Composition of the read side: one engine per process and the query adapters."""

import threading

from fastapi import Depends
from sqlalchemy import Engine

from src.adapters.db.data_queries import PostgresDataQueries
from src.adapters.db.fixture_queries import PostgresFixtureQueries
from src.adapters.db.league_queries import PostgresLeagueQueries
from src.adapters.db.match_queries import PostgresMatchQueries
from src.adapters.db.model_queries import PostgresModelQueries
from src.adapters.db.prediction_queries import PostgresPredictionQueries
from src.adapters.db.read_engine import create_read_engine
from src.adapters.db.team_queries import PostgresTeamQueries
from src.application.queries.common import Clock, utc_now
from src.application.queries.data import DataQueries
from src.application.queries.fixtures import FixtureQueries
from src.application.queries.leagues import LeagueQueries
from src.application.queries.models import ModelQueries
from src.application.queries.predictions import PredictionQueries
from src.application.queries.teams import TeamQueries
from src.config.settings import get_settings
from src.domain.quota import QuotaPolicy

_lock = threading.Lock()
_engine: Engine | None = None


def get_engine() -> Engine:
    """Created on first use, so the API starts without a database."""
    global _engine
    with _lock:
        if _engine is None:
            _engine = create_read_engine(get_settings().database_url)
        return _engine


def close_engine() -> None:
    global _engine
    with _lock:
        if _engine is not None:
            _engine.dispose()
            _engine = None


def get_clock() -> Clock:
    return utc_now


def get_league_queries(engine: Engine = Depends(get_engine)) -> LeagueQueries:
    return PostgresLeagueQueries(engine)


def get_fixture_queries(engine: Engine = Depends(get_engine)) -> FixtureQueries:
    return PostgresFixtureQueries(engine)


def get_team_queries(engine: Engine = Depends(get_engine)) -> TeamQueries:
    return PostgresTeamQueries(engine)


def get_prediction_queries(engine: Engine = Depends(get_engine)) -> PredictionQueries:
    return PostgresPredictionQueries(engine)


def get_model_queries(engine: Engine = Depends(get_engine)) -> ModelQueries:
    return PostgresModelQueries(engine)


def get_match_queries(engine: Engine = Depends(get_engine)) -> PostgresMatchQueries:
    """Implements both the match detail and the player ports."""
    return PostgresMatchQueries(engine)


def get_data_queries(engine: Engine = Depends(get_engine)) -> DataQueries:
    return PostgresDataQueries(engine)


def get_quota_policy() -> QuotaPolicy:
    settings = get_settings()
    return QuotaPolicy(
        settings.api_football_daily_budget, settings.api_football_per_minute_budget
    )
