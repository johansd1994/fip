"""What `cards cli upcoming` prints: a match and its two elevens at risk."""

from collections.abc import Mapping
from datetime import tzinfo

from src.application.ports import CardForecast, CardSide
from src.domain.cards import FORECAST_VERSION, at_least
from src.pipelines.cards.upcoming import Computed

_SHOWN = 3


def _team(name: str, side: CardSide, names: Mapping[int, str], zone: tzinfo) -> str:
    if side.sheet_kickoff_at is None:
        return f"    {name}: sin planilla de liga, no hay titulares probables."
    risk = ", ".join(
        f"{names[s.player_id]} {100 * s.probability:.0f} %"
        for s in side.starters[:_SHOWN]
    )
    sheet = side.sheet_kickoff_at.astimezone(zone).strftime("%d/%m/%Y")
    return f"    {name} (planilla del {sheet}): {risk or 'sin titulares'}"


def _lines(row: CardForecast, found: Computed, zone: tzinfo) -> list[str]:
    match, home, away = found.matches[row.fixture_id], row.home, row.away
    total = home.expected_yellows + away.expected_yellows
    when = row.kickoff_at.astimezone(zone).strftime("%d/%m %H:%M")
    return [
        f"{when}  {match.home_name} - {match.away_name} | amarillas "
        f"{home.expected_yellows:.2f}-{away.expected_yellows:.2f} (liga "
        f"{home.league_mean:.2f}-{away.league_mean:.2f}), total {total:.2f}, "
        f"5 o más {100 * at_least(5, total):.0f} % | rojas en la liga "
        f"{100 * row.league_red_rate:.0f} % | avisos: "
        f"{', '.join(row.warnings) or 'ninguno'}",
        _team(match.home_name, home, found.names, zone),
        _team(match.away_name, away, found.names, zone),
    ]


def describe_cards_run(
    found: Computed, refused: Mapping[int, str], *, write: bool, zone: tzinfo
) -> str:
    lines = [f"Tarjetas {FORECAST_VERSION}. Hora de Bogotá."]
    kept = [r for r in found.rows if r.fixture_id not in refused]
    for row in kept:
        lines += _lines(row, found, zone)
    if not found.rows:
        lines.append("No hay partidos que pronosticar en los próximos 7 días.")
    omitted = [
        f"  {s.kickoff.astimezone(zone):%d/%m %H:%M}  {s.home_name} - "
        f"{s.away_name}: {s.reason}" + (f" ({s.detail})" if s.detail else "")
        for s in found.skipped
    ] + [
        f"  {found.matches[f].home_name} - {found.matches[f].away_name}: {reason}"
        for f, reason in refused.items()
    ]
    lines += ["Omitidos:", *omitted] if omitted else ["Omitidos: ninguno."]
    if write:
        lines.append(f"Guardados: {len(kept)} partidos.")
    else:
        lines.append(f"Ensayo, no se escribió: {len(kept)} partidos. Añade --write.")
    return "\n".join(lines)
