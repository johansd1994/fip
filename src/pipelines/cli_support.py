"""What every pipeline command shares. Nothing here prints exception text."""

import sys
from collections.abc import Callable

from sqlalchemy import Engine, create_engine
from sqlalchemy.exc import SQLAlchemyError

from src.config.settings import Settings

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_CONFIG = 2
EXIT_STOPPED = 3

CONFIG_ERROR = "Configuración inválida: revisa las variables de entorno."


def print_error(message: str) -> None:
    print(message, file=sys.stderr)


def database_engine(settings: Settings) -> Engine:
    return create_engine(
        settings.database_url,
        hide_parameters=True,
        connect_args={"connect_timeout": 5},
    )


def run_with_engine(settings: Settings, action: Callable[[Engine], int]) -> int:
    """Run a command body; exception text can hold the URL or a key."""
    try:
        engine = database_engine(settings)
        try:
            return action(engine)
        finally:
            engine.dispose()
    except SQLAlchemyError:
        print_error(
            "Base de datos no disponible o sin migraciones "
            "(uv run alembic upgrade head)."
        )
    except KeyboardInterrupt:
        print_error("Interrumpido.")
    except Exception as error:
        print_error(f"Error inesperado: {type(error).__name__}.")
    return EXIT_FAILED
