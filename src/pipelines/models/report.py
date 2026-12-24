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

DESCRIPTIONS = {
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
    "m5": "Gradient boosting de árboles poco profundos (XGBoost) sobre las features "
    "con cobertura suficiente. Los faltantes entran como faltantes.",
    "m6": "Gradient boosting de árboles poco profundos (LightGBM) sobre las features "
    "con cobertura suficiente. Los faltantes entran como faltantes; si una no faltó "
    "nunca en train y los árboles la usan, el partido pasa a M0.",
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
_BOOSTING_LIMITATIONS = (
    "- Hay pocos partidos de entrenamiento para boosting: puede sobreajustar.",
    "- Los hiperparámetros se eligieron con medio año (enero a junio de 2023): "
    "pueden ser inestables.",
    "- 2023/24 ya se usó para elegir M1; volver a comparar allí favorece un poco al "
    "ganador.",
    "- La temporada 2024/25 sigue sellada y no se evaluó.",
    "- La comparación oficial usa probabilidades sin calibrar.",
    "- El mínimo por hoja de XGBoost es una suma de hessianos equivalente a 20 o 60 "
    "filas al inicio del boosting, no un conteo de filas.",
    "- La ablación es sólo informativa. «Sólo Elo» usa la `elo_diff` guardada en las "
    "features, no el K ni la ventaja local ajustados para M1.",
    "- No es asesoramiento de apuestas.",
)


def interval_text(found: Mean, digits: int = 4) -> str:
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


def hyper_text(values: Mapping[str, float]) -> str:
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


def _edge_note(result: Evaluation, order: Sequence[str] = ORDER) -> str:
    found = [
        f"{LABELS[name]} ({', '.join(edges)})"
        for name in order
        if (edges := grid_edges(result.hyperparameters[name], result.grid[name]))
    ]
    if not found:
        return "Ningún valor elegido quedó en el borde de su grilla."
    return (
        f"Quedaron en el borde de su grilla: {'; '.join(found)}. El mejor valor "
        "podría estar fuera del rango declarado; la grilla no se amplió después "
        "de ver los resultados."
    )


def two_value_note(grids: Mapping[str, Any]) -> str | None:
    """A hyperparameter with two values is always chosen at an edge."""
    names = {"depth": "la profundidad", "min_leaf": "el mínimo por hoja"}
    found = [
        text
        for name, text in names.items()
        if all(
            len({row[name] for row in grids[library]}) == 2
            for library in ("xgboost", "lightgbm")
        )
    ]
    if not found:
        return None
    verb = "sólo tienen" if len(found) > 1 else "sólo tiene"
    return (
        f"En M5 y M6, {' y '.join(found)} {verb} dos valores: cualquiera que se "
        "elija queda en un borde."
    )


def scores_table(summary: Summary, name: str) -> str:
    return table(
        ["Grupo", "n", "LogLoss [IC 95 %]", "Brier [IC 95 %]"],
        [
            [
                _group(key),
                s.log_loss.n,
                interval_text(s.log_loss),
                interval_text(s.brier),
            ]
            for key, s in summary.official[name].items()
        ],
    )


def goals_table(summary: Summary, names: Sequence[str]) -> str:
    return table(
        ["Modelo", "n (goles de un equipo)", "MAE", "RMSE", "Desviación de Poisson"],
        [
            [
                LABELS[name],
                found.n,
                interval_text(found.mae),
                interval_text(found.rmse),
                interval_text(found.deviance),
            ]
            for name, found in ((n, summary.goals[n]) for n in names)
        ],
    )


def reliability_table(summary: Summary, name: str) -> str:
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


def fallback_table(
    fallbacks: Sequence[Mapping[str, Any]], name: str | None = None
) -> str:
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
                interval_text(s.difference),
                s.reason,
            ]
            for s in summary.decision.steps
        ],
    )


def comparison_table(summary: Summary) -> str:
    rows = []
    for name in summary.official:
        scores = summary.official[name][ALL]
        calibrated = summary.calibrated[name]
        rows.append(
            [
                LABELS[name],
                scores.log_loss.n,
                interval_text(scores.log_loss),
                interval_text(scores.brier),
                interval_text(calibrated.log_loss),
                interval_text(calibrated.brier),
            ]
        )
    return table(
        ["Modelo", "n", "LogLoss", "Brier", "LogLoss calibrado", "Brier calibrado"],
        rows,
    )


def _protocol(content: Mapping[str, Any]) -> list[str]:
    n = content["n"]
    return [
        f"Ajuste de hiperparámetros: n = {n['tuning']} partidos (enero a junio de "
        f"2023). Comparación: n = {n['comparison']} partidos de 2023/24 en bloques "
        "mensuales. Todos los modelos predicen los mismos partidos. Intervalos del "
        f"95 % por remuestreo de fechas ({REPLICATES} réplicas, semilla {SEED}); se "
        f"omiten con menos de {MIN_DATES} fechas.",
        table(
            ["Bloque", "n"],
            [[b["block"], b["n"]] for b in n["blocks"]],
        ),
    ]


def _grid(result: Evaluation, name: str) -> list[str]:
    return [
        f"### {LABELS[name]}: {hyper_text(result.hyperparameters[name])}",
        table(
            ["Hiperparámetros", "n", "LogLoss de ajuste", "Predichos con M0"],
            [
                [
                    hyper_text(row["hyperparameters"]),
                    row["n"],
                    f"{row['log_loss']:.5f}",
                    row["fallbacks"],
                ]
                for row in result.grid[name]
            ],
        ),
    ]


def flag_table(summary: Summary) -> str:
    return table(
        ["Modelo", "Aviso", "Partidos"],
        [
            [LABELS[name], flag, count]
            for name, found in summary.flags.items()
            for flag, count in found.items()
        ],
    )


_RULE = (
    "Un modelo reemplaza al elegido sólo si su LogLoss es menor y el intervalo "
    "de la diferencia, partido a partido, excluye el cero."
)


def render(summary: Summary, result: Evaluation, content: Mapping[str, Any]) -> str:
    parts = [
        "# Modelos estadísticos de referencia (Sprint 05)",
        f"Modelo elegido por la regla de decisión: "
        f"**{LABELS[summary.decision.choice]}**.",
        "## Datos y protocolo",
        *_protocol(content),
        "## Comparación",
        "La comparación oficial usa las probabilidades sin calibrar.",
        comparison_table(summary),
        "![LogLoss](log_loss.png)",
        "## Regla de decisión",
        _RULE,
        _decision(summary),
        "## Por liga y equipos nuevos",
    ]
    for name in ORDER:
        parts += [f"### {LABELS[name]}", scores_table(summary, name)]
    parts += [
        "## Goles",
        goals_table(summary, GOAL_MODELS),
        "## Calibración",
        "![Curvas de calibración](calibration.png)",
    ]
    for name in ORDER:
        parts += [f"### {LABELS[name]}", reliability_table(summary, name)]
    parts.append("## Hiperparámetros y sensibilidad")
    parts.append(
        "Elegidos sólo con el LogLoss de los bloques de ajuste. M3 usa los de M2."
    )
    parts.append(_edge_note(result))
    for name in ORDER:
        parts += _grid(result, name)
    parts += [
        "## Avisos y fallbacks",
        flag_table(summary),
        fallback_table(result.fallbacks),
        "## Limitaciones",
        "\n".join(_LIMITATIONS),
    ]
    return "\n\n".join(parts) + "\n"


def _ablation(content: Mapping[str, Any]) -> str:
    def number(found: Mapping[str, Any] | None) -> str:
        return "referencia" if found is None else interval_text(Mean(**found))

    base = f"Diferencia con {len(content['features'])} features [IC 95 %]"
    return table(
        ["Modelo", "n", "LogLoss [IC 95 %]", base],
        [
            [
                LABELS[row["model"]],
                row["log_loss"]["n"],
                number(row["log_loss"]),
                number(row["difference"]),
            ]
            for row in content["ablation"]
        ],
    )


def render_boosting(
    summary: Summary, result: Evaluation, content: Mapping[str, Any]
) -> str:
    order = tuple(summary.official)
    parts = [
        "# Boosting frente a Elo (Sprint 06)",
        f"Modelo elegido por la regla de decisión: "
        f"**{LABELS[summary.decision.choice]}**.",
        "## Datos y protocolo",
        *_protocol(content),
        "## Comparación",
        "La comparación oficial usa las probabilidades sin calibrar. M0 es la "
        "referencia y el fallback; la regla compara M1, M5 y M6 en ese orden.",
        comparison_table(summary),
        "![LogLoss](log_loss.png)",
        "## Regla de decisión",
        _RULE,
        _decision(summary),
        "## Por liga y equipos nuevos",
    ]
    for name in order:
        parts += [f"### {LABELS[name]}", scores_table(summary, name)]
    parts += [
        "## Ablación",
        "Es sólo informativa: no interviene en la decisión. Cada candidato conserva "
        f"sus hiperparámetros con sólo Elo, {len(content['features'])} features "
        f"(la referencia) y las {len(content['ablation_features'])} activas. Una "
        "diferencia positiva es peor que la referencia.",
        _ablation(content),
        "## Calibración",
        "![Curvas de calibración](calibration.png)",
    ]
    for name in order:
        parts += [f"### {LABELS[name]}", reliability_table(summary, name)]
    parts += [
        "## Hiperparámetros y sensibilidad",
        "Elegidos sólo con el LogLoss de los bloques de ajuste.",
        _edge_note(result, order),
    ]
    if note := two_value_note(content["grids"]):
        parts.append(note)
    for name in order:
        parts += _grid(result, name)
    parts += [
        "## Avisos y fallbacks",
        flag_table(summary),
        fallback_table(result.fallbacks),
        "## Tiempos",
        "Los tiempos de ajuste por modelo están en [runtime.md](runtime.md), fuera "
        "del contenido con hash.",
        "## Limitaciones",
        "\n".join(_BOOSTING_LIMITATIONS),
    ]
    return "\n\n".join(parts) + "\n"


def render_runtime(seconds: Mapping[str, float], total: float) -> str:
    rows = [[LABELS[name], f"{spent:.1f}"] for name, spent in sorted(seconds.items())]
    return (
        "\n\n".join(
            (
                "# Tiempos de ejecución",
                "Segundos de ajuste sumados entre procesos; no incluyen la predicción.",
                table(["Modelo", "Segundos de ajuste"], rows),
                f"Tiempo total de la evaluación: {total:.1f} s.",
            )
        )
        + "\n"
    )


def boosting_card(
    name: str, summary: Summary, result: Evaluation, content: Mapping[str, Any]
) -> str:
    return model_card(name, summary, result, content, _BOOSTING_LIMITATIONS)


def model_card(
    name: str,
    summary: Summary,
    result: Evaluation,
    content: Mapping[str, Any],
    limitations: Sequence[str] = _LIMITATIONS,
) -> str:
    chosen = summary.decision.choice == name
    libraries = ", ".join(f"{k} {v}" for k, v in content["libraries"].items())
    git = content["git"]
    parts = [
        f"# Model card: {LABELS[name]}",
        DESCRIPTIONS[name],
        (
            "Estado: elegido por la regla de decisión."
            if chosen
            else "Estado: no elegido por la regla de decisión."
        ),
        "## Datos",
        f"Comparación en 2023/24, n = {len(summary.matches)} partidos de liga a 90 "
        f"minutos. Ajuste de hiperparámetros, n = {content['n']['tuning']}.",
        "## Métricas (sin calibrar)",
        scores_table(summary, name),
    ]
    if name in GOAL_MODELS:
        parts += ["## Goles", goals_table(summary, (name,))]
    if name in ("m4", "m5", "m6"):
        parts += ["## Features", ", ".join(content["features"])]
    parts += [
        "## Hiperparámetros",
        hyper_text(result.hyperparameters[name]),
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
        fallback_table(result.fallbacks, name),
        "## Limitaciones",
        "\n".join(limitations),
    ]
    return "\n\n".join(parts) + "\n"
