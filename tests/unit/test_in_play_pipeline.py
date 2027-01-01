"""Fit, validation and loading of the in-play model. Synthetic data only."""

import hashlib
import json
import lzma
from contextlib import nullcontext
from dataclasses import replace

import pytest

from src.adapters.providers.dataset_files import DatasetError
from src.adapters.providers.eleven_footy_events import (
    SeasonNotAllowed,
    Timelines,
)
from src.config.datasets import Dataset, DatasetFile
from src.domain.in_play import MatchTimeline
from src.pipelines.in_play import cli
from src.pipelines.in_play.cli import build_cases, main, model_artifact
from src.pipelines.in_play.data import load_timelines
from src.pipelines.in_play.evaluate import Case, cuts_after, evaluate
from src.pipelines.in_play.fit import fit, params_of
from src.pipelines.in_play.report import summary
from tests.unit.test_in_play_reader import database, goal


def match(match_id, season=2015, goals=(), reds=(), home=901, away=902):
    return MatchTimeline(match_id, season, "PL", home, away, goals, reds)


def history(season=2015):
    """Two clubs; with a player fewer the home side stops scoring."""
    usual = ((10, 0), (30, 1), (60, 0), (80, 1))
    short = ((10, 0), (30, 1), (60, 1), (70, 1), (80, 1))
    return [
        match(
            i,
            season,
            goals=short if i % 4 == 0 else usual,
            reds=((40, 0),) if i % 4 == 0 else (),
            home=901 + i % 2,
            away=902 - i % 2,
        )
        for i in range(1, 41)
    ]


def test_the_fit_finds_the_profile_the_factors_and_the_history():
    found = fit(history(), history(2022))
    factors = found["factors"]
    assert factors["short1"]["value"] < 0.5 < 1 < factors["long1"]["value"]
    assert factors["short1"]["low"] <= factors["short1"]["high"]
    assert factors["short1"]["matches"] == 10 and factors["long1"]["goals"] == 30
    assert factors["short2"]["value"] is None  # nobody lost two players
    remaining = found["remaining"]
    assert (remaining[0], remaining[90], len(remaining)) == (1.0, 0.0, 91)
    assert remaining[10] == pytest.approx(1 - 40 / 170)
    # At minute 15 every home side led by one.
    assert sum(found["history"]["15"]["1"]) == 40 and found["seasons"] == [2015]


def test_a_factor_that_was_never_observed_is_left_as_one():
    params = params_of(fit(history(), history(2022)))
    assert params.factors["short2"] == 1.0 and params.factors["short1"] < 0.5


@pytest.mark.parametrize("fitting, contrast", [(2022, 2022), (2015, 2023)])
def test_the_fit_refuses_the_seasons_it_must_not_see(fitting, contrast):
    with pytest.raises(SeasonNotAllowed):
        fit(history(fitting), history(contrast))


@pytest.mark.parametrize(
    "red, cuts",
    [
        (50, [51, 60, 75]),
        (14, [15, 30, 45, 60, 75]),
        (3, [4, 15, 30, 45, 60, 75]),
        (88, [89]),
        (89, []),
    ],
)
def test_the_factor_is_measured_from_the_minute_after_the_sending_off(red, cuts):
    assert cuts_after(red) == cuts


def cases(season=2023):
    """The home side loses a player at 20 and the away side then scores."""
    found = []
    for i in range(1, 21):
        away = i % 2 == 0
        goals = ((50, 1),) if away else ()
        reds = ((20, 0),) if away else ()
        prior = (0.5, 0.25, 0.25)
        timeline = match(i, season, goals, reds)
        found.append(Case(100 + i, "Liga", timeline, (1.4, 1.1), prior, prior))
    return found


def test_the_rules_are_applied_as_written_and_per_match():
    model = fit(history(), history(2022))
    report = evaluate(model, cases())
    first, second, third = (report[f"rule{n}"] for n in (1, 2, 3))
    assert first["matches"] == 20 and first["vs_champion"]["n"] == 20
    assert first["accepted"] is (first["vs_champion"]["low"] > 0)
    assert second["matches"] == 10 and second["cuts"] == 50
    assert second["gain"]["n"] == 10 and second["accepted"] is True
    assert set(first["by_minute"]) == {"15", "30", "45", "60", "75"}
    assert third["vs_history"]["n"] == 20
    assert sum(b["n"] for b in third["calibration"]["in_play"]["home"]) == 100
    assert "Regla 1" in summary({"cases": 20} | report)
    assert evaluate(model, cases()[::-1]) == report  # same matches, same report


@pytest.mark.parametrize("minute", [89, 90])
def test_a_sending_off_with_no_minute_left_is_counted_apart(minute):
    late = [
        replace(c, timeline=replace(c.timeline, sendings_off=((minute, 0),)))
        for c in cases()[:3]
    ]
    second = evaluate(fit(history(), history(2022)), cases() + late)["rule2"]
    assert second["matches"] == 10 and second["matches_without_cut"] == 3


def test_the_rules_can_reject():
    # Without goals nor reds, a sure pre-match draw cannot be improved.
    sure = [
        replace(c, timeline=match(i, 2023), champion=(0.005, 0.99, 0.005))
        for i, c in enumerate(cases(), 1)
    ]
    report = evaluate(fit(history(), history(2022)), sure)
    assert report["rule1"]["vs_champion"]["high"] < 0
    assert report["rule1"]["accepted"] is False
    # Nobody was sent off: there is no gain to accept.
    assert report["rule2"]["gain"]["low"] is None
    assert report["rule2"]["accepted"] is False
    # The factor says the short side scores less, and here it always scores.
    wrong = [
        replace(c, timeline=match(i, 2023, ((50, 0), (60, 0), (80, 0)), ((20, 0),)))
        for i, c in enumerate(cases(), 1)
    ]
    assert evaluate(fit(history(), history(2022)), wrong)["rule2"]["accepted"] is False


def test_the_validation_reads_2023_only():
    with pytest.raises(SeasonNotAllowed):
        evaluate(fit(history(), history(2022)), cases(2024))


def test_only_the_pinned_league_files_are_read(tmp_path):
    folder = tmp_path / "eleven_footy" / "v1"
    folder.mkdir(parents=True)
    plain = database(tmp_path / "plain.db", (goal(5),), score=(1, 0))
    packed = lzma.compress(plain.read_bytes())
    (folder / "a.db.xz").write_bytes(packed)
    pinned = hashlib.sha256(packed).hexdigest()
    files = (
        DatasetFile("a.db.xz", pinned),
        DatasetFile("european-cups.x.db.xz", "0" * 64),  # not a league
    )
    dataset = Dataset("eleven_footy", "v1", "unused", files)
    found, sources = load_timelines(dataset, (2015,), tmp_path)
    assert [m.goals for m in found.matches] == [((5, 0),)]
    assert sources == {"a.db.xz": pinned}
    (folder / "a.db.xz").write_bytes(packed + b"x")
    with pytest.raises(DatasetError, match="a.db.xz"):
        load_timelines(dataset, (2015,), tmp_path)


def forecast_row(match_id, **changes):
    numbers = {f"{m}_{s}": 0.3 for m in ("champion", "m3") for s in ("home", "away")}
    return {
        "fixture_id": 7,
        "league": "Liga",
        "match_id": match_id,
        "ft_home": 1,
        "ft_away": 0,
        "expected_home": 1.4,
        "expected_away": 1.1,
        "champion_draw": 0.4,
        "m3_draw": 0.4,
        **numbers,
    } | changes


def test_each_stored_forecast_meets_its_events_or_says_why_not():
    events = Timelines([match(1, 2023, ((5, 0),))], {2: "goals_do_not_add_up"})
    rows = [
        forecast_row("1"),
        forecast_row(None),
        forecast_row("2"),
        forecast_row("3"),
        forecast_row("1", ft_home=2),
        forecast_row("1", champion_home=None),
    ]
    cases, left = build_cases(rows, events)
    assert [c.fixture_id for c in cases] == [7]
    assert left == {
        "unmapped": 1,
        "goals_do_not_add_up": 1,
        "not_in_the_events": 1,
        "score_contradiction": 1,
        "missing_forecast": 1,
    }


def test_the_model_file_is_versioned_by_its_content(tmp_path, capsys):
    found = Timelines(history() + history(2022), {9: "no_score"})
    first = model_artifact(found, {"a.db.xz": "1" * 64}, "2" * 64)
    assert first == model_artifact(found, {"a.db.xz": "1" * 64}, "2" * 64)
    other = model_artifact(found, {"a.db.xz": "3" * 64}, "2" * 64)
    assert first["version"] != other["version"]
    assert (first["matches"], first["discarded"]) == (40, {"no_score": 1})
    # A model fitted by other code is not evaluated.
    path = tmp_path / "model.json"
    path.write_text(json.dumps(first), encoding="utf-8")
    assert main(["evaluate", "--model", str(path)]) == 1
    assert "fit de nuevo" in capsys.readouterr().err


def test_fit_then_evaluate_write_what_the_other_reads(tmp_path, capsys, monkeypatch):
    events = [c.timeline for c in cases()]
    sources = {"a.db.xz": "1" * 64}
    monkeypatch.setattr(
        cli,
        "_read",
        lambda seasons: (
            Timelines(
                [m for m in history() + history(2022) + events if m.season in seasons]
            ),
            sources,
        ),
    )
    monkeypatch.setattr(cli, "run_with_engine", lambda settings, work: work(None))
    monkeypatch.setattr(cli, "read_only", nullcontext)
    rows = [
        forecast_row(str(m.match_id), ft_home=m.final.home, ft_away=m.final.away)
        for m in events
    ]
    monkeypatch.setattr(cli, "read_forecasts", lambda *_: rows)
    model, out = tmp_path / "new" / "model.json", tmp_path / "out"
    evaluating = ["evaluate", "--model", str(model), "--out", str(out)]
    settings = object()

    assert main(["fit", "--out", str(model)]) == 0
    version = json.loads(model.read_text(encoding="utf-8"))["version"]
    assert main(evaluating, settings=settings) == 0
    report = json.loads((out / "evaluation.json").read_text(encoding="utf-8"))
    assert report["model_version"] == version
    assert report["cases"] == {"forecasts": 20, "evaluated": 20, "left_out": {}}
    assert "Regla 2" in (out / "summary.md").read_text(encoding="utf-8")

    rows.clear()
    assert main(evaluating, settings=settings) == 1
    sources["a.db.xz"] = "2" * 64
    assert main(evaluating, settings=settings) == 1
    assert "otros archivos" in capsys.readouterr().err
