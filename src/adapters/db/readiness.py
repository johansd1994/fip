import logging

from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

logger = logging.getLogger(__name__)


class PostgresReadiness:
    def __init__(self, database_url: str) -> None:
        self.database_url = database_url

    def is_ready(self) -> bool:
        engine = create_engine(self.database_url, connect_args={"connect_timeout": 3})
        try:
            with engine.connect() as connection:
                return connection.execute(text("SELECT 1")).scalar_one() == 1
        except SQLAlchemyError:
            logger.warning("Database readiness check failed")
            return False
        finally:
            engine.dispose()
