"""Manual promotion and rollback of the champion. Messages are for the user."""

from collections.abc import Callable, Sequence

from src.application.ports import (
    PHASE,
    TARGET,
    ModelRegistryPort,
    ModelVersion,
    Promotion,
    PromotionKind,
    RegistryTransaction,
)

# Raises RegistryError unless the version can serve today.
Check = Callable[[ModelVersion], None]
NOTHING_BEFORE = "No hay un campeón anterior al actual: no hay a dónde volver."


class RegistryError(Exception):
    """The message is for the user and carries no data."""


def _require_reason(reason: str) -> str:
    if not reason.strip():
        raise RegistryError("El motivo no puede estar vacío (--reason).")
    return reason.strip()


def previous_champions(history: Sequence[Promotion]) -> list[str]:
    """The champions a rollback can return to, the current one last.

    A promotion adds one and a rollback removes one, so two rollbacks in a row
    go two champions back instead of undoing each other.
    """
    found: list[str] = []
    for change in history:
        if change.kind is PromotionKind.PROMOTION:
            found.append(change.version_id)
        else:
            found.pop()
    return found


def _change(
    transaction: RegistryTransaction,
    found: ModelVersion,
    kind: PromotionKind,
    reason: str,
    check: Check,
) -> Promotion:
    champion = transaction.champion()
    check(found)
    change = Promotion(
        champion.version_id if champion else None,
        found.version_id,
        kind,
        reason,
        against_rule=not found.chosen_by_rule,
    )
    transaction.apply(change)
    return change


def promote(
    registry: ModelRegistryPort,
    version_id: str,
    reason: str,
    *,
    against_rule: bool,
    check: Check,
) -> Promotion:
    reason = _require_reason(reason)
    with registry.locked(TARGET, PHASE) as transaction:
        found = transaction.version(version_id)
        if found is None:
            raise RegistryError("Versión desconocida: consulta models list.")
        champion = transaction.champion()
        if champion and champion.version_id == version_id:
            raise RegistryError("Esa versión ya es el campeón.")
        if not found.chosen_by_rule and not against_rule:
            raise RegistryError(
                "La regla de decisión de su evaluación no eligió ese modelo; para "
                "promoverlo igual, añade --against-rule y quedará registrado."
            )
        return _change(transaction, found, PromotionKind.PROMOTION, reason, check)


def rollback(registry: ModelRegistryPort, reason: str, *, check: Check) -> Promotion:
    """Back to the champion before the current one."""
    reason = _require_reason(reason)
    with registry.locked(TARGET, PHASE) as transaction:
        champions = previous_champions(transaction.history())
        if len(champions) < 2:
            raise RegistryError(NOTHING_BEFORE)
        found = transaction.version(champions[-2])
        assert found is not None  # the history references existing versions
        return _change(transaction, found, PromotionKind.ROLLBACK, reason, check)
