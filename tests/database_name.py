"""Which database the integration tests may use.

FIP_TEST_DATABASE selects it (default football_test), so parts of the suite can
run at the same time in separate processes, each with its own database.
"""

import os
import re


def require_test_database(name: str | None) -> None:
    # The name goes into CREATE DATABASE, so only a plain identifier is accepted.
    if not name or not re.fullmatch(r"[a-z][a-z0-9_]*_test", name):
        raise RuntimeError(
            "Refusing to use a database whose name lacks _test "
            "or is not lowercase letters, digits and underscores"
        )


def database_name() -> str:
    name = os.environ.get("FIP_TEST_DATABASE", "football_test")
    require_test_database(name)
    return name
