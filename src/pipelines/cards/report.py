"""The evaluation as deterministic files: JSON and a short Spanish summary."""

import json
from pathlib import Path
from typing import Any

_PIECES = {"league": "liga", "team": "equipo", "starters": "titulares"}
_VARIANTS = {"actual": "alineación anunciada", "probable": "titulares probables"}
_TARGETS = {
    "team": "amarillas por equipo",
    "match": "total del partido",
    "starters": "amarilla de cada titular",
}


def rounded(value: Any) -> Any:
    """Ten decimals: the last bits of a sum are not a result."""
    if isinstance(value, float):
        return round(value, 10)
    if isinstance(value, dict):
        return {k: rounded(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [rounded(v) for v in value]
    return value


def _number(found: dict) -> str:
    text = f"{found['value']:.4f}"
    if found["low"] is not None:
        text += f" [{found['low']:.4f}; {found['high']:.4f}]"
    return text


def summary(report: dict) -> str:
    lines = [
        "# Pronóstico de amarillas: evaluación en 2023/24",
        "",
        f"Temporadas leídas: {', '.join(report['season_guard'])}. "
        f"Semilla {report['seed']}. Datos {report['data_sha256'][:12]}.",
        f"Elegido en 2022/23: {json.dumps(report['chosen'], sort_keys=True)}.",
        "Intervalos del 95 % por bloques de fecha. Ganancia positiva: mejor.",
    ]
    for variant, title in _VARIANTS.items():
        lines += ["", f"## Con {title}"]
        for target, label in _TARGETS.items():
            found = report["results"][variant][target]
            n = found["loss"]["league"]["n"]
            lines += ["", f"### {label.capitalize()} (n = {n})", ""]
            lines += [
                f"- LogLoss {_PIECES[k]}: {_number(v)}"
                for k, v in found["loss"].items()
            ]
            lines += [
                "- Ganancia de {} sobre {}: {}".format(
                    *(_PIECES[p] for p in k.split("_over_")), _number(v)
                )
                for k, v in found["gain"].items()
            ]
            lines.append(f"- Aceptado: {_PIECES[found['accepted']]}.")
    reds = report["results"]["reds"]
    lines += [
        "",
        "## Rojas",
        "",
        f"Frecuencia de la liga {reds['predicted']:.4f}; observado "
        f"{reds['observed']:.4f} en {reds['n']} equipos-partido.",
        "",
        f"Exclusiones y cobertura: {json.dumps(report['counts'], sort_keys=True)}.",
    ]
    return "\n".join(lines) + "\n"


def write(report: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    content = rounded(report)
    for name, text in (
        ("evaluation.json", json.dumps(content, indent=1, sort_keys=True) + "\n"),
        ("summary.md", summary(content)),
    ):
        (out / name).write_text(text, encoding="utf-8", newline="\n")
