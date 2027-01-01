"""The validation as deterministic files: JSON and a short Spanish summary."""

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from src.pipelines.cards.report import rounded

_SOURCES = {
    "in_play": "en vivo",
    "champion": "previa campeona",
    "m3": "previa M3",
    "history": "frecuencia histórica",
}


def _number(found: Mapping[str, Any]) -> str:
    if found["value"] is None:
        return "sin dato"
    text = f"{found['value']:.4f}"
    if found["low"] is not None:
        text += f" [{found['low']:.4f}; {found['high']:.4f}]"
    return text


def _answer(accepted: bool) -> str:
    return "aceptada" if accepted else "no aceptada"


def summary(report: Mapping[str, Any]) -> str:
    first, second, third = (report[f"rule{n}"] for n in (1, 2, 3))
    lines = [
        "# Predicción en vivo: validación en 2023/24",
        "",
        f"Casos: {json.dumps(report.get('cases'), sort_keys=True)}.",
        "Intervalos del 95 % por partido. Ganancia positiva: mejor el modelo en vivo.",
        "",
        f"## Regla 1: ¿sirve en vivo? {_answer(first['accepted'])}",
        "",
        f"Partidos: {first['matches']}. Media de los minutos 15, 30, 45, 60 y 75.",
        "",
    ]
    lines += [
        f"- LogLoss {_SOURCES[k]}: {_number(v)}" for k, v in first["loss"].items()
    ]
    lines += [
        f"- Ganancia sobre {_SOURCES[k]}: {_number(first[f'vs_{k}'])}"
        for k in ("champion", "m3", "history")
    ]
    lines += ["", "| Minuto | En vivo | Campeona | M3 | Historia | Ganancia |"]
    lines.append("|---|---|---|---|---|---|")
    for minute, found in first["by_minute"].items():
        losses = " | ".join(f"{found['loss'][s]['value']:.4f}" for s in _SOURCES)
        lines.append(f"| {minute} | {losses} | {_number(found['vs_champion'])} |")
    lines += ["", "| Liga | Partidos | Ganancia sobre la campeona |", "|---|---|---|"]
    lines += [
        f"| {name} | {f['matches']} | {_number(f['vs_champion'])} |"
        for name, f in first["by_league"].items()
    ]
    lines += [
        "",
        f"## Regla 2: ¿sirve el factor? {_answer(second['accepted'])}",
        "",
        f"Partidos con expulsión: {second['matches']} ({second['cuts']} cortes; "
        f"{second['matches_without_cut']} sin corte antes del 90).",
        "",
        f"- LogLoss con factor: {_number(second['loss_with'])}",
        f"- LogLoss sin factor: {_number(second['loss_without'])}",
        f"- Ganancia del factor: {_number(second['gain'])}",
        "",
        "| Liga | Partidos | Ganancia del factor |",
        "|---|---|---|",
    ]
    lines += [
        f"| {name} | {f['matches']} | {_number(f['gain'])} |"
        for name, f in second["by_league"].items()
    ]
    lines += [
        "",
        "## Regla 3: calibración y frecuencia histórica",
        "",
        f"Ganancia sobre la frecuencia histórica: {_number(third['vs_history'])}.",
    ]
    for source, sides in third["calibration"].items():
        for side, bins in sides.items():
            found = ", ".join(
                f"{b['predicted']:.2f}/{b['observed']:.2f} ({b['n']})" for b in bins
            )
            lines.append(
                f"- {_SOURCES[source]}, {side}, previsto/observado (n): {found}"
            )
    return "\n".join(lines) + "\n"


def write(report: Mapping[str, Any], out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    content = rounded(report)
    for name, text in (
        ("evaluation.json", json.dumps(content, indent=1, sort_keys=True) + "\n"),
        ("summary.md", summary(content)),
    ):
        (out / name).write_text(text, encoding="utf-8", newline="\n")
