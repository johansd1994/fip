"""The Spanish report and cards of the final evaluation: aggregates only.

The text is about 2024/25, the only sealed season: another one needs its own.
"""

from collections.abc import Mapping, Sequence
from datetime import UTC
from typing import Any

from src.analytics.stats import Mean
from src.application.ports import SeasonOpening
from src.ml.evaluation.walk import Evaluation
from src.pipelines.models.charts import LABELS
from src.pipelines.models.report import (
    DESCRIPTIONS,
    comparison_table,
    fallback_table,
    flag_table,
    goals_table,
    hyper_text,
    interval_text,
    reliability_table,
    scores_table,
)
from src.pipelines.models.summary import Summary
from src.pipelines.reporting.markdown import table

_EXPOSURE = (
    "Al diseñar S03 se consultaron las medias de goles y la proporción de local, "
    "empate y visitante de 2024/25 por competición, y en S02 los puntos de tres "
    "equipos de Premier League. Ninguna decisión se tomó con esos datos, pero el "
    "test no es completamente ciego."
)
_LIMITATIONS = (
    "- Es una sola temporada: los intervalos sólo reflejan la variación entre "
    "fechas.",
    "- El historial se descargó después: cada resultado se da por conocido 24 horas "
    "después del inicio.",
    "- Comparar siete modelos hace probable que alguno parezca mejor por azar.",
    "- La comparación oficial usa probabilidades sin calibrar.",
    "- Después de esta apertura no queda una temporada limpia: S11 y S12 sólo "
    "podrán comparar en forma exploratoria.",
    "- No es asesoramiento de apuestas.",
)


def _differences(rows: Mapping[str, Mean], base: str) -> str:
    return table(
        ["Modelo", "n", f"Diferencia de LogLoss con {base} [IC 95 %]"],
        [[LABELS[name], found.n, interval_text(found)] for name, found in rows.items()],
    )


def _degradation(test: Summary, validation: Summary) -> str:
    rows = []
    for name in test.official:
        before = validation.official[name]["all"].log_loss
        after = test.official[name]["all"].log_loss
        assert before.value is not None and after.value is not None
        rows.append(
            [
                LABELS[name],
                before.n,
                interval_text(before),
                after.n,
                interval_text(after),
                f"{after.value - before.value:+.4f}",
            ]
        )
    return table(
        ["Modelo", "n 2023/24", "LogLoss 2023/24", "n 2024/25", "LogLoss", "Cambio"],
        rows,
    )


def _coverage(content: Mapping[str, Any]) -> str:
    def share(value: float | None) -> str:
        return "s/d" if value is None else f"{value:.1%}"

    return table(
        ["Feature", "En los modelos", "2022/23", "2023/24", "2024/25"],
        [
            [
                name,
                "sí" if name in content["features"] else "no",
                *(share(found[s]) for s in ("train", "validation", "test")),
            ]
            for name, found in content["coverage"].items()
        ],
    )


def _openings(history: Sequence[SeasonOpening]) -> list[str]:
    return [
        f"Aperturas: {len(history)} (configuraciones distintas y repeticiones "
        "justificadas, hasta ésta). Repetir una configuración también queda registrado, en "
        "[openings.md](openings.md).",
        table(
            ["Nº", "Fecha (UTC)", "Motivo", "Motivo de repetición"],
            [
                [
                    number,
                    (
                        o.opened_at.astimezone(UTC).date().isoformat()
                        if o.opened_at
                        else "-"
                    ),
                    o.reason,
                    o.repeat_reason or "-",
                ]
                for number, o in enumerate(history, 1)
            ],
        ),
    ]


def _retirement(content: Mapping[str, Any], champion: str) -> str:
    if champion == "m0":
        return "El campeón es M0: la regla de retiro no aplica."
    if content["retirement_command"] is None:
        return (
            f"El campeón ({LABELS[champion]}) mejora a M0 con un intervalo que "
            "excluye el cero: se mantiene."
        )
    return (
        f"El campeón ({LABELS[champion]}) **no mejora a M0** con un intervalo que "
        "excluya el cero: según la regla se retira y M0 ocupa su lugar. Este "
        "comando no cambia el campeón; para hacerlo:\n\n"
        f"```\n{content['retirement_command']}\n```"
    )


def render_final(
    test: Summary,
    validation: Summary,
    result: Evaluation,
    content: Mapping[str, Any],
    history: Sequence[SeasonOpening],
    champion: str,
) -> str:
    n = content["n"]
    paired = {name: Mean(**found) for name, found in content["paired_with_m1"].items()}
    champion_m0 = Mean(**content["champion_minus_m0"])
    order = tuple(test.official)
    parts = [
        "# Evaluación final con 2024/25 (Sprint 06)",
        "Este reporte mide y no elige: el campeón, los hiperparámetros y las "
        "features se congelaron antes de abrir la temporada. Si otro modelo "
        "resulta mejor aquí, sólo se informa.",
        "## Regla de retiro",
        _retirement(content, champion),
        "## Datos y protocolo",
        f"Test: n = {n['test']} partidos de liga de 2024/25 en bloques mensuales, "
        "reajustados con lo conocido a cada corte; los mismos para todos los "
        f"modelos. Sin resultado y sin puntuar: {n['unscored']}. Intervalos del "
        "95 % por remuestreo de fechas.",
        table(["Bloque", "n"], [[b["block"], b["n"]] for b in n["blocks"]]),
        table(
            ["Modelo", "Versión", "Hiperparámetros"],
            [
                [
                    LABELS[name],
                    content["setup"]["versions"][name]["version_id"],
                    hyper_text(content["setup"]["hyperparameters"][name]),
                ]
                for name in order
            ],
        ),
        f"Configuración congelada: {content['setup_sha256']}.",
        "## Comparación",
        "La comparación oficial usa las probabilidades sin calibrar; la calibrada "
        "es secundaria.",
        comparison_table(test),
        "![LogLoss](log_loss.png)",
        "## Diferencias pareadas",
        "Partido a partido; un valor negativo es mejor que la referencia.",
        _differences(paired, "M1"),
        f"### Campeón frente a M0: {interval_text(champion_m0)} (n = {champion_m0.n})",
        "## Por liga y equipos nuevos",
    ]
    for name in order:
        parts += [f"### {LABELS[name]}", scores_table(test, name)]
    parts += [
        "## Goles",
        goals_table(test, tuple(test.goals)),
        "## Frente a 2023/24",
        "Las cifras de 2023/24 salen de los mismos bloques de las evaluaciones "
        "originales.",
        _degradation(test, validation),
        "## Calibración",
        "![Curvas de calibración](calibration.png)",
    ]
    for name in order:
        parts += [f"### {LABELS[name]}", reliability_table(test, name)]
    parts += [
        "## Cobertura de features",
        "Partidos con resultado y valor presente. La lista de features es la de las "
        "temporadas abiertas: 2024/25 no la cambia.",
        _coverage(content),
        "## Avisos y fallbacks",
        flag_table(test),
        fallback_table([f for f in result.fallbacks if f["block"].startswith("test-")]),
        "## Aperturas de la temporada",
        *_openings(history),
        "## Exposición previa (S03)",
        _EXPOSURE,
        "## Limitaciones",
        "\n".join(_LIMITATIONS),
    ]
    return "\n\n".join(parts) + "\n"


def final_card(
    name: str,
    test: Summary,
    validation: Summary,
    result: Evaluation,
    content: Mapping[str, Any],
    champion: str,
) -> str:
    version = content["setup"]["versions"][name]["version_id"]
    state = "campeón congelado" if name == champion else "no es el campeón"
    libraries = ", ".join(f"{k} {v}" for k, v in content["libraries"].items())
    parts = [
        f"# Model card: {LABELS[name]}",
        DESCRIPTIONS[name],
        f"Versión {version}: {state}. Esta evaluación mide y no elige.",
        f"## Validación (2023/24), n = {len(validation.matches)}",
        scores_table(validation, name),
        f"## Test (2024/25), n = {len(test.matches)}",
        scores_table(test, name),
    ]
    if name in ("m4", "m5", "m6"):
        parts += ["## Features", ", ".join(content["features"])]
    parts += [
        "## Hiperparámetros",
        hyper_text(content["setup"]["hyperparameters"][name]),
        "## Origen",
        "\n".join(
            (
                f"- Hash del dataset con 2024/25: {content['dataset_sha256']}",
                f"- Hash del esquema: {content['schema_sha256']}",
                f"- Configuración congelada: {content['setup_sha256']}",
                f"- Librerías: {libraries}",
            )
        ),
        "## Fallbacks",
        fallback_table(result.fallbacks, name),
        "## Limitaciones",
        "\n".join(_LIMITATIONS),
    ]
    return "\n\n".join(parts) + "\n"


def render_openings(history: Sequence[SeasonOpening]) -> str:
    """Every recorded opening, reruns included: outside the hashed outputs."""
    rows = [
        [
            o.opening_id,
            o.opened_at.isoformat() if o.opened_at else "-",
            o.reason,
            o.repeat_reason or "-",
            o.code_revision[:12],
            o.setup_sha256[:12],
            o.content_sha256[:12] if o.content_sha256 else "sin terminar",
        ]
        for o in history
    ]
    header = ["Id", "Fecha", "Motivo", "Repetición", "Commit", "Config.", "Resultado"]
    return (
        "\n\n".join(("# Aperturas registradas de 2024/25", table(header, rows))) + "\n"
    )
