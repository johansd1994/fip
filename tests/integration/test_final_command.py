"""`models final` on a test database. All data is synthetic."""

import csv
import json

import pytest
from sqlalchemy import Engine, event

from src.adapters.db.eda_queries import read_only
from src.adapters.db.feature_store import read_inputs, read_labels
from src.adapters.db.gold_store import refresh_team_match_metrics
from src.adapters.db.model_registry import PostgresModelRegistry
from src.adapters.db.prediction_queries import PostgresPredictionQueries
from src.adapters.db.read_engine import create_read_engine
from src.adapters.db.season_openings import PostgresOpeningLedger
from src.analytics.cohort import Opening
from src.application.queries.predictions import GetPrediction
from src.pipelines.features.build import load_schema
from src.pipelines.models import cli, final
from src.pipelines.models.boosting import write_boosting
from src.pipelines.models.data import load_data
from src.pipelines.models.evaluate import write_evaluation
from src.pipelines.models.registry import register_evaluation
from tests.integration.test_gold_metrics import (
    calendar,
    engine,  # noqa: F401  (fixture: clean test database)
    query,
)
from tests.integration.test_model_evaluation import (
    ROUNDS,
    season_rows,
    seed,
    settings,  # noqa: F401  (fixture)
)
from tests.integration.test_quota_ledger import (
    database,  # noqa: F401  (fixture: guarded, migrated test database)
)
from tests.integration.test_registry_store import clean_registry
from tests.unit.test_boosting_walk import GRIDS as BOOSTING_GRIDS
from tests.unit.test_registry_pipeline import commit_tree
from tests.unit.test_walk import GRIDS

pytestmark = pytest.mark.integration

FEATURES = (
    'SELECT fixture_id, snapshot_no, input_hash, "values", xmin::text AS tx '
    "FROM gold.match_features ORDER BY fixture_id, snapshot_no"
)


@pytest.fixture
def prepared(engine, tmp_path, monkeypatch):  # noqa: F811
    """Both evaluations registered and M1 champion, with 2024/25 in silver."""
    clean_registry(engine)
    seed(engine, sealed=None)
    schema = load_schema()
    registry, root = PostgresModelRegistry(engine), tmp_path / "registry"
    data = load_data(engine, schema)
    for name, write, options in (
        ("e", write_evaluation, {"grids": GRIDS}),
        ("b", write_boosting, {"grids": BOOSTING_GRIDS, "workers": 1}),
    ):
        folder = tmp_path / name
        write(data, folder / "out", folder / "art", schema, **options)
        commit_tree(folder)
        register_evaluation(registry, folder / "out", folder / "art", root)
    pool = final.fitter
    monkeypatch.setattr(final, "fitter", lambda _, seconds: pool(1, seconds))
    monkeypatch.setattr(cli, "git_state", lambda: {"commit": "a", "dirty": False})
    monkeypatch.setattr(cli, "head_is_pushed", lambda: True)
    champion = next(v for v in registry.versions() if v.family == "m1")
    yield champion, root
    clean_registry(engine)


@pytest.fixture
def seen():
    """What each statement asked for, in order: openings and readable seasons."""
    found = []

    def spy(connection, cursor, statement, parameters, context, executemany):
        if "INSERT INTO ml.season_openings" in statement:
            found.append("opening")
        elif isinstance(parameters, dict) and any(
            isinstance(value, list) and "2024" in value for value in parameters.values()
        ):  # whatever the parameter is called
            found.append("sealed read")

    event.listen(Engine, "before_cursor_execute", spy)
    yield found
    event.remove(Engine, "before_cursor_execute", spy)


def test_the_readers_keep_the_season_sealed_by_default(engine):  # noqa: F811
    seed(engine, sealed=None)
    with read_only(engine) as connection:
        for opening, seasons in (
            (None, {"2022", "2023"}),
            (Opening("2025"), {"2022", "2023"}),
            (Opening("2024"), {"2022", "2023", "2024"}),
        ):
            inputs = read_inputs(connection, opening)
            assert {r.season for r in inputs.requests} == seasons
            assert {r.season for r in inputs.revisions} == seasons
            assert len(read_labels(connection, opening)) >= 2 * ROUNDS * len(seasons)
        assert len(read_labels(connection)) < len(
            read_labels(connection, Opening("2024"))
        )


def test_rehearse_fail_open_and_repeat(
    engine, settings, prepared, seen, tmp_path, capsys, monkeypatch  # noqa: F811
):
    champion, root = prepared
    ledger = PostgresOpeningLedger(engine)

    def run(*arguments):
        capsys.readouterr()
        code = cli.main(list(arguments), settings=settings)
        output = capsys.readouterr()
        return code, output.out + output.err

    promote = ["promote", "--version", champion.version_id, "--reason", "prueba"]
    where = ["--registry", str(root)]
    code, printed = run(*promote, "--against-rule", *where)
    assert code == 0, printed
    before = query(engine, FEATURES)
    command = ["final", *where, "--out", str(tmp_path / "final")]
    command += ["--artifacts", str(tmp_path / "final-art")]
    code, printed = run(*command)
    assert code == 0, printed
    assert "Ensayo" in printed and not seen and not ledger.history("2024")

    # The opening is committed before the read, so a failure leaves its trace.
    opening = [*command, "--open-season", "2024", "--reason", "medir"]
    load = cli.load_opened_data

    def fail(*arguments):
        [row] = ledger.history("2024")  # seen from another connection
        assert row.content_sha256 is None
        raise RuntimeError("synthetic failure")

    monkeypatch.setattr(cli, "load_opened_data", fail)
    assert run(*opening)[0] == 1
    assert len(ledger.history("2024")) == 1
    monkeypatch.setattr(cli, "load_opened_data", load)

    seen.clear()
    code, printed = run(*opening)
    assert code == 0, printed
    assert seen[0] == "opening" and "sealed read" in seen
    failed, finished = ledger.history("2024")
    assert failed.content_sha256 is None and finished.content_sha256
    assert finished.champion_version_id == champion.version_id
    assert query(engine, FEATURES) == before  # nothing written for any season
    registry = PostgresModelRegistry(engine)
    assert len(registry.metrics("all", "log_loss", "test")) == 7
    assert registry.champion("result_90", "pre_match").version_id == champion.version_id
    assert "test " in run("list")[1]
    # The open-season dataset did not move: the champion keeps serving.
    fixture = str(before[-1]["fixture_id"])
    code, printed = run("predict", "--fixture-id", fixture, *where)
    assert code == 0 and f"Versión: {champion.version_id}" in printed

    code, printed = run(*opening)
    assert code == 0, printed
    assert ledger.history("2024")[-1].content_sha256 == finished.content_sha256
    # Other data in the opened season: the same setup no longer gives the same.
    calendar(engine, *season_rows(2024, (5, 0)), season=2024, days=1)
    refresh_team_match_metrics(engine)
    code, printed = run(*opening)
    assert code == 1 and "distinto" in printed
    assert ledger.history("2024")[-1].content_sha256 is None


def test_publish_serves_exactly_what_the_evaluation_wrote(
    engine, settings, prepared, tmp_path, capsys  # noqa: F811
):
    champion, root = prepared

    def run(*arguments):
        capsys.readouterr()
        code = cli.main(list(arguments), settings=settings)
        output = capsys.readouterr()
        return code, output.out + output.err

    where = ["--registry", str(root)]
    folders = ["--out", str(tmp_path / "final"), "--artifacts", str(tmp_path / "art")]
    reason = ["--reason", "prueba"]
    promote = ["promote", "--version", champion.version_id, "--against-rule"]
    assert run(*promote, *reason, *where)[0] == 0
    opening = ["final", "--open-season", "2024", *reason, *where, *folders]
    code, printed = run(*opening)
    assert code == 0, printed

    publish = ["publish", *where, *folders]
    code, printed = run(*publish)
    assert code == 0 and "Ensayo" in printed, printed
    assert query(engine, "SELECT count(*) AS n FROM ml.predictions")[0]["n"] == 0
    with (tmp_path / "art" / "predictions.csv").open(encoding="utf-8", newline="") as f:
        written = list(csv.DictReader(f))
    expected = [r for r in written if not r["block"].startswith("tuning")]
    code, printed = run(*publish, "--write")
    assert code == 0 and f"Publicadas: {len(expected)} nuevas" in printed, printed
    code, printed = run(*publish, "--write")
    assert code == 0 and "Publicadas: 0 nuevas" in printed, printed

    content = json.loads((tmp_path / "final" / "manifest.json").read_text("utf-8"))
    ids = {
        m: v["version_id"] for m, v in content["content"]["setup"]["versions"].items()
    }
    reader = create_read_engine(settings.database_url)
    serve = GetPrediction(PostgresPredictionQueries(reader))
    for row in expected:
        found = serve.execute(int(row["fixture_id"]), ids[row["model"]]).prediction
        shares = found.probabilities
        assert [shares.home, shares.draw, shares.away] == [
            float(row[k]) for k in ("p_home", "p_draw", "p_away")
        ]
        goals = found.expected_goals
        assert (goals is None) == (row["expected_home"] == "")
        if goals:
            assert goals.home == float(row["expected_home"])
            assert goals.away == float(row["expected_away"])
        assert (found.joint_distribution is None) == (row["omitted"] == "")
        if found.joint_distribution:
            assert found.joint_distribution.tail == float(row["omitted"])
        test = row["block"].startswith("test")
        assert found.provenance.from_registered_artifact is not test
        assert found.cutoff_at.isoformat() == row["cutoff"]
    for tuned in (r for r in written if r["block"].startswith("tuning")):
        found = serve.execute(int(tuned["fixture_id"]), ids[tuned["model"]])
        assert found.prediction is None
        assert found.unavailable_reason == "outside_published_period"
    reader.dispose()

    (tmp_path / "art" / "predictions.csv").write_bytes(b"tampered")
    code, printed = run(*publish, "--write")
    assert code == 1 and "predictions.csv" in printed
