"""The rules for opening a sealed season. Messages are for the user."""

from collections.abc import Sequence
from dataclasses import replace

from src.application.model_registry import RegistryError
from src.application.ports import OpeningLedgerPort, SeasonOpening

__all__ = [
    "SeasonOpening",
    "complete_opening",
    "configurations",
    "needs_repeat_reason",
    "open_season",
]


def needs_repeat_reason(history: Sequence[SeasonOpening], setup: str) -> bool:
    return bool(history) and all(o.setup_sha256 != setup for o in history)


def open_season(ledger: OpeningLedgerPort, opening: SeasonOpening) -> SeasonOpening:
    """Commit the decision before anything of the season is read."""
    reason = opening.reason.strip()
    if not reason:
        raise RegistryError("El motivo no puede estar vacío (--reason).")
    repeat = (opening.repeat_reason or "").strip() or None
    with ledger.locked(opening.season) as transaction:
        history = transaction.history()
        if needs_repeat_reason(history, opening.setup_sha256):
            if repeat is None:
                raise RegistryError(
                    "La temporada ya se abrió con otra configuración congelada; "
                    "para abrirla de nuevo añade --repeat-reason y quedará "
                    "registrado."
                )
        elif not history:
            repeat = None  # there is nothing to justify
        return transaction.record(replace(opening, reason=reason, repeat_reason=repeat))


def complete_opening(
    ledger: OpeningLedgerPort, opening: SeasonOpening, content_sha256: str
) -> None:
    """The same frozen setup must give the same content.

    Only an opening with its own repeat reason may differ: the data of the season
    was corrected. Later runs must then reproduce that one.
    """
    assert opening.opening_id is not None
    with ledger.locked(opening.season) as transaction:
        finished = [
            o.content_sha256
            for o in transaction.history()
            if o.setup_sha256 == opening.setup_sha256 and o.content_sha256
        ]
        if (
            finished
            and finished[-1] != content_sha256
            and opening.repeat_reason is None
        ):
            raise RegistryError(
                "El resultado es distinto al de una corrida anterior con la misma "
                f"configuración congelada ({finished[-1][:12]} antes, "
                f"{content_sha256[:12]} ahora): no se publica. Revisa si cambiaron "
                "los datos de la temporada; si la corrección es legítima, repite "
                "con --repeat-reason."
            )
        transaction.complete(opening.opening_id, content_sha256)


def configurations(
    history: Sequence[SeasonOpening], current: SeasonOpening
) -> list[SeasonOpening]:
    """The openings to report: each new setup and each justified repetition.

    Up to the last one of the current setup. Plain reruns, later setups and other
    repetitions that never finished are left out, so a rerun reports the same.
    """
    found: list[SeasonOpening] = []
    last = 0
    for opening in history:
        new = all(o.setup_sha256 != opening.setup_sha256 for o in found)
        repetition = opening.repeat_reason and (
            opening.content_sha256 or opening.opening_id == current.opening_id
        )
        if new or repetition:
            found.append(opening)
            if opening.setup_sha256 == current.setup_sha256:
                last = len(found)
    return found[:last]
