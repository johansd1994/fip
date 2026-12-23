"""The Spanish report: aggregate tables only, no provider rows or names of teams."""

from collections.abc import Mapping, Sequence
from statistics import median
from typing import Any

from src.analytics.cohort import COHORT, Group, Role
from src.analytics.eda import MatchResult, summarise
from src.analytics.stats import (
    MIN_DATES,
    Mean,
    Rate,
    dispersion,
    goal_frequencies,
)
from src.pipelines.reporting.charts import season_name

_GROUPS = {
    Group.MAIN: "Liga regular",
    Group.RELEGATION: "Descenso/desempate",
    Group.CUPS: "Copa europea",
    Group.OTHER: "Otro (fuera de cohorte)",
}
_ROLES = {
    Role.TRAIN: "Entrenamiento",
    Role.VALIDATION: "Validación",
    Role.TEST: "Test (sellada)",
}
_QUALITY = {
    "duplicate_external_ids": "Partidos con más de un ID del proveedor",
    "duplicate_matches": "Mismo local, visitante y día repetidos en una temporada",
    "without_revision": "Partidos sin revisión vigente",
    "finished_without_score": "Finalizados sin marcador a 90 minutos",
    "gold_out_of_date": "Filas gold que difieren de silver",
    "open_quarantine": "Filas en cuarentena sin resolver",
    "open_mapping_reviews": "Revisiones de mapeo abiertas",
}
_COVERAGE = (
    ("fixtures", "Partidos"),
    ("first_day", "Desde"),
    ("last_day", "Hasta"),
    ("score_missing", "Sin marcador"),
    ("venue_missing", "Sin estadio"),
    ("gold", "Con métricas"),
    ("shots", "Con tiros"),
    ("xg", "Con xG"),
    ("statistics", "Estadísticas"),
    ("lineups", "Alineaciones"),
    ("events", "Eventos"),
    ("players", "Jugadores"),
    ("injuries", "Lesiones"),
)


def _table(header: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    if not rows:
        return "Sin datos."
    lines = [header, ["---"] * len(header), *rows]
    return "\n".join("| " + " | ".join(map(str, line)) + " |" for line in lines)


def _mean(found: Mean) -> str:
    if found.value is None:
        return "s/d"
    text = f"{found.value:.2f}"
    if found.low is not None:
        text += f" [{found.low:.2f}; {found.high:.2f}]"
    return text


def _share(found: Rate) -> str:
    if found.value is None:
        return "s/d"
    return (
        f"{found.value:.1%} ({found.numerator}/{found.denominator}) "
        f"[{found.low:.1%}; {found.high:.1%}]"
    )


def _position(league: str) -> int:
    ids = [c.external_id for c in COHORT.competitions]
    return ids.index(league) if league in ids else len(ids)


def _name(league: str) -> str:
    names = {c.external_id: c.name for c in COHORT.competitions}
    return names.get(league, f"Liga {league}")


def _grouped(rows: Sequence[Mapping]) -> dict[tuple, list[Mapping]]:
    """By league, season and cohort group, in the cohort order."""
    found: dict[tuple, list[Mapping]] = {}
    for row in rows:
        group = COHORT.group(row["league"], row["stage"])
        found.setdefault((row["league"], row["season"], group), []).append(row)
    order = list(Group)
    return {
        key: found[key]
        for key in sorted(
            found, key=lambda k: (_position(k[0]), k[0], k[1], order.index(k[2]))
        )
    }


def _key(league: str, season: str, group: Group) -> list[str]:
    return [_name(league), season_name(season), _GROUPS[group]]


_KEY = ["Competición", "Temporada", "Grupo"]


def _coverage(rows: Sequence[Mapping]) -> str:
    def value(found: list[Mapping], column: str) -> Any:
        values = [row[column] for row in found]
        if column == "first_day":
            return min((v for v in values if v), default="s/d")
        if column == "last_day":
            return max((v for v in values if v), default="s/d")
        return sum(values)

    return _table(
        [*_KEY, *(title for _, title in _COVERAGE)],
        [
            [*_key(*key), *(value(found, column) for column, _ in _COVERAGE)]
            for key, found in _grouped(rows).items()
        ],
    )


def _statuses(rows: Sequence[Mapping]) -> str:
    statuses = sorted({row["status"] or "s/d" for row in rows})
    table = []
    for key, found in _grouped(rows).items():
        counts = dict.fromkeys(statuses, 0)
        for row in found:
            counts[row["status"] or "s/d"] += row["fixtures"]
        table.append([*_key(*key), *counts.values()])
    return _table([*_KEY, *statuses], table)


def _team_samples(rows: Sequence[Mapping]) -> str:
    table = []
    for key, found in _grouped(rows).items():
        teams: dict[int, int] = {}
        for row in found:
            teams[row["team_id"]] = teams.get(row["team_id"], 0) + row["matches"]
        counts = sorted(teams.values())
        table.append(
            [*_key(*key), len(counts), counts[0], f"{median(counts):g}", counts[-1]]
        )
    return _table([*_KEY, "Equipos", "Mínimo", "Mediana", "Máximo"], table)


def _results(matches: Sequence[MatchResult]) -> str:
    main = [m for m in matches if m.group is Group.MAIN]
    leagues = [c.external_id for c in COHORT.competitions if not c.cup]
    outcome, advantage = [], []
    for league in [*leagues, None]:
        for season in COHORT.open_seasons:
            found = summarise(
                [m for m in main if m.season == season and league in (None, m.league)]
            )
            if not found.matches:
                continue
            key = [_name(league) if league else "Cinco ligas", season_name(season)]
            outcome.append(
                [
                    *key,
                    found.matches,
                    _mean(found.goals),
                    _share(found.home),
                    _share(found.draw),
                    _share(found.away),
                ]
            )
            advantage.append(
                [
                    *key,
                    found.matches,
                    _mean(found.goal_difference),
                    _mean(found.home_points),
                    _mean(found.away_points),
                ]
            )
    apart = []
    for group in (Group.RELEGATION, Group.CUPS):
        for season in COHORT.open_seasons:
            found = summarise(
                [m for m in matches if m.group is group and m.season == season]
            )
            if found.matches:
                apart.append(
                    [
                        _GROUPS[group],
                        season_name(season),
                        found.matches,
                        _mean(found.goals),
                        _share(found.home),
                        _share(found.draw),
                        _share(found.away),
                    ]
                )
    shares = ["Local gana", "Empate", "Visitante gana"]
    head = ["Temporada", "n", "Goles por partido (90 min)", *shares]
    parts = [
        "### Cohorte principal",
        "Media e intervalo del 95 % por remuestreo de fechas, omitido con menos de "
        f"{MIN_DATES} fechas; proporciones con intervalo de Wilson del 95 % "
        "(aciertos/total), que supone partidos independientes.",
        _table(["Competición", *head], outcome),
        "### Ventaja de local",
        _table(
            [
                "Competición",
                "Temporada",
                "n",
                "Diferencia de goles local - visitante (goles por partido)",
                "Puntos por partido del local",
                "Puntos por partido del visitante",
            ],
            advantage,
        ),
        "### Descenso y copas (aparte)",
        "Hay eliminatorias, sedes neutrales y equipos con muy pocos partidos.",
        _table(["Grupo", *head], apart),
        "### Distribución de goles frente a Poisson",
        "Sólo descripción: no es un ajuste ni una validación de modelo.",
    ]
    for side, goals in (
        ("local", [m.home_goals for m in main]),
        ("visitante", [m.away_goals for m in main]),
    ):
        spread = dispersion(goals)
        parts.append(
            f"Equipo {side}: n = {len(goals)}; dispersión (varianza/media) = "
            f"{'s/d' if spread is None else f'{spread:.2f}'}."
        )
        parts.append(
            _table(
                ["Goles", "Partidos", "Observado", "Poisson"],
                [
                    [
                        f.goals,
                        f.observed,
                        f"{f.observed_share:.1%}",
                        f"{f.poisson_share:.1%}",
                    ]
                    for f in goal_frequencies(goals)
                ],
            )
        )
    months = []
    for month in sorted({f"{m.day:%Y-%m}" for m in main}):
        found = summarise([m for m in main if f"{m.day:%Y-%m}" == month])
        months.append([month, found.matches, _mean(found.goals), _share(found.home)])
    parts += [
        "### Evolución por mes (cinco ligas, UTC)",
        _table(["Mes", "n", "Goles por partido (90 min)", "Local gana"], months),
    ]
    return "\n\n".join(parts)


def render(
    data: Mapping[str, Any], matches: Sequence[MatchResult], charts: Sequence[str]
) -> str:
    [observed] = data["observed"]
    [quality] = data["quality"]
    covered = {
        column: sum(row[column] for row in data["coverage"])
        for column in ("fixtures", "shots", "xg")
    }
    sealed = ", ".join(map(season_name, COHORT.sealed_seasons))
    unsealed = " y ".join(map(season_name, COHORT.open_seasons))
    parts = [
        "# Análisis exploratorio de datos (Sprint 03)",
        "## Fuente y cohorte",
        f"Fuente: API-Football (plan gratuito). Observación de los datos vigentes: "
        f"{observed['first_day'] or 's/d'} a {observed['last_day'] or 's/d'} (UTC). "
        "Reporte de agregados derivados; los datos originales no se redistribuyen.",
        _table(
            ["Temporada", "Uso"],
            [[season_name(s.label), _ROLES[s.role]] for s in COHORT.seasons],
        ),
        "La cohorte principal es la temporada regular de las cinco ligas; descenso "
        "y copas europeas se analizan aparte. El resultado es el de los 90 minutos. "
        f"La temporada {sealed} está sellada: de ella sólo se informan conteos, "
        "fechas, estados y datos faltantes.",
        "## Cobertura y datos faltantes",
        "Unidad: partidos. «Con tiros» y «Con xG» exigen el dato de ambos equipos. "
        "Un dato ausente es desconocido, no cero.",
        _coverage(data["coverage"]),
        "## Duplicados y calidad",
        _table(["Control", "Casos"], [[t, quality[k]] for k, t in _QUALITY.items()]),
        "## Estados de partido",
        "FT: 90 minutos; AET: prórroga; PEN: penaltis.",
        _statuses(data["statuses"]),
        "## Muestra por equipo y temporada",
        "Partidos programados por equipo.",
        _team_samples(data["team_matches"]),
        f"## Resultados (sólo {unsealed})",
        _results(matches),
        "## Gráficas",
        "\n\n".join(f"![{name}]({name})" for name in charts),
        "## Limitaciones",
        "\n".join(
            (
                f"- Tiros de ambos equipos en {covered['shots']} de "
                f"{covered['fixtures']} partidos y xG en {covered['xg']}: este "
                "reporte no estima su distribución.",
                "- Las lesiones no tienen fecha de publicación: no sirven como "
                "variable prepartido.",
                "- Los agregados de 2024/25 (goles y proporción de local, empate y "
                "visitante) se vieron una vez antes de sellar la temporada: el test "
                "ya no es completamente ciego.",
                "- Las competiciones tienen formatos y tamaños distintos: los "
                "conteos no se comparan entre temporadas sin normalizar.",
                "- No se compara con StatsBomb hasta disponer del mapeo (Sprint 10).",
            )
        ),
    ]
    return "\n\n".join(parts) + "\n"
