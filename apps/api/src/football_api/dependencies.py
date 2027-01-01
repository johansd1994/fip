"""Composition: one read engine per process, the query adapters and the job queue."""

import threading
from zoneinfo import ZoneInfo

from fastapi import Depends
from sqlalchemy import Engine

from football_api.live_hub import LiveHub
from src.adapters.db.data_queries import PostgresDataQueries
from src.adapters.db.fixture_queries import PostgresFixtureQueries
from src.adapters.db.job_store import PostgresJobStore, create_job_engine
from src.adapters.db.league_queries import PostgresLeagueQueries
from src.adapters.db.live_queries import PostgresLiveQueries
from src.adapters.db.match_queries import PostgresMatchQueries
from src.adapters.db.model_queries import PostgresModelQueries
from src.adapters.db.player_queries import PostgresPlayerQueries
from src.adapters.db.prediction_queries import PostgresPredictionQueries
from src.adapters.db.read_engine import create_read_engine
from src.adapters.db.team_queries import PostgresTeamQueries
from src.adapters.db.upcoming_queries import PostgresUpcomingQueries
from src.application.jobs import JobQueue, JobReader
from src.application.queries.common import Clock, utc_now
from src.application.queries.data import DataQueries
from src.application.queries.fixtures import FixtureQueries
from src.application.queries.leagues import LeagueQueries
from src.application.queries.live import LiveQueries
from src.application.queries.models import ModelQueries
from src.application.queries.players import PlayerSearchQueries
from src.application.queries.predictions import PredictionQueries
from src.application.queries.teams import TeamQueries
from src.application.queries.upcoming import UpcomingQueries
from src.config.settings import get_settings
from src.domain.quota import QuotaPolicy

_lock = threading.Lock()
_engine: Engine | None = None
_job_engine: Engine | None = None
_live_hub: LiveHub | None = None


def get_engine() -> Engine:
    """Created on first use, so the API starts without a database."""
    global _engine
    with _lock:
        if _engine is None:
            _engine = create_read_engine(get_settings().database_url)
        return _engine


def get_job_engine() -> Engine:
    """The only engine that writes, and only to enqueue."""
    global _job_engine
    with _lock:
        if _job_engine is None:
            _job_engine = create_job_engine(get_settings().database_url)
        return _job_engine


def close_engine() -> None:
    global _engine, _job_engine
    with _lock:
        for engine in (_engine, _job_engine):
            if engine is not None:
                engine.dispose()
        _engine = _job_engine = None


def get_job_queue(engine: Engine = Depends(get_job_engine)) -> JobQueue:
    return PostgresJobStore(engine)


def get_job_reader(engine: Engine = Depends(get_engine)) -> JobReader:
    """Reads in a read-only transaction, like every other query."""
    return PostgresJobStore(engine)


def get_jobs_enabled() -> bool:
    return get_settings().jobs_enabled


def get_allowed_origins() -> frozenset[str]:
    return frozenset(get_settings().cors_origins)


def get_clock() -> Clock:
    return utc_now


def get_league_queries(engine: Engine = Depends(get_engine)) -> LeagueQueries:
    return PostgresLeagueQueries(engine)


def get_fixture_queries(engine: Engine = Depends(get_engine)) -> FixtureQueries:
    return PostgresFixtureQueries(engine)


def get_team_queries(engine: Engine = Depends(get_engine)) -> TeamQueries:
    return PostgresTeamQueries(engine)


def get_player_search_queries(
    engine: Engine = Depends(get_engine),
) -> PlayerSearchQueries:
    return PostgresPlayerQueries(engine)


def get_prediction_queries(engine: Engine = Depends(get_engine)) -> PredictionQueries:
    return PostgresPredictionQueries(engine)


def get_upcoming_queries(engine: Engine = Depends(get_engine)) -> UpcomingQueries:
    return PostgresUpcomingQueries(engine)


def get_model_queries(engine: Engine = Depends(get_engine)) -> ModelQueries:
    return PostgresModelQueries(engine)


def get_match_queries(engine: Engine = Depends(get_engine)) -> PostgresMatchQueries:
    """Implements both the match detail and the player ports."""
    return PostgresMatchQueries(engine)


def get_data_queries(engine: Engine = Depends(get_engine)) -> DataQueries:
    return PostgresDataQueries(engine)


def get_live_queries(engine: Engine = Depends(get_engine)) -> LiveQueries:
    return PostgresLiveQueries(engine)


def get_live_zone() -> ZoneInfo:
    return ZoneInfo(get_settings().app_timezone)


async def get_live_hub() -> LiveHub:
    """One per process, so that one reader serves every connection."""
    global _live_hub
    if _live_hub is None:
        _live_hub = LiveHub(
            lambda after: PostgresLiveQueries(get_engine()).changes_after(after)
        )
    return _live_hub


async def close_live_hub() -> None:
    if _live_hub is not None:
        await _live_hub.close()


def get_quota_policy() -> QuotaPolicy:
    settings = get_settings()
    return QuotaPolicy(
        settings.api_football_daily_budget,
        settings.api_football_per_minute_budget,
        settings.api_football_live_reserve,
    )
