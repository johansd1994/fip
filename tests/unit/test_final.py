"""`models final` on a synthetic three-season world, without a database."""

import csv
import json
import shutil
from dataclasses import replace
from pathlib import Path

import pytest

from src.analytics.cohort import Opening
from src.analytics.stats import Mean
from src.application.model_registry import RegistryError
from src.pipelines.manifest import head_is_pushed
from src.pipelines.models import cli, final
from tests.fake_registry import FakeOpenings, FakeRegistry
from tests.synthetic_models import world
from tests.unit.test_registry_pipeline import (  # noqa: F401  (fixtures)
    SCHEMA,
    boosted,
    command,
    crown,
    data,
    evaluated,
    named,
    registered,
    rows,
)

MODELS = ("m0", "m1", "m2", "m3", "m4", "m5", "m6")
GIT = {"commit": "a" * 40, "dirty": False}
SEASON = {"season": "2024", "reason": "medir", "workers": 1}


@pytest.fixture(scope="module")
def opened():
    return world(
        leagues=("39",),
        first_fixture=9_000_000,
        seasons=(2022, 2023, 2024),
        opening=Opening("2024"),
    )


@pytest.fixture(scope="module")
def champion(registered, evaluated, data):  # noqa: F811
    registry, root = registered
    ready = FakeRegistry(*registry.stored.values())
    crown(ready, named(ready, evaluated, "m1"), data, root)
    return ready, root


def prepare(registry, root, data, **changes):  # noqa: F811
    options = {"git": GIT, "pushed": True, "workers": 1} | changes
    return final.prepare(registry, data, SCHEMA, root, **options)


@pytest.fixture(scope="module")
def frozen(champion, data):  # noqa: F811
    return prepare(*champion, data)


def copy(registry):
    return FakeRegistry(*registry.stored.values())


def run(frozen, registry, ledger, load, path, **changes):
    return final.run_final(
        frozen,
        ledger,
        registry,
        load,
        path / "out",
        path / "art",
        **(SEASON | changes),
    )


@pytest.fixture(scope="module")
def done(frozen, champion, opened, tmp_path_factory):
    path = tmp_path_factory.mktemp("final")
    registry, ledger = copy(champion[0]), FakeOpenings()
    seen = []

    def load(opening):
        # The decision is already recorded when the season is first read.
        seen.append((opening.season, len(ledger.rows)))
        return opened

    outcome = run(frozen, registry, ledger, load, path)
    assert seen == [("2024", 1)]
    return path, registry, ledger, outcome


def test_the_champion_evaluation_gives_the_base_models(
    champion, evaluated, boosted  # noqa: F811
):
    registry = champion[0]
    found = final.select_versions(registry.versions(), registry.champion())
    assert list(found) == list(MODELS)
    for name, version in found.items():
        source = boosted if name in ("m5", "m6") else evaluated
        assert version.evaluation_sha256 == source[1]["content_sha256"]


def test_ambiguity_lists_the_candidates_and_version_solves_it(champion):
    registry = champion[0]
    other = [
        replace(v, version_id=f"{v.family}-other", evaluation_sha256="9" * 64)
        for v in registry.versions()
        if v.family in ("m5", "m6")
    ]
    versions = [*registry.versions(), *other]
    with pytest.raises(RegistryError, match="--version") as error:
        final.select_versions(versions, registry.champion())
    for version in other:
        assert version.version_id in str(error.value)
    found = final.select_versions(versions, registry.champion(), ["m5-other"])
    assert {found["m5"].version_id, found["m6"].version_id} == {"m5-other", "m6-other"}
    with pytest.raises(RegistryError, match="nada"):
        final.select_versions(versions, registry.champion(), ["nada"])


def test_missing_versions_are_refused(champion):
    registry = champion[0]
    winner = registry.champion()
    without = [v for v in registry.versions() if v.family != "m6"]
    with pytest.raises(RegistryError, match="M5 y M6"):
        final.select_versions(without, winner)
    other_data = [
        replace(v, dataset_sha256="0" * 64) if v.family == "m5" else v
        for v in registry.versions()
    ]
    with pytest.raises(RegistryError, match="M5 y M6"):
        final.select_versions(other_data, winner)
    (boosting,) = [v for v in registry.versions() if v.family == "m5"]
    with pytest.raises(RegistryError, match="M0 a M4"):
        final.select_versions(registry.versions(), boosting)
    with pytest.raises(RegistryError, match="campeón"):
        final.select_versions(registry.versions(), None)


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"git": GIT | {"dirty": True}}, "sin commit"),
        ({"git": GIT | {"dirty": None}}, "sin commit"),
        ({"pushed": False}, "remota"),
    ],
)
def test_the_code_must_be_committed_and_pushed(
    champion, data, changes, message  # noqa: F811
):
    with pytest.raises(RegistryError, match=message):
        prepare(*champion, data, **changes)


def test_a_setup_that_does_not_reproduce_is_refused(champion, data):  # noqa: F811
    registry = copy(champion[0])
    name = next(i for i, v in registry.stored.items() if v.family == "m4")
    registry.stored[name] = replace(registry.stored[name], hyperparameters={"c": 7.0})
    with pytest.raises(RegistryError, match="reproduce"):
        prepare(registry, champion[1], data)


def test_the_head_must_be_in_its_upstream(monkeypatch):
    answers = {}

    def git(*arguments):
        return answers.get(arguments[0])

    monkeypatch.setattr("src.pipelines.manifest._git", git)
    assert head_is_pushed() is False  # no upstream branch
    answers["rev-parse"] = "origin/main"
    assert head_is_pushed() is False  # HEAD is ahead
    answers["merge-base"] = ""
    assert head_is_pushed() is True


def predictions(path):
    with (path / "art" / "predictions.csv").open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_every_model_predicts_the_same_matches(done):
    found = predictions(done[0])
    by_model = {
        name: {r["fixture_id"] for r in found if r["model"] == name} for name in MODELS
    }
    assert len(set(map(frozenset, by_model.values()))) == 1
    blocks = {r["block"] for r in found}
    assert "test-2024-08" in blocks and "comparison-2023-08" in blocks


def test_the_open_blocks_are_those_of_the_original_evaluations(
    done, evaluated, boosted  # noqa: F811
):
    found = predictions(done[0])
    for name in MODELS:
        source = boosted if name in ("m5", "m6") else evaluated
        mine = [r for r in found if r["model"] == name and r["season"] != "2024"]
        assert mine == rows(source[0], name)


def test_the_test_blocks_use_the_registered_hyperparameters(done, champion):
    registry = champion[0]
    for version in final.select_versions(
        registry.versions(), registry.champion()
    ).values():
        name = f"params/{version.family}/test-2024-09.json"
        stored = json.loads((done[0] / "art" / name).read_text("utf-8"))
        assert stored["hyperparameters"] == version.hyperparameters


def test_the_report_and_its_manifest(done):
    path, _, ledger, outcome = done
    out = path / "out"
    manifest = json.loads((out / "manifest.json").read_text("utf-8"))
    assert manifest == outcome.manifest
    [opening] = ledger.rows
    assert opening.content_sha256 == manifest["content_sha256"]
    content = manifest["content"]
    assert content["season"] == "2024"
    assert content["n"]["test"] == sum(b["n"] for b in content["n"]["blocks"])
    report = (out / "report.md").read_text("utf-8")
    for part in (
        "mide y no elige",
        "M6 LightGBM",
        "Diferencia de LogLoss con M1",
        "Campeón frente a M0",
        "Con equipo nuevo en la liga",
        "Frente a 2023/24",
        "calibration.png",
        "Cobertura de features",
        "Aperturas: 1",
        "medir",
        "S03",
        "Limitaciones",
    ):
        assert part in report, part
    assert "medir" in (out / "openings.md").read_text("utf-8")
    for name in MODELS:
        card = (out / f"model_card_{name}.md").read_text("utf-8")
        for part in ("Validación (2023/24)", "Test (2024/25)", "Limitaciones"):
            assert part in card
    for name in ("log_loss.png", "calibration.png"):
        assert (out / name).stat().st_size > 0


def test_test_metrics_are_kept_for_the_versions_used(done, champion):
    path, registry, _, outcome = done
    found = registry.metrics("all", "log_loss", "test")
    assert {registry.stored[v].family for v in found} == set(MODELS)
    assert len(found) == 7 and not outcome.kept_metrics
    assert {m.n for m in found.values()} == {outcome.manifest["content"]["n"]["test"]}
    assert registry.champion() == champion[0].champion()  # never changed here
    assert not registry.history()


def test_a_rerun_gives_the_same_content(done, frozen, opened, tmp_path):
    _, registry, ledger, outcome = done
    again = FakeOpenings()
    again.rows = list(ledger.rows)
    second = run(frozen, registry, again, lambda _: opened, tmp_path)
    assert second.manifest["content"] == outcome.manifest["content"]
    assert len(again.rows) == 2 and not second.kept_metrics


def test_a_different_result_for_the_same_setup_is_an_error(
    done, frozen, opened, tmp_path
):
    _, registry, ledger, _ = done
    again = FakeOpenings()
    again.rows = list(ledger.rows)
    last = opened.matches[-1]
    moved = replace(opened, matches=(*opened.matches[:-1], replace(last, goals_home=9)))
    with pytest.raises(RegistryError, match="distinto"):
        run(frozen, registry, again, lambda _: moved, tmp_path)
    assert not (tmp_path / "out" / "manifest.json").exists()
    assert again.rows[-1].content_sha256 is None
    assert not list(tmp_path.glob("*.partial*"))
    # With a recorded reason, corrected data is measured and listed.
    found = run(
        frozen, registry, again, lambda _: moved, tmp_path, repeat_reason="corrección"
    )
    assert "corrección" in (tmp_path / "out" / "report.md").read_text("utf-8")
    assert again.rows[-1].content_sha256 == found.manifest["content_sha256"]
    assert found.kept_metrics  # the first measurement stays in the registry


def test_a_refused_result_leaves_the_published_one(
    done, frozen, opened, tmp_path, monkeypatch
):
    path, registry, ledger, _ = done
    shutil.copytree(path / "out", tmp_path / "out")
    before = (tmp_path / "out" / "report.md").read_bytes()
    again = FakeOpenings()
    again.rows = [replace(ledger.rows[0], content_sha256="0" * 64)]
    with pytest.raises(RegistryError, match="distinto"):
        run(frozen, registry, again, lambda _: opened, tmp_path)
    assert (tmp_path / "out" / "report.md").read_bytes() == before
    assert (tmp_path / "out" / "manifest.json").exists()


def test_a_recorded_result_is_already_whole_on_disk(
    done, frozen, opened, tmp_path, monkeypatch
):
    """Publishing can fail; what the ledger calls finished must not be lost."""

    def locked(*arguments):
        raise PermissionError

    monkeypatch.setattr(final.shutil, "copyfile", locked)
    ledger = FakeOpenings()
    with pytest.raises(PermissionError):
        run(frozen, copy(done[1]), ledger, lambda _: opened, tmp_path)
    manifest = json.loads(
        (tmp_path / "out.partial-1" / "manifest.json").read_text("utf-8")
    )
    assert ledger.rows[0].content_sha256 == manifest["content_sha256"]
    for name in manifest["content"]["outputs"]:
        folder = "art" if name.startswith("artifacts/") else "out"
        folder += ".partial-1"
        assert (tmp_path / folder / name.removeprefix("artifacts/")).exists(), name
    assert not (tmp_path / "out" / "manifest.json").exists()
    # A later run that is refused must not take that copy with it.
    ledger.rows[0] = replace(ledger.rows[0], content_sha256="0" * 64)
    with pytest.raises(RegistryError, match="distinto"):
        run(frozen, copy(done[1]), ledger, lambda _: opened, tmp_path)
    assert sorted(p.name for p in tmp_path.glob("*.partial*")) == [
        "art.partial-1",
        "out.partial-1",
    ]


def test_reports_and_artifacts_need_different_folders(frozen, champion, tmp_path):
    ledger = FakeOpenings()
    with pytest.raises(RegistryError, match="--artifacts"):
        final.run_final(
            frozen,
            ledger,
            champion[0],
            None,
            tmp_path / "same",
            tmp_path / "x" / ".." / "same",
            **SEASON,
        )
    assert not ledger.rows


@pytest.mark.parametrize("blocked", ["out", "art", ".partial-"])
def test_a_folder_that_cannot_be_written_costs_no_opening(
    blocked, frozen, champion, tmp_path, monkeypatch
):
    write = Path.write_bytes

    def guarded(path, value):
        folder = path.parent.name
        if folder == blocked or (blocked == ".partial-" and blocked in folder):
            raise PermissionError(13, "denegado")
        return write(path, value)

    monkeypatch.setattr(Path, "write_bytes", guarded)
    ledger = FakeOpenings()
    with pytest.raises(RegistryError, match="escribir"):
        run(frozen, champion[0], ledger, None, tmp_path)
    assert not ledger.rows


def test_the_writing_check_leaves_nothing_behind(frozen, champion, tmp_path):
    ledger = FakeOpenings()

    def stop(opening):
        raise RuntimeError

    with pytest.raises(RuntimeError):
        run(frozen, champion[0], ledger, stop, tmp_path)
    assert sorted(p.name for p in tmp_path.rglob("*")) == ["art", "out"]


def test_metrics_that_could_not_be_stored_say_how_to_repair_it(
    done, frozen, opened, tmp_path, monkeypatch
):
    registry, ledger = copy(done[1]), FakeOpenings()

    def lost(entries):
        raise ConnectionError("se cortó")

    monkeypatch.setattr(registry, "add_metrics", lost)
    with pytest.raises(RegistryError, match="métricas de test") as error:
        run(frozen, registry, ledger, lambda _: opened, tmp_path)
    assert isinstance(error.value.__cause__, ConnectionError)
    assert "Repite" in str(error.value)
    # The evaluation itself is finished and published.
    assert ledger.rows[0].content_sha256
    assert (tmp_path / "out" / "manifest.json").exists()
    assert (tmp_path / "out" / "openings.md").exists()


def test_a_damaged_artifact_is_not_called_a_reproduction_failure(
    champion, data, tmp_path  # noqa: F811
):
    registry, root = champion
    copied = tmp_path / "registry"
    shutil.copytree(root, copied)
    version = next(v for v in registry.versions() if v.family == "m4")
    damaged = list((copied / version.artifact_path).rglob("comparison-*.json"))
    for path in damaged:
        path.write_text("{}", encoding="utf-8")
    assert damaged
    with pytest.raises(RegistryError) as error:
        prepare(registry, copied, data)
    assert "reproduce" not in str(error.value)
    assert version.version_id in str(error.value)
    assert "no coincide con su hash" in str(error.value)


def test_the_verdict_compares_the_champion_with_m0(done):
    _, _, _, outcome = done
    content = outcome.manifest["content"]
    loss = {
        r["model"]: r["value"]
        for r in content["metrics"]
        if (r["segment"], r["metric"]) == ("all", "log_loss")
    }
    difference = content["champion_minus_m0"]
    assert difference["value"] == pytest.approx(loss["m1"] - loss["m0"])
    assert loss["m1"] != loss["m0"]
    beaten = difference["high"] < 0
    assert (content["retirement_command"] is None) == beaten == (not outcome.retirement)
    report = (done[0] / "out" / "report.md").read_text("utf-8")
    assert ("se mantiene" in report) == beaten
    for name, paired in content["paired_with_m1"].items():
        assert paired["value"] == pytest.approx(loss[name] - loss["m1"])


def test_a_run_that_fails_leaves_its_opening(frozen, champion, tmp_path):
    ledger, told = FakeOpenings(), []

    def fail(opening):
        raise RuntimeError("se cayó")

    with pytest.raises(RuntimeError):
        run(frozen, copy(champion[0]), ledger, fail, tmp_path, on_opened=told.append)
    [opening] = ledger.rows
    assert opening.content_sha256 is None and told == [opening]
    assert opening.champion_version_id == champion[0].champion().version_id


def test_only_a_sealed_season_can_be_opened(frozen, champion, tmp_path):
    ledger = FakeOpenings()
    for season in ("2023", "2025"):
        with pytest.raises(RegistryError, match="2024"):
            run(frozen, champion[0], ledger, None, tmp_path, season=season)
    assert not ledger.rows


def test_later_coverage_cannot_change_the_features(frozen, champion, opened, tmp_path):
    empty = {name: None for name in opened.active}
    other = replace(
        opened,
        matches=tuple(
            replace(m, features=empty) if m.season == "2024" else m
            for m in opened.matches
        ),
        features=("elo_diff",),
        active=("elo_diff",),
    )
    run(frozen, copy(champion[0]), FakeOpenings(), lambda _: other, tmp_path)
    name = tmp_path / "art" / "params" / "m4" / "test-2024-09.json"
    stored = json.loads(name.read_text("utf-8"))["params"]
    assert stored["features"] == list(frozen.data.features) != ["elo_diff"]


def test_open_matches_that_moved_stop_the_run(frozen, champion, opened, tmp_path):
    first = replace(opened.matches[0], goals_home=9)
    moved = replace(opened, matches=(first, *opened.matches[1:]))
    ledger = FakeOpenings()
    with pytest.raises(RegistryError, match="temporadas abiertas"):
        run(frozen, copy(champion[0]), ledger, lambda _: moved, tmp_path)
    assert len(ledger.rows) == 1


@pytest.mark.parametrize(
    ("low", "high", "retired"),
    [(-0.2, -0.1, False), (-0.2, 0.1, True), (0.1, 0.2, True), (None, None, True)],
)
def test_the_retirement_rule(low, high, retired):
    found = final.retirement("m1-a", "m0-a", Mean(10, 0, -0.1, low, high), "2024")
    assert (found is not None) == retired
    if retired:
        assert "promote --version m0-a" in found and "--against-rule" in found
        assert "2024/25" in found
    assert final.retirement("m0-a", "m0-a", Mean(10, 0, 0.0, 0.0, 0.0), "2024") is None


@pytest.fixture
def cli_final(command, champion, data, opened, monkeypatch, tmp_path):  # noqa: F811
    ledger, reads = FakeOpenings(), []

    def load(engine, schema, opening):
        reads.append(opening.season)
        return opened

    pool = final.fitter  # one process: starting a pool takes longer than the fits
    monkeypatch.setattr(final, "fitter", lambda _, seconds: pool(1, seconds))
    monkeypatch.setattr(cli, "git_state", lambda: GIT)
    monkeypatch.setattr(cli, "head_is_pushed", lambda: True)
    monkeypatch.setattr(cli, "load_opened_data", load)
    monkeypatch.setattr(cli, "PostgresOpeningLedger", lambda _: ledger)
    registry = copy(champion[0])

    def call(*arguments):
        folders = ["--out", str(tmp_path / "out"), "--artifacts", str(tmp_path / "a")]
        return command(
            registry, "final", "--registry", str(champion[1]), *folders, *arguments
        )

    return call, ledger, reads, tmp_path


def test_without_opening_options_it_only_rehearses(cli_final):
    call, ledger, reads, path = cli_final
    code, output = call()
    assert code == 0, output.err
    assert "Ensayo" in output.out and "M6 LightGBM" in output.out
    assert not reads and not ledger.rows and not (path / "out").exists()
    assert "transformation.cli metrics" in output.out  # it cannot check that itself


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        (["--open-season", "2024"], "--reason"),
        (["--reason", "medir"], "--open-season"),
        (["--repeat-reason", "otra"], "--open-season"),
        (["--open-season", "2023", "--reason", "medir"], "2024"),
    ],
)
def test_incomplete_opening_options_are_refused(cli_final, arguments, message):
    call, ledger, reads, _ = cli_final
    code, output = call(*arguments)
    assert code == 1 and message in output.err
    assert not reads and not ledger.rows


def test_the_command_opens_and_reports(cli_final):
    call, ledger, reads, path = cli_final
    code, output = call("--open-season", "2024", "--reason", "medir")
    assert code == 0, output.err
    assert reads == ["2024"] and len(ledger.rows) == 1
    assert "Apertura 1 registrada" in output.out
    content = json.loads((path / "out" / "manifest.json").read_text("utf-8"))["content"]
    kept = content["champion_minus_m0"]["high"] < 0
    assert ("se mantiene" in output.out) == kept
    assert ("no mejora a M0" in output.out) != kept
    assert (path / "out" / "manifest.json").exists()
