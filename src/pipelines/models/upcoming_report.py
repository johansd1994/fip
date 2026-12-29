"""What `models cli upcoming` prints: one line a match."""

from collections.abc import Mapping
from datetime import datetime, tzinfo

from src.application.ports import UpcomingPrediction
from src.domain.upcoming import likeliest_scores
from src.pipelines.models.upcoming import Computed


def _when(kickoff: datetime, zone: tzinfo) -> str:
    return kickoff.astimezone(zone).strftime("%d/%m %H:%M")


def _champion(row: UpcomingPrediction, family: str) -> str:
    home, draw, away = (100 * p for p in row.probabilities)
    return f"{family.upper()} L {home:.1f} E {draw:.1f} V {away:.1f}"


def _goals(row: UpcomingPrediction | None) -> str:
    if row is None or row.expected_goals is None:
        return "M3 sin goles"
    found = "M3 goles {:.2f}-{:.2f}".format(*row.expected_goals)
    if row.matrix is None:
        return f"{found}; sin marcadores"
    scores = ", ".join(
        f"{home}-{away} {100 * p:.1f}" for home, away, p in likeliest_scores(row.matrix)
    )
    return f"{found}; {scores}"


def _lines(
    found: Computed, refused: Mapping[int, str], zone: tzinfo
) -> tuple[list[str], int]:
    champion, goals = found.versions[0], found.versions[-1]
    rows = {(r.fixture_id, r.version_id): r for r in found.rows}
    lines = []
    for row in found.rows:
        if row.version_id != champion.version_id or row.fixture_id in refused:
            continue
        match = found.matches[row.fixture_id]
        second = rows.get((row.fixture_id, goals.version_id))
        warnings = dict.fromkeys((*row.warnings, *(second.warnings if second else ())))
        lines.append(
            f"{_when(row.kickoff_at, zone)}  {match.home_name} - {match.away_name} | "
            f"{_champion(row, champion.family)} | {_goals(second)} | "
            f"avisos: {', '.join(warnings) or 'ninguno'}"
        )
    return lines, len(lines)


def _skipped(found: Computed, refused: Mapping[int, str], zone: tzinfo) -> list[str]:
    lines = [
        f"  {_when(s.kickoff, zone)}  {s.home_name} - {s.away_name}: {s.reason}"
        + (f" ({s.detail})" if s.detail else "")
        for s in found.skipped
    ]
    for fixture_id, reason in refused.items():
        match = found.matches[fixture_id]
        lines.append(
            f"  {_when(match.kickoff, zone)}  {match.home_name} - "
            f"{match.away_name}: {reason}"
        )
    return ["Omitidos:", *lines] if lines else ["Omitidos: ninguno."]


def describe_upcoming(
    found: Computed,
    refused: Mapping[int, str],
    *,
    write: bool,
    zone: tzinfo,
    source_sha256: str,
) -> str:
    champion, goals = found.versions[0], found.versions[-1]
    lines = [f"Versiones: {champion.version_id} y {goals.version_id}. Hora de Bogotá."]
    if any(v.model_source_sha256 != source_sha256 for v in found.versions):
        lines.append("Aviso: el código de los modelos no es el registrado.")
    matches, count = _lines(found, refused, zone)
    nothing = (
        "No se guardó ninguno de los partidos calculados."
        if found.rows
        else "No hay partidos que predecir en los próximos 7 días."
    )
    lines += matches or [nothing]
    lines += _skipped(found, refused, zone)
    if write:
        stored = sum(r.fixture_id not in refused for r in found.rows)
        lines.append(f"Guardados: {count} partidos ({stored} filas).")
    else:
        lines.append(f"Ensayo, no se escribió: {count} partidos. Añade --write.")
    return "\n".join(lines)
