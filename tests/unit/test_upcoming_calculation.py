"""The calculation over synthetic data: no database."""

from dataclasses import replace
from datetime import UTC, timedelta

import pytest

from src.application.model_registry import RegistryError
from src.ml.evaluation.walk import default_models
from src.pipelines.models import upcoming
from src.pipelines.models.upcoming_report import describe_upcoming
from tests.upcoming_rows import (
    CHAMPION,
    GOALS,
    INSTANT,
    inputs,
    revision,
    schedule,
)


def computed(found=None):
    return upcoming.compute(found or inputs(), code_revision="f" * 40)


def by_key(result):
    return {(r.fixture_id, r.version_id): r for r in result.rows}


def test_each_match_ahead_gets_both_versions():
    found = inputs()
    result = computed(found)
    assert len(found.candidates) == 6 and result.skipped == ()
    assert set(by_key(result)) == {
        (c.fixture_id, v) for c in found.candidates for v in ("m1-test", "m3-test")
    }
    for row in result.rows:
        assert sum(row.probabilities) == pytest.approx(1, abs=1e-9)
        assert sum(row.baseline) == pytest.approx(1, abs=1e-9)
        assert row.computed_at == INSTANT < row.kickoff_at
        assert row.trained_through < INSTANT
        assert row.trained_matches > 100
        assert row.code_revision == "f" * 40
        assert len(row.inputs_sha256) == 64
    goals = by_key(result)[found.candidates[0].fixture_id, "m3-test"]
    assert goals.expected_goals and goals.matrix and goals.tail < 1e-6
    elo = by_key(result)[found.candidates[0].fixture_id, "m1-test"]
    assert elo.expected_goals is None and elo.matrix is None and elo.rho is None


def test_the_first_day_of_a_month_is_what_the_evaluation_computed():
    """The same versions on the same data as the walk-forward month block."""
    found = inputs()
    data = upcoming.assemble(replace(found, instant=INSTANT + timedelta(days=400)))
    block = tuple(
        m for m in data.matches if (m.kickoff.year, m.kickoff.month) == (2024, 2)
    )
    models = default_models(data)
    hyper = {"m1": CHAMPION.hyperparameters, "m3": GOALS.hyperparameters}
    expected = {}
    for name in hyper:
        params = models[name].fit(data.matches, block, hyper[name])
        expected[name] = {m.fixture_id: models[name].predict(params, m) for m in block}
    rows = by_key(computed(found))
    first_day = [c for c in found.candidates if c.kickoff.date() == INSTANT.date()]
    assert first_day
    for match in first_day:
        for name in hyper:
            row = rows[match.fixture_id, f"{name}-test"]
            assert row.probabilities == pytest.approx(
                expected[name][match.fixture_id].probabilities, abs=1e-7
            )


def test_no_result_after_the_instant_is_used():
    found = inputs()
    before = computed(found)
    past = next(r for r in reversed(found.requests) if r.kickoff < INSTANT)
    ahead = next(r for r in found.requests if r.kickoff > INSTANT + timedelta(days=30))
    later = INSTANT + timedelta(minutes=1)
    corrected = revision(past, (9, 0), available=later, number=2)
    played = revision(ahead, (9, 0), available=later, number=2)
    changed = replace(found, revisions=(*found.revisions, corrected, played))
    assert computed(changed).rows == before.rows
    # Known before the instant, the same correction does count.
    known = replace(corrected, available_at=INSTANT - timedelta(minutes=1))
    changed = replace(found, revisions=(*found.revisions, known))
    after = computed(changed).rows
    assert after[0].inputs_sha256 != before.rows[0].inputs_sha256
    assert after != before.rows


def test_the_inputs_hash_is_deterministic():
    assert computed().rows == computed().rows
    other = computed(inputs(seed=8))
    assert other.rows[0].inputs_sha256 != computed().rows[0].inputs_sha256


def test_matches_that_must_not_be_predicted_are_reported():
    found = inputs()
    first, second, third, *rest = found.candidates
    changed = (
        replace(first, kickoff=INSTANT - timedelta(minutes=1)),
        replace(second, status="PST"),
        replace(third, has_score=True),
        *rest,
    )
    result = computed(replace(found, candidates=changed))
    assert {(s.fixture_id, s.reason) for s in result.skipped} == {
        (first.fixture_id, "already_started"),
        (second.fixture_id, "not_scheduled"),
        (third.fixture_id, "has_result"),
    }
    assert {r.fixture_id for r in result.rows} == {c.fixture_id for c in rest}


def test_a_match_outside_the_fitted_data_is_reported():
    found = inputs()
    missing, *rest = found.candidates
    requests = tuple(r for r in found.requests if r.fixture_id != missing.fixture_id)
    result = computed(replace(found, requests=requests))
    assert [(s.fixture_id, s.reason) for s in result.skipped] == [
        (missing.fixture_id, "not_in_fit_data")
    ]
    assert {r.fixture_id for r in result.rows} == {c.fixture_id for c in rest}
    assert set(result.matches) == {c.fixture_id for c in rest}


def test_no_match_in_the_fitted_data_is_an_empty_result():
    found = inputs()
    ahead = {c.fixture_id for c in found.candidates}
    requests = tuple(r for r in found.requests if r.fixture_id not in ahead)
    result = computed(replace(found, requests=requests))
    assert result.rows == () and result.matches == {}
    assert {s.fixture_id for s in result.skipped} == ahead


def test_the_report_does_not_say_there_are_no_matches_when_all_are_refused():
    result = computed()
    refused = {r.fixture_id: "rescheduled" for r in result.rows}
    printed = describe_upcoming(
        result, refused, write=True, zone=UTC, source_sha256="0" * 64
    )
    assert "No hay partidos" not in printed
    assert "No se guardó ninguno de los partidos calculados." in printed
    assert "Guardados: 0 partidos (0 filas)." in printed
    empty = describe_upcoming(
        computed(replace(inputs(), candidates=())),
        {},
        write=True,
        zone=UTC,
        source_sha256="0" * 64,
    )
    assert "No hay partidos que predecir en los próximos 7 días." in empty


def test_a_new_team_is_predicted_with_a_warning():
    requests = schedule()
    target = next(r for r in requests if r.kickoff > INSTANT)
    newcomer = replace(target, home=999)
    found = inputs(requests=[newcomer if r == target else r for r in requests])
    rows = by_key(computed(found))
    for version_id in ("m1-test", "m3-test"):
        assert "low_history" in rows[newcomer.fixture_id, version_id].warnings
    other = next(c for c in found.candidates if c.fixture_id != newcomer.fixture_id)
    assert "low_history" not in rows[other.fixture_id, "m1-test"].warnings


def test_a_league_behind_on_results_is_flagged():
    found = replace(inputs(), overdue_leagues=frozenset({"39"}))
    leagues = {c.fixture_id: c.league for c in found.candidates}
    for row in computed(found).rows:
        assert ("stale_results" in row.warnings) is (leagues[row.fixture_id] == "39")


def test_nothing_ahead_is_an_empty_result():
    result = computed(replace(inputs(), candidates=()))
    assert result.rows == () and result.skipped == ()


@pytest.mark.parametrize(
    "versions",
    [
        (),
        (GOALS,),
        (CHAMPION,),
        (CHAMPION, replace(GOALS, evaluation_sha256="0" * 64)),
        (replace(CHAMPION, family="m5"), GOALS),
        (replace(CHAMPION, feature_version="pre_match-9"), GOALS),
    ],
)
def test_without_the_registered_versions_nothing_is_computed(versions):
    with pytest.raises(RegistryError):
        computed(replace(inputs(), versions=versions))


def test_the_fit_reads_the_registered_hyperparameters():
    other = replace(CHAMPION, hyperparameters={"k": 40.0, "home_advantage": 0.0})
    changed = computed(replace(inputs(), versions=(other, GOALS)))
    match = inputs().candidates[0]
    assert by_key(changed)[match.fixture_id, "m1-test"].probabilities != (
        by_key(computed())[match.fixture_id, "m1-test"].probabilities
    )
