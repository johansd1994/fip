"""What each job type runs: the same functions as the existing commands."""

from collections.abc import Callable

from sqlalchemy import Engine

from src.adapters.db.gold_store import refresh_team_match_metrics
from src.application.jobs import JobType
from src.pipelines.features.build import build_features_table, load_schema


def job_handlers(engine: Engine) -> dict[JobType, Callable[[], object]]:
    return {
        JobType.REFRESH_METRICS: lambda: refresh_team_match_metrics(engine),
        # Without an opening: the sealed season stays unread.
        JobType.BUILD_FEATURES: lambda: build_features_table(engine, load_schema()),
    }
