"""The Spanish report and model cards: aggregates only, never a fixture."""

from collections.abc import Mapping, Sequence
from typing import Any

from src.analytics.cohort import COHORT
from src.analytics.stats import MIN_DATES, REPLICATES, SEED, Mean
from src.ml.baselines.contract import OUTCOMES
from src.ml.evaluation.walk import ORDER, Evaluation
from src.pipelines.models.charts import LABELS, OUTCOME_NAMES
from src.pipelines.models.summary import ALL, GOAL_MODELS, NEW_TEAMS, Summary
from src.pipelines.reporting.markdown import table

_DESCRIPTIONS = {
    "m0": "Proporción previa de local, empate y visitante de cada liga, "
    "suavizada hacia el promedio de las ligas. Es la referencia.",
    "m1": "Regresión logística multinomial sobre la diferencia de Elo previa al "
    "partido, con K y ventaja local ajustados.",
    "m2": "Goles Poisson por liga: intercepto, ventaja local, ataque y defensa por "
    "equipo, con regularización ridge y olvido temporal. Las fuerzas se reajustan "
    "en cada fecha.",
    "m3": "Las intensidades de M2 más el ajuste Dixon-Coles de marcadores bajos. "
    "El ajuste es en dos pasos: rho se estima con las intensidades fijas.",
    "m4": "Regresión logística multinomial L2 sobre las features con cobertura "
    "suficiente, estandarizadas e imputadas con medianas de train.",
}
_LIMITATIONS = (
    "- Los hiperparámetros se eligieron con medio año (enero a junio de 2023): "
    "pueden ser inestables.",
    "- Elegir entre cinco modelos con la misma temporada favorece un poco al "
    "ganador.",
    "- La temporada 2024/25 sigue sellada y no se evaluó.",
    "- La comparación oficial usa probabilidades sin calibrar; la calibrada es "
    "secundaria, no corresponde a la matriz de marcadores y su temperatura usa "
    "también las predicciones con que se eligieron los hiperparámetros.",
    "- Dixon-Coles se ajusta en dos pasos, no por verosimilitud conjunta.",
    "- No es asesoramiento de apuestas.",
)


def _number(found: Mean, digits: int = 4) -> str:
    if found.value is None:
        return "s/d"
    text = f"{found.value:.{digits}f}"
    if found.low is not None:
        text += f" [{found.low:.{digits}f}; {found.high:.{digits}f}]"
    return text


def _league(code: str) -> str:
    names = {c.external_id: c.name for c in COHORT.competitions}
    return names.get(code, f"Liga {code}")


def _group(key: str) -> str:
    if key == ALL:
        return "Todas"
    return "Con equipo nuevo en la liga" if key == NEW_TEAMS else _league(key)


def _hyper(values: Mapping[str, float]) -> str:
    return ", ".join(f"{name}={value:g}" for name, value in values.items())


def grid_edges(
    chosen: Mapping[str, float], grid: Sequence[Mapping[str, Any]]
) -> list[str]:
    """Hyperparameters whose best value may lie outside the declared grid."""
    edges = []
    for name, value in chosen.items():
        tried = {row["hyperparameters"][name] for row in grid}
        if len(tried) > 1 and value in (min(tried), max(tried)):
            edges.append(name)
    return edges


def _edge_note(result: Evaluation) -> str:
    found = [
        f"{LABELS[name]} ({', '.join(edges)})"
        for name in ORDER
        if (edges := grid_edges(result.hyperparameters[name], result.grid[name]))
    ]
    if not found:
        return "Ningún valor elegido quedó en el borde de su grilla."
    return (
        f"Quedaron en el borde de su grilla: {'; '.join(found)}. El mejor valor "
        "podría estar fuera del rango declarado; la grilla no se amplió después "
        "de ver los resultados."
    )


def _scores(summary: Summary, name: str) -> str:
    return table(
        ["Grupo", "n", "LogLoss [IC 95 %]", "Brier [IC 95 %]"],
        [
            [_group(key), s.log_loss.n, _number(s.log_loss), _number(s.brier)]
            for key, s in summary.official[name].items()
        ],
    )


def _goals(summary: Summary, names: Sequence[str]) -> str:
    return table(
        ["Modelo", "n (goles de un equipo)", "MAE", "RMSE", "Desviación de Poisson"],
        [
            [
                LABELS[name],
                found.n,
                _number(found.mae),
                _number(found.rmse),
                _number(found.deviance),
            ]
            for name, found in ((n, summary.goals[n]) for n in names)
        ],
    )


def _reliability(summary: Summary, name: str) -> str:
    rows = []
    for outcome in OUTCOMES:
        rows += [
            [
                OUTCOME_NAMES[outcome],
                f"{b.low:.1f}-{b.high:.1f}",
                b.n,
                f"{b.predicted:.3f}",
                f"{b.observed:.3f}",
            ]
            for b in summary.reliability[name][outcome]
        ]
    return table(["Resultado", "Tramo", "n", "Predicha", "Observada"], rows)


def _fallbacks(fallbacks: Sequence[Mapping[str, Any]], name: str | None = None) -> str:
    found = [f for f in fallbacks if name in (None, f["model"])]
    if not found:
        return "Ningún ajuste necesitó usar M0."
    return table(
        ["Modelo", "Bloque", "Liga", "Día", "n", "Motivo"],
        [
            [
                LABELS[f["model"]],
                f["block"],
                _league(f["league"]) if "league" in f else "-",
                f.get("day") or "-",
                f.get("n", "-"),
                f["reason"],
            ]
            for f in found
        ],
    )


def _decision(summary: Summary) -> str:
    return table(
        ["Candidato", "Frente a", "Diferencia de LogLoss [IC 95 %]", "Decisión"],
        [
            [
                LABELS[s.candidate],
                LABELS[s.current],
                _number(s.difference),
                s.reason,
            ]
            for s in summary.decision.steps
        ],
    )


def render(summary: Summary, result: Evaluation, content: Mapping[str, Any]) -> str:
    n = content["n"]
    comparison = []
    for name in ORDER:
        scores = summary.official[name][ALL]
        calibrated = summary.calibrated[name]
        comparison.append(
            [
                LABELS[name],
                scores.log_loss.n,
                _number(scores.log_loss),
                _number(scores.brier),
                _number(calibrated.log_loss),
                _number(calibrated.brier),
            ]
        )
    parts = [
        "# Modelos estadísticos de referencia (Sprint 05)",
        f"Modelo elegido por la regla de decisión: "
        f"**{LABELS[summary.decision.choice]}**.",
        "## Datos y protocolo",
        f"Ajuste de hiperparámetros: n = {n['tuning']} partidos (enero a junio de "
        f"2023). Comparación: n = {n['comparison']} partidos de 2023/24 en bloques "
        "mensuales. Todos los modelos predicen los mismos partidos. Intervalos del "
        f"95 % por remuestreo de fechas ({REPLICATES} réplicas, semilla {SEED}); se "
        f"omiten con menos de {MIN_DATES} fechas.",
        table(
            ["Bloque", "n"],
            [[b["block"], b["n"]] for b in n["blocks"]],
        ),
        "## Comparación",
        "La comparación oficial usa las probabilidades sin calibrar.",
        table(
            [
                "Modelo",
                "n",
                "LogLoss",
                "Brier",
                "LogLoss calibrado",
                "Brier calibrado",
            ],
            comparison,
        ),
        "![LogLoss](log_loss.png)",
        "## Regla de decisión",
        "Un modelo reemplaza al elegido sólo si su LogLoss es menor y el intervalo "
        "de la diferencia, partido a partido, excluye el cero.",
        _decision(summary),
        "## Por liga y equipos nuevos",
    ]
    for name in ORDER:
        parts += [f"### {LABELS[name]}", _scores(summary, name)]
    parts += [
        "## Goles",
        _goals(summary, GOAL_MODELS),
        "## Calibración",
        "![Curvas de calibración](calibration.png)",
    ]
    for name in ORDER:
        parts += [f"### {LABELS[name]}", _reliability(summary, name)]
    parts.append("## Hiperparámetros y sensibilidad")
    parts.append(
        "Elegidos sólo con el LogLoss de los bloques de ajuste. M3 usa los de M2."
    )
    parts.append(_edge_note(result))
    for name in ORDER:
        chosen = result.hyperparameters[name]
        parts += [
            f"### {LABELS[name]}: {_hyper(chosen)}",
            table(
                ["Hiperparámetros", "n", "LogLoss de ajuste", "Predichos con M0"],
                [
                    [
                        _hyper(row["hyperparameters"]),
                        row["n"],
                        f"{row['log_loss']:.5f}",
                        row["fallbacks"],
                    ]
                    for row in result.grid[name]
                ],
            ),
        ]
    parts += [
        "## Avisos y fallbacks",
        table(
            ["Modelo", "Aviso", "Partidos"],
            [
                [LABELS[name], flag, count]
                for name in ORDER
                for flag, count in summary.flags[name].items()
            ],
        ),
        _fallbacks(result.fallbacks),
        "## Limitaciones",
        "\n".join(_LIMITATIONS),
    ]
    return "\n\n".join(parts) + "\n"


def model_card(
    name: str, summary: Summary, result: Evaluation, content: Mapping[str, Any]
) -> str:
    chosen = summary.decision.choice == name
    libraries = ", ".join(f"{k} {v}" for k, v in content["libraries"].items())
    git = content["git"]
    parts = [
        f"# Model card: {LABELS[name]}",
        _DESCRIPTIONS[name],
        (
            "Estado: elegido por la regla de decisión."
            if chosen
            else "Estado: no elegido por la regla de decisión."
        ),
        "## Datos",
        f"Comparación en 2023/24, n = {len(summary.matches)} partidos de liga a 90 "
        f"minutos. Ajuste de hiperparámetros, n = {content['n']['tuning']}.",
        "## Métricas (sin calibrar)",
        _scores(summary, name),
    ]
    if name in GOAL_MODELS:
        parts += ["## Goles", _goals(summary, (name,))]
    if name == "m4":
        parts += ["## Features", ", ".join(content["features"])]
    parts += [
        "## Hiperparámetros",
        _hyper(result.hyperparameters[name]),
        "## Origen",
        "\n".join(
            (
                f"- Fuente: {COHORT.provider}. Features {content['feature_version']}.",
                f"- Hash del dataset: {content['dataset_sha256']}",
                f"- Hash del esquema: {content['schema_sha256']}",
                f"- Commit: {git['commit']} (cambios sin commit: {git['dirty']})",
                f"- Librerías: {libraries}",
            )
        ),
        "## Fallbacks",
        _fallbacks(result.fallbacks, name),
        "## Limitaciones",
        "\n".join(_LIMITATIONS),
    ]
    return "\n\n".join(parts) + "\n"
