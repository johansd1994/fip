"""Promotion and rollback rules, without a database or files."""

import pytest

from src.application.model_registry import RegistryError, promote, rollback
from src.application.ports import ModelState, PromotionKind
from tests.fake_registry import FakeRegistry, version


def accept(found):
    return None


def states(registry):
    return {key: found.state.value for key, found in registry.stored.items()}


@pytest.fixture
def registry():
    return FakeRegistry(*(version(name) for name in ("a", "b", "c")))


def crown(registry, name, **options):
    options = {"against_rule": False, "check": accept, **options}
    return promote(registry, name, "motivo", **options)


def back(registry):
    return rollback(registry, "volver", check=accept).version_id


def test_promoting_retires_the_previous_champion(registry):
    first = crown(registry, "a")
    second = crown(registry, "b")
    assert (first.previous_version_id, second.previous_version_id) == (None, "a")
    assert second.kind is PromotionKind.PROMOTION and not second.against_rule
    assert states(registry) == {"a": "retired", "b": "champion", "c": "candidate"}
    assert [c.version_id for c in registry.history()] == ["a", "b"]


@pytest.mark.parametrize("reason", ["", "   "])
def test_a_reason_is_required(registry, reason):
    with pytest.raises(RegistryError, match="motivo"):
        promote(registry, "a", reason, against_rule=False, check=accept)
    crown(registry, "a")
    crown(registry, "b")
    with pytest.raises(RegistryError, match="motivo"):
        rollback(registry, reason, check=accept)


def test_unknown_and_current_versions_are_refused(registry):
    with pytest.raises(RegistryError, match="desconocida"):
        crown(registry, "z")
    crown(registry, "a")
    with pytest.raises(RegistryError, match="ya es el campeón"):
        crown(registry, "a")
    assert len(registry.history()) == 1


def test_the_decision_rule_can_only_be_passed_over_explicitly():
    registry = FakeRegistry(version("a", chosen_by_rule=False), version("b"))
    with pytest.raises(RegistryError, match="--against-rule"):
        crown(registry, "a")
    assert states(registry)["a"] == "candidate" and not registry.history()
    assert crown(registry, "a", against_rule=True).against_rule
    # The flag on a model the rule chose records nothing unusual.
    assert not crown(registry, "b", against_rule=True).against_rule


def test_a_failed_check_changes_nothing(registry):
    crown(registry, "a")

    def refuse(found):
        raise RegistryError("roto")

    with pytest.raises(RegistryError, match="roto"):
        crown(registry, "b", check=refuse)
    crown(registry, "b")
    with pytest.raises(RegistryError, match="roto"):
        rollback(registry, "volver", check=refuse)
    assert registry.champion().version_id == "b"
    assert len(registry.history()) == 2


def test_each_rollback_goes_one_champion_further_back(registry):
    for name in ("a", "b", "c"):
        crown(registry, name)
    assert back(registry) == "b"
    assert back(registry) == "a"  # not c again: a second rollback does not toggle
    with pytest.raises(RegistryError, match="no hay a dónde volver"):
        back(registry)
    assert states(registry) == {"a": "champion", "b": "retired", "c": "retired"}
    change = registry.history()[-1]
    assert change.kind is PromotionKind.ROLLBACK
    assert (change.previous_version_id, change.version_id) == ("b", "a")


def test_a_promotion_after_a_rollback_starts_from_the_restored_champion(registry):
    for name in ("a", "b"):
        crown(registry, name)
    back(registry)
    crown(registry, "c")
    assert back(registry) == "a"
    assert registry.stored["b"].state is ModelState.RETIRED


@pytest.mark.parametrize("promoted", [(), ("a",)])
def test_nothing_to_go_back_to(registry, promoted):
    for name in promoted:
        crown(registry, name)
    with pytest.raises(RegistryError, match="no hay a dónde volver"):
        back(registry)
