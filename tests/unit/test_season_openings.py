"""Who may open a sealed season, and what a finished run must reproduce."""

import pytest

from src.application.model_registry import RegistryError
from src.application.season_openings import (
    SeasonOpening,
    complete_opening,
    configurations,
    open_season,
)
from tests.fake_registry import FakeOpenings

FIRST, SECOND = "1" * 64, "2" * 64


def request(setup=FIRST, reason="medir", repeat_reason=None):
    return SeasonOpening("2024", reason, "a" * 40, setup, "m1-x", repeat_reason)


def reported(ledger, current):
    return [o.opening_id for o in configurations(ledger.history(), current)]


def test_the_first_opening_needs_no_repeat_reason():
    ledger = FakeOpenings()
    found = open_season(ledger, request(repeat_reason="sobra"))
    assert found.opening_id == 1 and found.repeat_reason is None  # nothing before
    assert ledger.history() == [found]


def test_the_same_setup_can_run_again_and_is_recorded():
    ledger = FakeOpenings()
    open_season(ledger, request())
    assert open_season(ledger, request(reason="falló la primera")).opening_id == 2
    assert len(ledger.history()) == 2


def test_another_setup_needs_a_repeat_reason():
    ledger = FakeOpenings()
    open_season(ledger, request())
    for empty in (None, "  "):
        with pytest.raises(RegistryError, match="--repeat-reason"):
            open_season(ledger, request(SECOND, repeat_reason=empty))
    assert len(ledger.history()) == 1
    found = open_season(ledger, request(SECOND, repeat_reason="error de código"))
    assert found.repeat_reason == "error de código"
    # Once recorded, running it again is a rerun.
    assert open_season(ledger, request(SECOND)).opening_id == 3


def test_an_empty_reason_records_nothing():
    ledger = FakeOpenings()
    with pytest.raises(RegistryError, match="--reason"):
        open_season(ledger, request(reason=" "))
    assert not ledger.rows


def test_a_rerun_must_give_the_same_content():
    ledger = FakeOpenings()
    first = open_season(ledger, request())
    complete_opening(ledger, first, "c" * 64)
    again = open_season(ledger, request())
    with pytest.raises(RegistryError, match="distinto") as error:
        complete_opening(ledger, again, "d" * 64)
    assert "c" * 12 in str(error.value) and "d" * 12 in str(error.value)
    assert ledger.rows[1].content_sha256 is None
    complete_opening(ledger, again, "c" * 64)
    assert ledger.rows[1].content_sha256 == "c" * 64


def test_corrected_data_can_be_measured_again_with_a_reason():
    ledger = FakeOpenings()
    complete_opening(ledger, open_season(ledger, request()), "c" * 64)
    corrected = open_season(ledger, request(repeat_reason="resultado corregido"))
    assert corrected.repeat_reason == "resultado corregido"
    complete_opening(ledger, corrected, "d" * 64)
    # From then on, a plain rerun reproduces the corrected result, not the first.
    again = open_season(ledger, request())
    with pytest.raises(RegistryError, match="--repeat-reason"):
        complete_opening(ledger, again, "c" * 64)
    complete_opening(ledger, again, "d" * 64)
    # The report of the correction lists it, and that of the rerun is the same.
    assert reported(ledger, again) == reported(ledger, corrected) == [1, 2]


def test_a_crashed_repetition_does_not_break_later_reruns():
    ledger = FakeOpenings()
    first = open_season(ledger, request())
    assert reported(ledger, first) == [1]
    complete_opening(ledger, first, "c" * 64)
    crashed = open_season(ledger, request(repeat_reason="resultado corregido"))
    assert reported(ledger, crashed) == [1, 2]
    # It never finished: the rerun reports what the first run did.
    assert reported(ledger, open_season(ledger, request())) == [1]


def test_a_crashed_first_opening_is_reported():
    ledger = FakeOpenings()
    open_season(ledger, request())
    open_season(ledger, request(SECOND, repeat_reason="cambio"))
    assert reported(ledger, open_season(ledger, request(SECOND))) == [1, 2]


def test_configurations_stop_at_the_one_reported():
    ledger = FakeOpenings()
    for setup, repeat in ((FIRST, None), (FIRST, None), (SECOND, "cambio")):
        open_season(ledger, request(setup, repeat_reason=repeat))
    _, second, third = ledger.history()
    assert reported(ledger, second) == [1]
    assert reported(ledger, third) == [1, 3]
