"""PNG charts of the comparison. Same data, same bytes."""

from matplotlib import style

from src.ml.baselines.contract import OUTCOMES
from src.pipelines.models.summary import ALL, Summary
from src.pipelines.reporting.charts import new_figure, png

# Validated categorical slots; the markers keep them apart without colour.
_COLOURS = (
    "#257de0",
    "#f47230",
    "#00b894",
    "#f2a600",
    "#ee7fac",
    "#7a5af8",
    "#5f6b7a",
)
_MARKERS = "os^DvPX"
_PER_ROW = 5  # models that fit side by side
_INK = "#191919"
_REFERENCE = "#999999"
_MIN_BIN = 10  # a point from a handful of matches reads as a trend
LABELS = {
    "m0": "M0 Frecuencias",
    "m1": "M1 Elo",
    "m2": "M2 Poisson",
    "m3": "M3 Dixon-Coles",
    "m4": "M4 Logística",
    "m5": "M5 XGBoost",
    "m6": "M6 LightGBM",
    "m5_elo": "M5 XGBoost, sólo Elo",
    "m5_all": "M5 XGBoost, todas las activas",
    "m6_elo": "M6 LightGBM, sólo Elo",
    "m6_all": "M6 LightGBM, todas las activas",
}
OUTCOME_NAMES = {"H": "Local", "D": "Empate", "A": "Visitante"}


def _log_loss(summary: Summary) -> bytes:
    """One series: a dot and its interval per model, no legend."""
    figure, [axis] = new_figure()
    order = tuple(summary.official)
    for x, name in enumerate(order):
        found = summary.official[name][ALL].log_loss
        assert found.value is not None
        if found.low is not None and found.high is not None:
            axis.vlines(x, found.low, found.high, color=_COLOURS[0], linewidth=2)
        axis.plot(x, found.value, "o", color=_COLOURS[0], markersize=9)
        axis.annotate(
            f"{found.value:.4f}",
            (x, found.value),
            xytext=(10, -3),
            textcoords="offset points",
            color=_INK,
            fontsize=9,
        )
    labels = [LABELS[name] for name in order]
    if len(order) > _PER_ROW:
        labels = [label.replace(" ", "\n", 1) for label in labels]
    axis.set_xticks(range(len(order)), labels)
    axis.set_xlim(-0.5, len(order) - 0.3)
    axis.set_ylabel("LogLoss (menor es mejor)")
    axis.set_title(f"LogLoss sin calibrar, IC 95 % (n={len(summary.matches)})")
    return png(figure)


def _calibration(summary: Summary) -> bytes:
    figure, axes = new_figure(len(OUTCOMES), 14)
    order = tuple(summary.official)
    n = len(order)  # strict: a model without its own style is an error
    styles = list(zip(order, _COLOURS[:n], _MARKERS[:n], strict=True))
    for axis, outcome in zip(axes, OUTCOMES, strict=True):
        axis.plot((0, 1), (0, 1), color=_REFERENCE, linewidth=1, linestyle="--")
        for name, colour, marker in styles:
            bins = [b for b in summary.reliability[name][outcome] if b.n >= _MIN_BIN]
            axis.plot(
                [b.predicted for b in bins],
                [b.observed for b in bins],
                color=colour,
                marker=marker,
                markersize=8,
                linewidth=2,
                label=LABELS[name],
            )
        axis.set_title(OUTCOME_NAMES[outcome])
        axis.set_xlabel("Probabilidad predicha")
        axis.set_xlim(0, 1)
        axis.set_ylim(0, 1)
    axes[0].set_ylabel("Frecuencia observada")
    handles, names = axes[0].get_legend_handles_labels()
    figure.legend(
        handles,
        names,
        loc="outside upper center",
        ncols=len(names) if len(names) <= _PER_ROW else 4,
        frameon=False,
    )
    figure.supxlabel(
        f"Se omiten los tramos con menos de {_MIN_BIN} partidos; "
        "el reporte los lista todos con su n.",
        fontsize=9,
        color=_INK,
    )
    return png(figure)


def render_charts(summary: Summary) -> dict[str, bytes]:
    with style.context("default"):
        return {
            "log_loss.png": _log_loss(summary),
            "calibration.png": _calibration(summary),
        }
