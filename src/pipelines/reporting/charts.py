"""PNG charts. Same data, same bytes: default style and fixed metadata."""

from collections.abc import Sequence
from io import BytesIO
from math import nan

from matplotlib import style
from matplotlib.figure import Figure

from src.analytics.cohort import COHORT, Group
from src.analytics.eda import MatchResult, Summary, summarise
from src.analytics.stats import MIN_DATES, Mean, Rate, goal_frequencies

# Colourblind-safe categorical slots, in a fixed order.
_COLOURS = ("#257de0", "#f47230", "#00b894")
_MARKERS = "os^"  # one per colour
_INK = "#191919"
_MONTHS = (7, 8, 9, 10, 11, 12, 1, 2, 3, 4, 5, 6)  # European season order
_MONTH_NAMES = "ene feb mar abr may jun jul ago sep oct nov dic".split()


def season_name(label: str) -> str:
    return f"{label}/{(int(label) + 1) % 100:02d}"


def png(figure: Figure) -> bytes:
    buffer = BytesIO()
    figure.savefig(buffer, format="png", dpi=110, metadata={"Software": "fip"})
    return buffer.getvalue()


def new_figure(columns: int = 1, width: float = 10) -> tuple[Figure, list]:
    figure = Figure(figsize=(width, 5), layout="constrained")
    axes = figure.subplots(1, columns, sharey=True, squeeze=False)[0]
    for axis in axes:
        axis.spines[["top", "right"]].set_visible(False)
        axis.grid(axis="y", color="#e5e5e5")
        axis.set_axisbelow(True)
    return figure, list(axes)


def _legend(figure: Figure, axis) -> None:
    """Outside the axes, where it cannot hide an interval."""
    handles, names = axis.get_legend_handles_labels()
    figure.legend(
        handles, names, loc="outside upper center", ncols=len(names), frameon=False
    )


def _spread(found: Mean | Rate) -> tuple[float, float]:
    """Distance from the value down and up to its interval."""
    if found.value is None or found.low is None or found.high is None:
        return nan, nan
    return max(0.0, found.value - found.low), max(0.0, found.high - found.value)


def _bars(axis, series: Sequence[tuple[str, Sequence[Mean | Rate]]], scale=1.0):
    width = 0.8 / len(series)
    for index, (name, values) in enumerate(series):
        x = [i + (index - (len(series) - 1) / 2) * width for i in range(len(values))]
        height = [nan if v.value is None else v.value * scale for v in values]
        below, above = zip(*(_spread(v) for v in values), strict=True)
        axis.bar(
            x,
            height,
            width * 0.92,
            yerr=([b * scale for b in below], [a * scale for a in above]),
            label=name,
            color=_COLOURS[index],
            ecolor=_INK,
            capsize=2,
        )


def _by_league(matches: Sequence[MatchResult], season: str) -> list[Summary]:
    return [
        summarise(
            [
                m
                for m in matches
                if m.league == league.external_id and m.season == season
            ]
        )
        for league in COHORT.competitions
        if not league.cup
    ]


def _league_names() -> list[str]:
    return [c.name for c in COHORT.competitions if not c.cup]


def _goals(main: Sequence[MatchResult]) -> Figure:
    figure, [axis] = new_figure()
    series = []
    counts = []
    for season in COHORT.open_seasons:
        found = _by_league(main, season)
        series.append((season_name(season), [s.goals for s in found]))
        counts.append([s.matches for s in found])
    _bars(axis, series)
    labels = [
        f"{name}\nn={' / '.join(str(season[i]) for season in counts)}"
        for i, name in enumerate(_league_names())
    ]
    axis.set_xticks(range(len(labels)), labels)
    seasons = " / ".join(map(season_name, COHORT.open_seasons))
    axis.set_xlabel(f"Competición (n = partidos en {seasons})")
    axis.set_ylabel("Goles por partido (90 min)")
    axis.set_title("Goles por partido, temporada regular (IC 95 %)")
    _legend(figure, axis)
    return figure


def _outcomes(main: Sequence[MatchResult]) -> Figure:
    figure, axes = new_figure(len(COHORT.open_seasons), 14)
    for axis, season in zip(axes, COHORT.open_seasons, strict=True):
        found = _by_league(main, season)
        _bars(
            axis,
            [
                ("Local", [s.home for s in found]),
                ("Empate", [s.draw for s in found]),
                ("Visitante", [s.away for s in found]),
            ],
            scale=100,
        )
        labels = [
            f"{name}\nn={s.matches}"
            for name, s in zip(_league_names(), found, strict=True)
        ]
        axis.set_xticks(range(len(labels)), labels, fontsize=8)
        axis.set_xlabel("Competición (n = partidos)")
        axis.set_title(f"Resultado a 90 min, {season_name(season)} (IC 95 %)")
    axes[0].set_ylabel("Partidos (%)")
    _legend(figure, axes[0])
    return figure


def _distribution(main: Sequence[MatchResult]) -> Figure:
    figure, axes = new_figure(2)
    sides = (
        ("local", [m.home_goals for m in main]),
        ("visitante", [m.away_goals for m in main]),
    )
    for axis, (side, goals) in zip(axes, sides, strict=True):
        found = goal_frequencies(goals)
        x = range(len(found))
        axis.bar(
            x,
            [f.observed_share * 100 for f in found],
            color=_COLOURS[0],
            label="Observado",
        )
        axis.plot(
            x,
            [f.poisson_share * 100 for f in found],
            color=_COLOURS[1],
            marker="o",
            markersize=8,
            linewidth=2,
            label="Poisson (misma media)",
        )
        axis.set_xticks(x, [f.goals for f in found])
        axis.set_xlabel(f"Goles del equipo {side} en 90 min")
        axis.set_title(f"Equipo {side}, n={len(goals)} partidos")
    axes[0].set_ylabel("Partidos (%)")
    _legend(figure, axes[0])
    return figure


def _monthly(main: Sequence[MatchResult]) -> Figure:
    figure, [axis] = new_figure()
    # A point needs enough dates; a single match would look like a trend.
    dates = {(m.season, m.day) for m in main}
    months = [
        month
        for month in _MONTHS
        if any(
            sum(s == season and day.month == month for s, day in dates) >= MIN_DATES
            for season in COHORT.open_seasons
        )
    ]
    counts = []
    for index, season in enumerate(COHORT.open_seasons):
        found = [
            summarise([m for m in main if m.season == season and m.day.month == month])
            for month in months
        ]
        counts.append([s.matches for s in found])
        values = [
            nan if s.goals.low is None or s.goals.value is None else s.goals.value
            for s in found
        ]
        axis.plot(
            range(len(months)),
            values,
            color=_COLOURS[index],
            marker=_MARKERS[index],
            markersize=8,
            linewidth=2,
            label=season_name(season),
        )
        for x, (value, summary) in enumerate(zip(values, found, strict=True)):
            goals = summary.goals
            if goals.low is not None:
                axis.vlines(x, goals.low, goals.high, color=_COLOURS[index], alpha=0.5)
    labels = [
        f"{_MONTH_NAMES[month - 1]}\nn={'/'.join(str(c[i]) for c in counts)}"
        for i, month in enumerate(months)
    ]
    axis.set_xticks(range(len(months)), labels, fontsize=8)
    seasons = " / ".join(map(season_name, COHORT.open_seasons))
    axis.set_xlabel(f"Mes en UTC (n = partidos en {seasons})")
    axis.set_ylabel("Goles por partido (90 min)")
    axis.set_title(
        "Goles por partido por mes, cinco ligas "
        f"(IC 95 %; se omiten meses con menos de {MIN_DATES} fechas)"
    )
    _legend(figure, axis)
    return figure


def render_charts(matches: Sequence[MatchResult]) -> dict[str, bytes]:
    main = [m for m in matches if m.group is Group.MAIN]
    with style.context("default"):
        return {
            name: png(draw(main))
            for name, draw in (
                ("goals_per_match.png", _goals),
                ("outcome_shares.png", _outcomes),
                ("goal_distribution.png", _distribution),
                ("goals_by_month.png", _monthly),
            )
        }
