"""Registering an evaluation and serving the champion, without a database."""

import csv
import json
import re
import shutil
import subprocess
import sys
from dataclasses import replace

import pytest

from src.application.model_registry import RegistryError, promote
from src.application.ports import ModelMetric
from src.config.settings import ROOT
from src.pipelines.manifest import sha256, write_manifest
from src.pipelines.models import bundle, cli
from src.pipelines.models import registry as pipeline
from src.pipelines.models.boosting import write_boosting
from src.pipelines.models.predict import (
    PredictionError,
    predict_champion,
    predict_fixture,
)
from src.pipelines.models.registry import check_version, register_evaluation
from tests.fake_registry import FakeRegistry
from tests.synthetic_models import world
from tests.unit.test_boosting_walk import GRIDS as BOOSTING_GRIDS
from tests.unit.test_model_pipeline import SCHEMA, write


def commit_tree(path):
    """The synthetic run used a dirty tree, which registering refuses."""
    manifest = json.loads((path / "out" / "manifest.json").read_text("utf-8"))
    content = manifest["content"] | {"git": {"commit": "a" * 40, "dirty": False}}
    return write_manifest(path / "out", content)


@pytest.fixture(scope="module")
def data():
    return world(leagues=("39",), first_fixture=9_000_000)


@pytest.fixture(scope="module")
def evaluated(data, tmp_path_factory):
    path = tmp_path_factory.mktemp("evaluated")
    write(data, path)
    return path, commit_tree(path)


@pytest.fixture(scope="module")
def boosted(data, tmp_path_factory):
    path = tmp_path_factory.mktemp("boosted")
    write_boosting(data, path / "out", path / "art", SCHEMA, BOOSTING_GRIDS, workers=1)
    return path, commit_tree(path)


def register(registry, path, root, **options):
    return register_evaluation(registry, path / "out", path / "art", root, **options)


@pytest.fixture(scope="module")
def registered(evaluated, boosted, tmp_path_factory):
    root = tmp_path_factory.mktemp("registry")
    registry = FakeRegistry()
    register(registry, evaluated[0], root)
    register(registry, boosted[0], root)
    return registry, root


@pytest.fixture
def own(registered, tmp_path):
    """A registry and bundles that a test may break."""
    shutil.copytree(registered[1], tmp_path / "registry")
    return FakeRegistry(*registered[0].stored.values()), tmp_path / "registry"


def named(registry, path_and_manifest, model):
    return registry.stored[f"{model}-{path_and_manifest[1]['content_sha256'][:12]}"]


def rows(path, model):
    with (path / "art" / "predictions.csv").open(encoding="utf-8", newline="") as f:
        return [r for r in csv.DictReader(f) if r["model"] == model]


def row_of(path, model, fixture):
    (row,) = [r for r in rows(path, model) if int(r["fixture_id"]) == fixture]
    return [row["p_home"], row["p_draw"], row["p_away"]]


def shares(found):
    return [repr(p) for p in found.prediction.probabilities]


def crown(registry, found, data, root):
    promote(
        registry,
        found.version_id,
        "motivo",
        against_rule=True,
        check=lambda v: check_version(v, data, SCHEMA, root),
    )


def test_registering_keeps_the_decision_models_and_m0(
    registered, evaluated, boosted, data
):
    registry, root = registered
    families = [v.family for v in registry.versions()]
    assert sorted(families) == ["m0"] * 2 + ["m1"] * 2 + [
        "m2",
        "m3",
        "m4",
        "m5",
        "m6",
    ]
    content = evaluated[1]["content"]
    found = named(registry, evaluated, "m1")
    assert found.hyperparameters == content["hyperparameters"]["m1"]
    assert found.fallback_hyperparameters == content["hyperparameters"]["m0"]
    assert found.chosen_by_rule == (content["decision"]["choice"] == "m1")
    assert found.code_revision == "a" * 40 and found.mlflow_run_id is None
    assert found.evaluation_sha256 == evaluated[1]["content_sha256"]
    assert found.artifact_path == found.version_id
    assert found.dataset_sha256 == content["dataset_sha256"]
    bundle = root / found.artifact_path
    stored = {p.relative_to(bundle).as_posix() for p in bundle.rglob("*.json")}
    block = "comparison-2023-08.json"
    assert {"manifest.json", "samples.json", f"params/m1/{block}"} <= stored
    assert f"params/m0/{block}" in stored
    assert not any(name.startswith("params/m2/") for name in stored)
    metrics = registry.metric_rows[found.version_id]
    assert {m.split for m in metrics} == {"validation"}
    assert {(m.segment, m.metric) for m in metrics} >= {
        ("all", "log_loss"),
        ("new_teams", "brier"),
    }
    for one in registry.versions():
        check_version(one, data, SCHEMA, root)


def test_registering_again_duplicates_nothing(own, evaluated):
    registry, root = own
    before = {p: p.read_bytes() for p in root.rglob("params/**/*.json")}
    count = len(registry.versions())
    found = register(registry, evaluated[0], root)
    assert [new for _, new in found] == [False] * 5
    assert len(registry.versions()) == count
    assert {p: p.read_bytes() for p in root.rglob("params/**/*.json")} == before


def test_registering_again_repairs_only_what_is_damaged(own, evaluated, monkeypatch):
    registry, root = own
    found = named(registry, evaluated, "m1")
    append_space(parameters(root, found))
    written = []

    def write_bundle(folder, *arguments):
        written.append(folder.name)
        bundle.write_bundle(folder, *arguments)

    monkeypatch.setattr(pipeline, "write_bundle", write_bundle)
    register(registry, evaluated[0], root)
    assert written == [found.version_id]  # a crash cannot harm the healthy ones
    bundle.open_bundle(root, found).verify()


def test_one_model_can_be_registered_alone(boosted, tmp_path):
    registry = FakeRegistry()
    found = register(registry, boosted[0], tmp_path, model="m5")
    assert [v.family for v in registry.versions()] == ["m5"]
    assert [new for _, new in found] == [True]
    for name in ("m5_elo", "m2", "m9"):
        with pytest.raises(RegistryError, match="m0, m1, m5, m6"):
            register(registry, boosted[0], tmp_path, model=name)


def broken(evaluated, tmp_path, change):
    shutil.copytree(evaluated[0], tmp_path / "evaluation")
    change(tmp_path / "evaluation", evaluated[1]["content"])
    return tmp_path / "evaluation"


def dirty(path, content):
    write_manifest(path / "out", content | {"git": {"commit": "a", "dirty": True}})


def without_metrics(path, content):
    write_manifest(path / "out", {k: v for k, v in content.items() if k != "metrics"})


def altered_manifest(path, content):
    name = path / "out" / "manifest.json"
    name.write_text(name.read_text("utf-8").replace('"choice"', '"chosen"'), "utf-8")


def altered_params(path, content):
    name = path / "art" / "params" / "m4" / "comparison-2023-09.json"
    name.write_text(name.read_text("utf-8") + " ", encoding="utf-8")


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (dirty, "cambios sin commit"),
        (without_metrics, "repite"),
        (altered_manifest, "manifest"),
        (altered_params, "hash"),
    ],
)
def test_registering_refuses_and_writes_nothing(evaluated, tmp_path, change, message):
    path = broken(evaluated, tmp_path, change)
    registry = FakeRegistry()
    with pytest.raises((RegistryError, PredictionError), match=message):
        register(registry, path, tmp_path / "registry")
    assert not registry.versions()
    assert not (tmp_path / "registry").exists()


def test_a_failed_insert_leaves_no_bundles(evaluated, tmp_path):
    with pytest.raises(RuntimeError):
        register(FakeRegistry(fail_on_add=True), evaluated[0], tmp_path)
    assert not list(tmp_path.iterdir())
    register(FakeRegistry(), evaluated[0], tmp_path, model="m1")
    with pytest.raises(RuntimeError):
        register(FakeRegistry(fail_on_add=True), evaluated[0], tmp_path)
    assert len(list(tmp_path.iterdir())) == 1  # the one that was there before


def parameters(root, found, model="m1", block="comparison-2023-08"):
    return root / found.artifact_path / "params" / model / f"{block}.json"


def append_space(path):
    path.write_text(path.read_text("utf-8") + " ", encoding="utf-8")


def rewritten(root, found):
    """Another file under a manifest that agrees with it, not the registered one."""
    bundle = root / found.artifact_path
    append_space(bundle / "samples.json")
    content = json.loads((bundle / "manifest.json").read_text("utf-8"))["content"]
    content["files"]["samples.json"] = sha256((bundle / "samples.json").read_bytes())
    write_manifest(bundle, content)


@pytest.mark.parametrize(
    "damage",
    [
        rewritten,
        lambda root, v: append_space(parameters(root, v)),
        lambda root, v: parameters(root, v).unlink(),
        lambda root, v: append_space(root / v.artifact_path / "samples.json"),
        lambda root, v: shutil.rmtree(root / v.artifact_path),
    ],
)
def test_a_damaged_artifact_cannot_be_promoted(own, evaluated, data, damage):
    registry, root = own
    found = named(registry, evaluated, "m1")
    damage(root, found)
    with pytest.raises(RegistryError, match="artefacto"):
        crown(registry, found, data, root)
    assert registry.champion() is None and not registry.history()


def test_promotion_needs_the_current_schema_and_data(own, evaluated, data):
    registry, root = own
    found = named(registry, evaluated, "m1")
    with pytest.raises(RegistryError, match="esquema"):
        check_version(replace(found, schema_sha256="0" * 64), data, SCHEMA, root)
    other = world(leagues=("39",), seed=2, first_fixture=9_000_000)
    with pytest.raises(RegistryError, match="datos cambiaron"):
        check_version(found, other, SCHEMA, root)


def test_promotion_needs_the_stored_predictions_bit_for_bit(own, evaluated, data):
    registry, root = own
    found = named(registry, evaluated, "m1")
    bundle = root / found.artifact_path
    samples = json.loads((bundle / "samples.json").read_text("utf-8"))
    assert len({s["block"] for s in samples if s["model"] == "m1"}) > 6
    last = samples[-1]["probabilities"]
    last[0] = repr(float(last[0]) + 1e-12)
    (bundle / "samples.json").write_text(json.dumps(samples), encoding="utf-8")
    # Consistent hashes: only the reproduction can tell.
    content = json.loads((bundle / "manifest.json").read_text("utf-8"))["content"]
    content["files"]["samples.json"] = sha256((bundle / "samples.json").read_bytes())
    signed = write_manifest(bundle, content)["content_sha256"]
    with pytest.raises(RegistryError, match="reproduce"):
        check_version(replace(found, artifact_sha256=signed), data, SCHEMA, root)


@pytest.mark.parametrize("model", ["m1", "m3", "m5", "m6"])
def test_predict_serves_the_champion(own, evaluated, boosted, data, model):
    registry, root = own
    source = boosted if model in ("m5", "m6") else evaluated
    found = named(registry, source, model)
    crown(registry, found, data, root)
    fixture = data.matches[-1].fixture_id
    served = predict_champion(data, registry, SCHEMA, root, fixture)
    assert (served.model, served.champion, served.notice) == (
        model,
        found.version_id,
        "",
    )
    assert shares(served) == row_of(source[0], model, fixture)


SERVED = "comparison-2024-06"  # the block of the last match


@pytest.mark.parametrize(
    ("damage", "how"),
    [
        (lambda root, v: append_space(parameters(root, v)), "guardado"),
        (lambda root, v: parameters(root, v, "m0", SERVED).unlink(), "reajustado"),
        (lambda root, v: shutil.rmtree(root / v.artifact_path), "reajustado"),
        (lambda root, v: append_space(root / v.artifact_path / "manifest.json"), None),
        (
            lambda root, v: (root / v.artifact_path / "manifest.json").write_text("{}"),
            "reajustado",
        ),
    ],
)
def test_a_damaged_champion_falls_back_to_m0_and_says_so(
    own, evaluated, data, damage, how
):
    registry, root = own
    found = named(registry, evaluated, "m1")
    crown(registry, found, data, root)
    damage(root, found)
    fixture = data.matches[-1].fixture_id
    assert f"comparison-{data.matches[-1].kickoff:%Y-%m}" == SERVED
    served = predict_champion(data, registry, SCHEMA, root, fixture)
    if how is None:  # trailing spaces do not change the manifest's content
        assert served.model == "m1" and not served.notice
        return
    assert served.model == "m0" and found.version_id in served.notice
    assert how in served.notice
    assert shares(served) == row_of(evaluated[0], "m0", fixture)


def test_a_file_lost_after_the_check_also_falls_back(own, evaluated, data, monkeypatch):
    registry, root = own
    found = named(registry, evaluated, "m1")
    crown(registry, found, data, root)
    verify = bundle.Bundle.verify

    def verify_then_lose(self):
        verify(self)
        parameters(root, found, block=SERVED).unlink()

    monkeypatch.setattr(bundle.Bundle, "verify", verify_then_lose)
    fixture = data.matches[-1].fixture_id
    served = predict_champion(data, registry, SCHEMA, root, fixture)
    assert served.model == "m0" and served.notice


def test_no_champion_or_other_data_is_said(own, evaluated, data):
    registry, root = own
    fixture = data.matches[-1].fixture_id
    with pytest.raises(PredictionError, match="No hay un campeón") as error:
        predict_champion(data, registry, SCHEMA, root, fixture)
    named_commands = re.findall(r"models\.cli (\w+)", str(error.value))
    assert named_commands == ["register", "promote"]
    crown(registry, named(registry, evaluated, "m1"), data, root)
    other = world(leagues=("39",), seed=2, first_fixture=9_000_000)
    with pytest.raises(PredictionError, match="cambiaron"):
        predict_champion(other, registry, SCHEMA, root, fixture)


def test_an_evaluation_folder_also_serves_boosting(boosted, evaluated, data):
    fixture = data.matches[-1].fixture_id
    for model in ("m5", "m6"):
        path = boosted[0]
        served = predict_fixture(
            data, path / "out", path / "art", SCHEMA, fixture, model
        )
        assert shares(served) == row_of(path, model, fixture)
    path = evaluated[0]
    with pytest.raises(PredictionError, match="evaluate-boosting"):
        predict_fixture(data, path / "out", path / "art", SCHEMA, fixture, "m5")


@pytest.fixture
def command(data, monkeypatch, capsys):
    """The CLI with the data and the registry served without a database."""
    monkeypatch.setattr(cli, "run_with_engine", lambda _, action: action(None))
    monkeypatch.setattr(cli, "load_data", lambda *_: data)

    def run(registry, *arguments):
        monkeypatch.setattr(cli, "PostgresModelRegistry", lambda _: registry)
        code = cli.main(list(arguments), settings=object())
        return code, capsys.readouterr()

    return run


def test_the_registry_commands(command, evaluated, data, tmp_path):
    path, manifest = evaluated
    registry, root = FakeRegistry(), ["--registry", str(tmp_path)]
    predict = ["predict", "--fixture-id", str(data.matches[-1].fixture_id), *root]
    code, output = command(registry, *predict)
    assert code == 1 and "No hay un campeón" in output.err
    folders = ["--out", str(path / "out"), "--artifacts", str(path / "art")]
    code, output = command(registry, "register", *folders, *root)
    assert code == 0 and "5 nuevas" in output.out
    choice = manifest["content"]["decision"]["choice"]
    other = "m4" if choice != "m4" else "m3"
    ids = {v.family: v.version_id for v in registry.versions()}
    promote_other = ["promote", "--version", ids[other], "--reason", "prueba", *root]
    code, output = command(registry, *promote_other)
    assert code == 1 and "--against-rule" in output.err
    code, output = command(registry, *promote_other, "--against-rule")
    assert code == 0 and "contra la regla" in output.out
    code, output = command(
        registry, "promote", "--version", ids[choice], "--reason", "regla", *root
    )
    assert code == 0 and ids[choice] in output.out
    code, output = command(registry, "rollback", "--reason", "volver", *root)
    assert code == 0 and ids[other] in output.out
    code, output = command(registry, "rollback", "--reason", "otra vez", *root)
    assert code == 1 and "no hay a dónde volver" in output.err
    code, output = command(registry, "list")
    assert code == 0
    for text in (ids[choice], "campeón", "retirado", "[", "volver", "vuelta atrás"):
        assert text in output.out
    code, output = command(registry, *predict)
    assert code == 0 and f"Versión: {ids[other]}" in output.out
    shutil.rmtree(tmp_path / ids[other])
    code, output = command(registry, *predict)
    assert code == 0 and "AVISO" in output.out and "Modelo: m0" in output.out
    assert "Versión:" not in output.out  # M0 answered, not that version


def test_registering_links_a_tracked_run(command, evaluated, tmp_path):
    path, manifest = evaluated
    runs = {manifest["content_sha256"]: "run-7"}
    (tmp_path / "runs.json").write_text(json.dumps(runs), encoding="utf-8")
    registry = FakeRegistry()
    arguments = ["register", "--out", str(path / "out"), "--model", "m1"]
    arguments += ["--artifacts", str(path / "art"), "--mlflow", str(tmp_path)]
    code, _ = command(registry, *arguments, "--registry", str(tmp_path / "r"))
    assert code == 0
    assert [v.mlflow_run_id for v in registry.versions()] == ["run-7"]


def test_only_track_imports_mlflow(evaluated, tmp_path):
    """A clean process: the first import of mlflow takes about 20 s."""
    path = evaluated[0]
    script = f"""
import sys
from src.pipelines.models import cli
from tests.fake_registry import FakeRegistry
registry = FakeRegistry()
cli.run_with_engine = lambda _, action: action(None)
cli.PostgresModelRegistry = lambda _: registry
for command in (
    ["register", "--out", {str(path / "out")!r}, "--artifacts", {str(path / "art")!r},
     "--registry", {str(tmp_path)!r}],
    ["list"],
):
    assert cli.main(command, settings=object()) == 0
print("mlflow" in sys.modules)
"""
    found = subprocess.run(
        [sys.executable, "-c", script], cwd=ROOT, capture_output=True, text=True
    )
    assert found.returncode == 0, found.stderr
    assert found.stdout.split()[-1] == "False"


def test_list_shows_validation_and_test_when_present(command, own):
    registry, _ = own
    first, second, *_ = registry.stored
    for name, split, value in (
        (first, "validation", 0.9),
        (first, "test", 0.7),
        (second, "test", 0.8),
    ):
        metric = ModelMetric(split, "all", "log_loss", value, 10, None, None)
        registry.metric_rows[name] = [
            m
            for m in registry.metric_rows.get(name, [])
            if (m.split, m.segment, m.metric) != (split, "all", "log_loss")
        ] + [metric]
    code, output = command(registry, "list")
    lines = {
        line.split()[0]: line
        for line in output.out.splitlines()
        if line.startswith("  m")
    }
    assert code == 0
    assert "0.9000 n=10  test 0.7000 n=10" in lines[first]
    assert "s/d" not in lines[first] and "test 0.8000" in lines[second]
    assert "test" not in lines[list(registry.stored)[2]]


def test_a_damaged_run_index_only_costs_the_links(command, evaluated, tmp_path):
    path = evaluated[0]
    (tmp_path / "runs.json").write_text('{"a": ', encoding="utf-8")
    registry = FakeRegistry()
    arguments = ["register", "--out", str(path / "out"), "--model", "m1"]
    arguments += ["--artifacts", str(path / "art"), "--mlflow", str(tmp_path)]
    code, output = command(registry, *arguments, "--registry", str(tmp_path / "r"))
    assert code == 0, output.err
    assert "runs.json" in output.err and "sin enlazar" in output.err
    assert [v.mlflow_run_id for v in registry.versions()] == [None]
    assert (tmp_path / "runs.json").read_text("utf-8") == '{"a": '


@pytest.mark.parametrize("fixture", ["evaluated", "boosted"])
def test_missing_metrics_name_the_command_of_that_folder(request, tmp_path, fixture):
    path = broken(request.getfixturevalue(fixture), tmp_path, without_metrics)
    expected = "evaluate-boosting" if fixture == "boosted" else "evaluate"
    with pytest.raises(RegistryError, match=f"repite {expected}\\.$"):
        register(FakeRegistry(), path, tmp_path / "registry")


class Committed(FakeRegistry):
    """The rows are stored and the answer is lost."""

    def add(self, entries):
        super().add(entries)
        raise RuntimeError("connection lost")


def test_a_failed_add_keeps_the_folders_of_stored_versions(evaluated, tmp_path):
    registry = Committed()
    with pytest.raises(RuntimeError, match="connection lost"):
        register(registry, evaluated[0], tmp_path)
    assert {p.name for p in tmp_path.iterdir()} == set(registry.stored)


def test_an_unreadable_registry_keeps_every_folder(evaluated, tmp_path):
    class Down(FakeRegistry):
        calls = 0

        def add(self, entries):
            raise RuntimeError("down")

        def versions(self):
            self.calls += 1
            if self.calls > 1:
                raise ConnectionError("still down")
            return []

    with pytest.raises(RuntimeError, match="^down$"):
        register(Down(), evaluated[0], tmp_path)
    assert len(list(tmp_path.iterdir())) == 5
