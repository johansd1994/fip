"""M5 and M6 against M1, with the S05 protocol, plus the informational ablation."""

from dataclasses import dataclass

from src.ml.baselines.contract import Data, Model
from src.ml.baselines.elo import EloModel
from src.ml.baselines.frequencies import Frequencies
from src.ml.boosting.models import GRID, LightGBM, XGBoost
from src.ml.boosting.parallel import fitter
from src.ml.evaluation.walk import DEFAULT_GRIDS, Evaluation, Hyper, Plan, walk_forward

PLAN = ("m1", "m5", "m6")  # the decision order; M0 is the fallback and reference
ORDER = ("m0", *PLAN)
# Informational: the chosen hyperparameters with other feature sets.
ABLATION = ("m5_elo", "m5_all", "m6_elo", "m6_all")


@dataclass(frozen=True)
class BoostingGrids:
    frequencies: tuple[Hyper, ...] = DEFAULT_GRIDS.frequencies
    elo: tuple[Hyper, ...] = DEFAULT_GRIDS.elo
    xgboost: tuple[Hyper, ...] = GRID
    lightgbm: tuple[Hyper, ...] = GRID


DEFAULT_BOOSTING_GRIDS = BoostingGrids()


def boosting_models(data: Data) -> dict[str, Model]:
    found: dict[str, Model] = {"m0": Frequencies(), "m1": EloModel(data)}
    for name, kind in (("m5", XGBoost), ("m6", LightGBM)):
        found[name] = kind(data.features)
        found[f"{name}_elo"] = kind(("elo_diff",))
        found[f"{name}_all"] = kind(data.active)
    return found


def evaluate_boosting(
    data: Data,
    grids: BoostingGrids = DEFAULT_BOOSTING_GRIDS,
    *,
    workers: int | None = None,
    seconds: dict[str, float] | None = None,
) -> Evaluation:
    plan: Plan = (
        ("m0", grids.frequencies),
        ("m1", grids.elo),
        ("m5", grids.xgboost),
        ("m6", grids.lightgbm),
        *((name, name.split("_")[0]) for name in ABLATION),
    )
    with fitter(workers, {} if seconds is None else seconds) as fit:
        return walk_forward(data, boosting_models(data), plan, fit)
