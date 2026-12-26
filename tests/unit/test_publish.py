"""`models publish` over a synthetic final evaluation folder. All data is invented."""

import csv
import io
import json
from datetime import UTC, datetime

import pytest

from src.application.model_registry import RegistryError
from src.application.ports import SeasonOpening
from src.ml.baselines.score_matrix import outcome_probabilities, score_matrix
from src.pipelines.manifest import sha256, write_manifest
from src.pipelines.models.bundle import content_sha256, write_bundle
from src.pipelines.models.publish import publish_evaluation
from tests.fake_registry import FakeOpenings, FakeRegistry, version

COLUMNS = (
    "model,block,fixture_id,league,season,kickoff,cutoff,p_home,p_draw,p_away,"
    "cal_home,cal_draw,cal_away,expected_home,expected_away,omitted,flags,result"
).split(",")
BLOCKS = {  # block: (fixture, season, kickoff)
    "tuning-2023-01": (1, "2022", "2023-01-07T14:00:00+00:00"),
    "comparison-2023-08": (2, "2023", "2023-08-12T14:00:00+00:00"),
    "test-2024-08": (3, "2024", "2024-08-17T14:00:00+00:00"),
}
HOME, AWAY, RHO = 1.5, 1.0, -0.05


class Store:
    def __init__(self):
        self.calls = []

    def publish(self, rows, *, write):
        self.calls.append((list(rows), write))
        return len(rows)


def shares(model):
    """M2 and M3 take theirs from the matrix, as the evaluation did."""
    if model == "m3":
        matrix, omitted = score_matrix(HOME, AWAY, RHO)
        return outcome_probabilities(matrix), (HOME, AWAY), omitted
    goals = (HOME, AWAY) if model == "m0" else None
    return (0.5, 0.3, 0.2), goals, None


def csv_row(model, block):
    fixture, season, kickoff = BLOCKS[block]
    probabilities, goals, omitted = shares(model)
    cutoff = kickoff.replace("T14", "T13")
    return [
        model,
        block,
        fixture,
        "39",
        season,
        kickoff,
        cutoff,
        *map(repr, probabilities),
        *(("", "", "") if block.startswith("tuning") else ("0.4", "0.3", "0.3")),
        *(map(repr, goals) if goals else ("", "")),
        "" if omitted is None else repr(omitted),
        "imputed_features" if model == "m1" else "",
        "H",
    ]


class Evaluation:
    """Files on disk plus the registry and ledger that vouch for them."""

    def __init__(self, root, models=("m0", "m1", "m3")):
        self.out, self.artifacts = root / "out", root / "art"
        self.registry_root = root / "registry"
        self.out.mkdir()
        buffer = io.StringIO()
        writer = csv.writer(buffer, lineterminator="\n")
        writer.writerow(COLUMNS)
        files = {}
        for model in models:
            for block in BLOCKS:
                writer.writerow(csv_row(model, block))
                league = {"rho": RHO} if model == "m3" else {}
                files[f"params/{model}/{block}.json"] = json.dumps(
                    {"params": {"leagues": {"39": league}}, "block": block}
                ).encode()
        files["predictions.csv"] = buffer.getvalue().encode()
        for name, data in files.items():
            (self.artifacts / name).parent.mkdir(parents=True, exist_ok=True)
            (self.artifacts / name).write_bytes(data)
        versions, setup = [], {}
        for model in models:
            # The registered artefact holds the open blocks, never the test ones.
            kept = {
                name: data
                for name, data in files.items()
                if name.startswith(f"params/{model}/") and "test-" not in name
            }
            manifest = {"files": {n: sha256(d) for n, d in kept.items()}}
            found = version(
                f"{model}-synthetic",
                family=model,
                artifact_sha256=content_sha256(manifest),
                evaluation_sha256=model.ljust(64, "0"),
            )
            write_bundle(self.registry_root / found.version_id, manifest, kept)
            versions.append(found)
            setup[model] = {
                "version_id": found.version_id,
                "artifact_sha256": found.artifact_sha256,
            }
        content = {
            "season": "2024",
            "setup": {"versions": setup},
            "outputs": {f"artifacts/{n}": sha256(d) for n, d in files.items()},
        }
        self.manifest = write_manifest(self.out, content)
        self.registry = FakeRegistry(*versions)
        self.ledger = FakeOpenings()
        self.finish(self.manifest["content_sha256"])
        self.store = Store()

    def finish(self, content):
        opening = self.ledger.record(
            SeasonOpening("2024", "medir", "a" * 40, "1" * 64, "m1-synthetic")
        )
        self.ledger.complete(opening.opening_id, content)

    def publish(self, write=True):
        return publish_evaluation(
            self.registry,
            self.ledger,
            self.store,
            self.out,
            self.artifacts,
            self.registry_root,
            write=write,
        )

    def rows(self):
        self.publish()
        return {(r.version_id[:2], r.block): r for r in self.store.calls[-1][0]}


@pytest.fixture
def evaluation(tmp_path):
    return Evaluation(tmp_path)


def test_only_the_comparison_and_test_blocks_are_published(evaluation):
    rows = evaluation.rows()
    assert sorted(rows) == [
        (model, block)
        for model in ("m0", "m1", "m3")
        for block in ("comparison-2023-08", "test-2024-08")
    ]
    report = evaluation.publish()
    assert report.rows == {"m0-synthetic": 2, "m1-synthetic": 2, "m3-synthetic": 2}
    assert report.new == 6


def test_the_official_probabilities_are_the_uncalibrated_ones(evaluation):
    row = evaluation.rows()["m1", "test-2024-08"]
    assert row.probabilities == (0.5, 0.3, 0.2)
    assert row.warnings == ("imputed_features",)
    assert row.cutoff_at == datetime(2024, 8, 17, 13, tzinfo=UTC)
    assert (row.fixture_id, row.league, row.season) == (3, "39", "2024")


def test_goals_and_matrix_only_where_the_model_has_them(evaluation):
    rows = evaluation.rows()
    elo, base = rows["m1", "test-2024-08"], rows["m0", "test-2024-08"]
    assert elo.expected_goals is None and elo.matrix is None and elo.rho is None
    assert base.expected_goals == (HOME, AWAY)
    assert base.matrix is None and base.tail is None
    found = rows["m3", "test-2024-08"]
    matrix, omitted = score_matrix(HOME, AWAY, RHO)
    assert found.rho == RHO and found.tail == omitted
    assert found.matrix == matrix.tolist()


def test_provenance_says_whether_the_registered_artifact_holds_the_block(evaluation):
    rows = evaluation.rows()
    for model in ("m0", "m1", "m3"):
        assert rows[model, "comparison-2023-08"].from_registered_artifact is True
        assert rows[model, "test-2024-08"].from_registered_artifact is False
    found = rows["m3", "test-2024-08"]
    stored = (evaluation.artifacts / "params/m3/test-2024-08.json").read_bytes()
    assert found.params_sha256 == sha256(stored)
    assert found.evaluation_sha256 == evaluation.manifest["content_sha256"]


def test_a_dry_run_asks_for_no_write(evaluation):
    evaluation.publish(write=False)
    assert evaluation.store.calls[-1][1] is False


def tamper(path, old=b"0.5", new=b"0.6"):
    data = path.read_bytes()
    assert old in data
    path.write_bytes(data.replace(old, new, 1))


def csv_file(e):
    tamper(e.artifacts / "predictions.csv")


def manifest_edited(e):
    tamper(e.out / "manifest.json", b'"season": "2024"', b'"season": "2025"')


def manifest_and_csv_replaced_together(e):
    """Self-consistent files, but not the run the ledger recorded."""
    csv_file(e)
    path = e.out / "manifest.json"
    content = json.loads(path.read_text("utf-8"))["content"]
    data = (e.artifacts / "predictions.csv").read_bytes()
    content["outputs"]["artifacts/predictions.csv"] = sha256(data)
    write_manifest(e.out, content)


def superseded_by_a_later_run(e):
    e.finish("f" * 64)


def never_finished(e):
    e.ledger.rows.clear()


def params_file(e):
    tamper(e.artifacts / "params/m3/test-2024-08.json", b"-0.05", b"-0.04")


def registry_manifest(e):
    tamper(e.registry_root / "m1-synthetic/manifest.json", b'"files"', b'"other_files"')


def version_missing(e):
    del e.registry.stored["m1-synthetic"]


def missing_csv(e):
    (e.artifacts / "predictions.csv").unlink()


@pytest.mark.parametrize(
    "damage",
    [
        csv_file,
        manifest_edited,
        manifest_and_csv_replaced_together,
        superseded_by_a_later_run,
        never_finished,
        params_file,
        registry_manifest,
        version_missing,
        missing_csv,
    ],
)
def test_nothing_is_published_on_a_mismatch(evaluation, damage):
    damage(evaluation)
    with pytest.raises(RegistryError):
        evaluation.publish()
    assert evaluation.store.calls == []


def test_a_matrix_that_does_not_give_the_served_shares_is_refused(tmp_path):
    """rho comes from another file than the probabilities: they must agree."""
    evaluation = Evaluation(tmp_path)
    path = evaluation.out / "manifest.json"
    content = json.loads(path.read_text("utf-8"))["content"]
    name = "params/m3/test-2024-08.json"
    tamper(evaluation.artifacts / name, b"-0.05", b"-0.04")
    data = (evaluation.artifacts / name).read_bytes()
    content["outputs"][f"artifacts/{name}"] = sha256(data)
    evaluation.ledger.rows.clear()
    evaluation.finish(write_manifest(evaluation.out, content)["content_sha256"])
    with pytest.raises(RegistryError, match="matriz"):
        evaluation.publish()
    assert evaluation.store.calls == []
