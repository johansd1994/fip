"""Registering the in-play model. An in-memory registry; invented numbers."""

import json

import pytest

from src.application.model_registry import RegistryError
from src.pipelines.in_play import cli
from tests.fake_registry import FakeRegistry


def model_file(tmp_path, **changes):
    content = {
        "code_sha256": cli.source_sha256(cli._CODE),
        "sources": {"a.db.xz": "1" * 64},
        "factors": {"short1": {"value": 0.5}},
        "remaining": [1.0] * 91,
    } | changes
    content = {"version": cli.version_of(content)} | content
    path = tmp_path / "model.json"
    path.write_text(json.dumps(content), encoding="utf-8")
    return path


def gain(value):
    return {"n": 40, "value": value, "low": value - 0.01, "high": value + 0.01}


def evaluation_file(tmp_path, first=True, second=True, version=None):
    version = version or json.loads(model_file(tmp_path).read_text("utf-8"))["version"]
    report = {
        "model_version": version,
        "rule1": {
            "accepted": first,
            "matches": 40,
            "loss": {"in_play": gain(0.8)},
            "by_minute": {m: {"loss": {"in_play": gain(0.7)}} for m in ("15", "75")},
        },
        "rule2": {"accepted": second},
    }
    path = tmp_path / "evaluation.json"
    path.write_text(json.dumps(report), encoding="utf-8")
    return path


@pytest.fixture
def registry(monkeypatch):
    registry = FakeRegistry()
    monkeypatch.setattr(cli, "PostgresModelRegistry", lambda engine: registry)
    monkeypatch.setattr(cli, "run_with_engine", lambda _, action: action(None))
    return registry


def register(model, evaluation, *flags):
    return cli.main(
        ["register", "--model", str(model), "--evaluation", str(evaluation), *flags],
        settings=object(),
    )


def test_without_write_it_only_reports(tmp_path, registry, capsys):
    assert register(model_file(tmp_path), evaluation_file(tmp_path)) == 0
    assert registry.stored == {}
    assert "--write" in capsys.readouterr().out


def test_write_registers_an_in_play_candidate_once(tmp_path, registry, capsys):
    files = model_file(tmp_path), evaluation_file(tmp_path)
    version = cli.load_model(files[0])["version"]
    assert register(*files, "--write") == 0
    [found] = registry.versions()
    assert (found.version_id, found.phase, found.target, found.state) == (
        version,
        "in_play",
        "result_90",
        "candidate",
    )
    assert found.chosen_by_rule
    assert found.model_source_sha256 == cli.source_sha256(cli._CODE)
    assert len(found.evaluation_sha256) == len(found.artifact_sha256) == 64
    # The mean over five minutes is not comparable with a pre-match LogLoss, so
    # only the minutes are stored, never the headline segment "all".
    assert [(m.split, m.segment, m.metric, m.value, m.n) for m in
            registry.metric_rows[version]] == [
        ("validation", "minute_15", "log_loss", 0.7, 40),
        ("validation", "minute_75", "log_loss", 0.7, 40),
    ]  # fmt: skip
    capsys.readouterr()
    assert register(*files, "--write") == 0
    assert "ya estaba registrada" in capsys.readouterr().out
    assert len(registry.versions()) == 1


def test_the_same_version_with_another_evaluation_is_not_changed(
    tmp_path, registry, capsys
):
    model = model_file(tmp_path)
    assert register(model, evaluation_file(tmp_path), "--write") == 0
    other = evaluation_file(tmp_path)
    other.write_text(other.read_text("utf-8").replace("0.8", "0.6"), "utf-8")
    assert register(model, other, "--write") == 1
    assert "no se cambia" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("evaluation", "message"),
    [
        ({"first": False}, "regla"),
        ({"second": False}, "regla"),
        ({"version": "in_play-other"}, "otra versión"),
        (None, "ejecuta evaluate"),
    ],
)
def test_it_needs_the_accepted_evaluation_of_that_version(
    evaluation, message, tmp_path, registry, capsys
):
    path = (
        tmp_path / "missing.json"
        if evaluation is None
        else evaluation_file(tmp_path, **evaluation)
    )
    assert register(model_file(tmp_path), path, "--write") == 1
    assert registry.stored == {}
    assert message in capsys.readouterr().err


def test_a_model_of_other_code_is_not_registered(tmp_path, registry, capsys):
    evaluation = evaluation_file(tmp_path)
    model = model_file(tmp_path, code_sha256="0" * 64)
    assert register(model, evaluation, "--write") == 1
    assert "fit de nuevo" in capsys.readouterr().err


@pytest.mark.parametrize("change", [{"factors": {}}, {"version": None}])
def test_a_model_changed_by_hand_is_not_the_version_it_says(change, tmp_path):
    path = model_file(tmp_path)
    content = json.loads(path.read_text("utf-8")) | change
    path.write_text(json.dumps(content), encoding="utf-8")
    with pytest.raises(RegistryError, match="no coincide"):
        cli.load_model(path)
