"""The link-players command end to end: it reports and writes nothing."""

# The imported fixtures are used as parameters.
# ruff: noqa: F811

import hashlib
import lzma

import pytest
from sqlalchemy import text

from src.config.settings import Settings
from src.pipelines.datasets import cli
from tests.detail_rows import injury
from tests.eleven_rows import database as footy_database
from tests.eleven_rows import match, players_database, sheets_table
from tests.integration.test_quota_ledger import (
    database,  # noqa: F401  (fixture: guarded, migrated test database)
)
from tests.integration.test_snapshot_store import (
    engine,  # noqa: F401
    injuries,
    query,
    season,  # noqa: F401
    transform,
)

pytestmark = pytest.mark.integration


def sources(tmp_path):
    """Match 500 pairs with stored fixture 1000 (teams 1 and 2, season 2024)."""
    pl = footy_database(tmp_path / "pl.db", match(500, season=2024, home=901, away=902))
    sheets_table(
        pl,
        (500, 901, 100, 0, 0, None),  # unused: agrees with the absence
        (500, 901, 101, 1, 90, None),  # played: contradicts it
    )
    players = players_database(
        tmp_path / "players.db",
        [(100, "Álan Adams", "Á. Adams"), (101, "Bob Brown", "B. Brown")],
    )
    pinned = {}
    for name, path in (("pl.db.xz", pl), ("players.db.xz", players)):
        content = lzma.compress(path.read_bytes())
        target = tmp_path / "external" / "eleven_footy" / "v1" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        pinned[name] = hashlib.sha256(content).hexdigest()
    url = "url: 'https://github.com/{version}/{name}'"
    config = tmp_path / "datasets.yaml"
    config.write_text(
        f"eleven_footy: {{version: v1, {url}, "
        f"files: {{pl.db.xz: {{sha256: {pinned['pl.db.xz']}}}}}, "
        f"players: {{name: players.db.xz, sha256: {pinned['players.db.xz']}}}}}\n"
        f"openfootball: {{version: c1, {url}, files: {{}}}}\n"
        "leagues: {PL: 39}\n",
        encoding="utf-8",
    )
    return config, tmp_path / "external"


def link_teams(engine):
    """What the dataset import had already stored."""
    with engine.begin() as connection:
        for entity, external, api in (
            ("league", "PL", "39"),
            ("team", "901", "1"),
            ("team", "902", "2"),
        ):
            connection.execute(
                text(
                    f"INSERT INTO silver.{entity}_external_ids "
                    f"SELECT 'eleven_footy', :external, {entity}_id "
                    f"FROM silver.{entity}_external_ids "
                    "WHERE provider = 'api_football' AND external_id = :api"
                ),
                {"external": external, "api": api},
            )


def state(engine):
    tables = ("silver.player_external_ids", "metadata.entity_links")
    return [query(engine, f"SELECT count(*) AS n FROM {t}")[0]["n"] for t in tables]


def test_the_command_reports_links_and_writes_nothing(season, engine, tmp_path, capsys):
    injuries(
        season,
        injury(10, name="A. Adams"),
        injury(11, name="B. Brown"),
        injury(12, name="C. Clark"),
    )
    transform(season)
    link_teams(engine)
    before = state(engine)
    config, root = sources(tmp_path)
    output = tmp_path / "sample.md"
    settings = Settings(
        _env_file=None, database_url=engine.url.render_as_string(hide_password=False)
    )
    args = ["link-players", "--sample", "5", "--seed", "1", "--output", str(output)]
    assert cli.main(args, settings=settings, config=config, external=root) == 0
    printed = capsys.readouterr().out
    assert "Jugadores: 3. Vinculados: 1." in printed
    assert "initial_surname: 1" in printed
    assert "contradicted_by_absence: 1" in printed and "no_candidate: 1" in printed
    sample = output.read_text("utf-8")
    assert "| A. Adams | Álan Adams | Club 1 | 2024 |" in sample
    assert state(engine) == before
