"""The frozen models measured once on the sealed season. Measures, never chooses.

`prepare` reads only open seasons. `run_final` records the opening and commits it
before anything of the sealed season is read.
"""

import json
import shutil
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

from threadpoolctl import threadpool_limits

from src.analytics.cohort import COHORT, Opening
from src.analytics.stats import REPLICATES, SEED, Mean
from src.application.model_registry import RegistryError
from src.application.ports import (
    PHASE,
    TARGET,
    ModelMetric,
    ModelRegistryPort,
    ModelVersion,
    OpeningLedgerPort,
)
from src.application.season_openings import (
    SeasonOpening,
    complete_opening,
    configurations,
    needs_repeat_reason,
    open_season,
)
from src.domain.feature_schema import FeatureSchema
from src.ml.baselines.contract import Data
from src.ml.boosting.models import BOOSTING
from src.ml.boosting.parallel import fitter
from src.ml.evaluation.walk import ORDER, Block, Evaluation, walk_frozen
from src.pipelines.manifest import (
    clear_manifest,
    library_versions,
    sha256,
    write_manifest,
)
from src.pipelines.models.artifacts import (
    NUMERIC_LIBRARIES,
    PREFIX,
    artifact_files,
    dataset_sha256,
    params_name,
    source_sha256,
)
from src.pipelines.models.bundle import ArtifactError, open_bundle
from src.pipelines.models.charts import LABELS, render_charts
from src.pipelines.models.final_report import (
    final_card,
    render_final,
    render_openings,
)
from src.pipelines.models.predict import serving_models
from src.pipelines.models.registry import check_version
from src.pipelines.models.summary import (
    Summary,
    metric_rows,
    paired_difference,
    summarise,
)
from src.pipelines.reporting.charts import season_name

_BASE = ORDER  # from the champion's evaluation
_BOOSTED = tuple(BOOSTING)
_SPLIT = "test"
_CODE = ("src/**/*.py",)  # everything that can move a number or a word
_LIBRARIES = (*NUMERIC_LIBRARIES, "xgboost", "lightgbm", "matplotlib")


@dataclass(frozen=True)
class Frozen:
    """Everything decided before the opening, checked against the open seasons."""

    champion: ModelVersion
    versions: Mapping[str, ModelVersion]  # by family
    data: Data  # open seasons only
    schema: FeatureSchema
    setup: dict[str, Any]
    setup_sha256: str
    code_revision: str

    @property
    def hyperparameters(self) -> dict[str, Mapping[str, float]]:
        return {name: v.hyperparameters for name, v in self.versions.items()}


@dataclass(frozen=True)
class Outcome:
    manifest: dict[str, Any]
    opening: SeasonOpening
    openings: int  # recorded so far, reruns included
    kept_metrics: list[str]  # versions whose stored test metrics differ
    retirement: str | None  # the command to run, if the champion must go


def select_versions(
    versions: Sequence[ModelVersion],
    champion: ModelVersion | None,
    chosen: Sequence[str] = (),
) -> dict[str, ModelVersion]:
    """M0 to M4 of the champion's evaluation, M5 and M6 of one on the same data."""
    if champion is None:
        raise RegistryError("No hay un campeón registrado: no hay qué congelar.")
    base = {
        v.family: v
        for v in versions
        if v.evaluation_sha256 == champion.evaluation_sha256 and v.family in _BASE
    }
    if set(base) != set(_BASE):
        raise RegistryError(
            "La evaluación del campeón no tiene registradas las versiones M0 a M4: "
            "registra evaluate completo y promueve una de sus versiones."
        )
    groups: dict[str, dict[str, ModelVersion]] = {}
    for v in versions:
        if v.family in _BOOSTED and (v.dataset_sha256, v.schema_sha256) == (
            champion.dataset_sha256,
            champion.schema_sha256,
        ):
            groups.setdefault(v.evaluation_sha256, {})[v.family] = v
    found = [
        group
        for group in groups.values()
        if set(group) == set(_BOOSTED)
        and set(chosen) <= {v.version_id for v in (*group.values(), *base.values())}
    ]
    known = {v.version_id for v in versions}
    if unknown := [i for i in chosen if i not in known]:
        raise RegistryError(f"Versiones desconocidas: {', '.join(unknown)}.")
    if not found:
        raise RegistryError(
            "Faltan M5 y M6 registradas de una misma evaluación con los datos y el "
            "esquema del campeón (o las de --version no lo son)."
        )
    if len(found) > 1:
        candidates = "; ".join(
            " y ".join(group[name].version_id for name in _BOOSTED) for group in found
        )
        raise RegistryError(
            f"Hay más de una evaluación posible para M5 y M6: {candidates}. Elige "
            "con --version ID."
        )
    selected = base | found[0]
    if any(
        v.fallback_hyperparameters != base["m0"].hyperparameters
        for v in selected.values()
    ):
        raise RegistryError("Las versiones no usan el mismo M0 como reemplazo.")
    return {name: selected[name] for name in (*_BASE, *_BOOSTED)}


def _reproduce(frozen: Frozen, root: Path, workers: int | None) -> None:
    """Refit the open blocks: the frozen setup must give the registered parameters."""
    result, blocks = _walk(frozen, None, workers)
    refitted = artifact_files(frozen.data, blocks, result)
    for name, version in frozen.versions.items():
        try:
            bundle = open_bundle(root, version)
            names = [params_name(m, b.key) for b in blocks for m in {name, "m0"}]
            same = not [n for n in names if json.loads(refitted[n]) != bundle.json(n)]
        except ArtifactError:
            # The files were verified before: the version has other blocks.
            same = False
        if not same:
            raise RegistryError(
                f"Reajustar {version.version_id} con el código y los datos actuales "
                "no reproduce sus parámetros registrados."
            )


def _walk(
    frozen: Frozen, opened: Data | None, workers: int | None
) -> tuple[Evaluation, list[Block]]:
    # Parallel BLAS may add in another order and change the last bits.
    with threadpool_limits(limits=1), fitter(workers, {}) as fit:
        return walk_frozen(
            frozen.data, opened, serving_models, frozen.hyperparameters, fit
        )


def prepare(
    registry: ModelRegistryPort,
    data: Data,
    schema: FeatureSchema,
    root: Path,
    *,
    git: Mapping[str, Any],
    pushed: bool,
    chosen: Sequence[str] = (),
    workers: int | None = None,
) -> Frozen:
    """Every precondition. Nothing of a sealed season is read."""
    if git["dirty"] is not False:
        raise RegistryError("Hay cambios sin commit: haz commit antes de abrir.")
    if not pushed:
        raise RegistryError(
            "El commit actual no está en la rama remota: súbelo antes de abrir."
        )
    champion = registry.champion(TARGET, PHASE)
    versions = select_versions(registry.versions(), champion, chosen)
    assert champion is not None
    for version in versions.values():
        try:
            check_version(version, data, schema, root)
        except RegistryError as error:
            raise RegistryError(f"{version.version_id}: {error}") from error
    setup = {
        "champion": champion.version_id,
        "versions": {
            name: {"version_id": v.version_id, "artifact_sha256": v.artifact_sha256}
            for name, v in versions.items()
        },
        "hyperparameters": {
            name: dict(v.hyperparameters) for name, v in versions.items()
        },
        "features": list(data.features),
        "active_features": list(data.active),
        "dataset_sha256": dataset_sha256(data),
        "schema_sha256": schema.source_sha256,
        "code_sha256": source_sha256(_CODE),
        "libraries": library_versions(_LIBRARIES),
    }
    frozen = Frozen(
        champion,
        versions,
        data,
        schema,
        setup,
        sha256(json.dumps(setup, sort_keys=True)),
        str(git["commit"]),
    )
    _reproduce(frozen, root, workers)
    return frozen


def retirement(champion: str, m0: str, difference: Mean, season: str) -> str | None:
    """The command that hands the title to M0, when the champion does not beat it."""
    if champion == m0 or (difference.high is not None and difference.high < 0):
        return None
    return (
        f"uv run python -m src.pipelines.models.cli promote --version {m0} "
        f'--reason "El campeón no mejora a M0 en {season_name(season)}" '
        "--against-rule"
    )


def _coverage(data: Data) -> dict[str, dict[str, float | None]]:
    found = {}
    for name in data.active:
        by_split = {}
        for split in ("train", "validation", _SPLIT):
            values = [
                m.features[name]
                for m in data.matches
                if m.split == split and m.outcome is not None
            ]
            present = sum(v is not None for v in values)
            by_split[split] = present / len(values) if values else None
        found[name] = by_split
    return found


def _counts(data: Data, blocks: Sequence[Block]) -> dict[str, Any]:
    labelled = {m.fixture_id for m in data.matches if m.outcome is not None}
    tests = [b for b in blocks if b.kind == _SPLIT]
    sizes = {b.key: sum(m.fixture_id in labelled for m in b.targets) for b in tests}
    total = sum(sizes.values())
    every = sum(m.split == _SPLIT for m in data.matches)
    return {
        "test": total,
        "unscored": every - total,
        "blocks": [{"block": key, "n": n} for key, n in sizes.items()],
    }


def _summaries(
    data: Data, result: Evaluation, names: Sequence[str]
) -> tuple[Summary, Summary]:
    # Nothing is decided here: the rule gets a single model to "compare".
    test, validation = (
        summarise(data.matches, result, names, names[:1], split=split)
        for split in (_SPLIT, "validation")
    )
    return test, validation


def _outputs(
    frozen: Frozen,
    opened: Data,
    workers: int | None,
    opening: SeasonOpening,
    history: Sequence[SeasonOpening],
) -> tuple[dict[str, Any], dict[str, bytes], dict[str, bytes]]:
    """(content, reports, artifacts): the same for the same data and setup."""
    result, blocks = _walk(frozen, opened, workers)
    names = tuple(frozen.versions)
    champion = frozen.champion.family
    with threadpool_limits(limits=1):
        test, validation = _summaries(opened, result, names)
    paired = {
        name: paired_difference(test.matches, result, name, "m1")
        for name in names
        if name != "m1"
    }
    against_m0 = paired_difference(test.matches, result, champion, "m0")
    content: dict[str, Any] = {
        "season": opening.season,
        "setup": frozen.setup,
        "setup_sha256": frozen.setup_sha256,
        "feature_version": frozen.schema.version,
        "schema_sha256": frozen.schema.source_sha256,
        "dataset_sha256": dataset_sha256(opened),
        "features": list(opened.features),
        "libraries": frozen.setup["libraries"],
        "seeds": {"bootstrap": SEED, "replicates": REPLICATES},
        "n": _counts(opened, blocks),
        "metrics": metric_rows(test),
        "paired_with_m1": {name: asdict(found) for name, found in paired.items()},
        "champion_minus_m0": asdict(against_m0),
        "retirement_command": retirement(
            frozen.champion.version_id,
            frozen.versions["m0"].version_id,
            against_m0,
            opening.season,
        ),
        "coverage": _coverage(opened),
        "fallbacks": result.fallbacks,
    }
    seen = configurations(history, opening)
    reports = {
        "report.md": render_final(
            test, validation, result, content, seen, champion
        ).encode("utf-8"),
        **render_charts(test),
        **{
            f"model_card_{name}.md": final_card(
                name, test, validation, result, content, champion
            ).encode("utf-8")
            for name in names
        },
    }
    stored = artifact_files(opened, blocks, result)
    content["outputs"] = {
        **{name: sha256(value) for name, value in reports.items()},
        **{PREFIX + name: sha256(value) for name, value in stored.items()},
    }
    # As a reader of the manifest will see it: tuples become lists.
    return json.loads(json.dumps(content, allow_nan=False)), reports, stored


def _partial(folder: Path, opening: SeasonOpening) -> Path:
    # One per opening: a later run must not delete a recorded result.
    return folder.with_name(f"{folder.name}.partial-{opening.opening_id}")


def _check_writable(folder: Path) -> None:
    """Try what the run will do at the end: here, and beside it in a new folder."""
    beside = folder.parent / f"{folder.name}.partial-check"
    probe = ".write-check"
    try:
        for target in (folder, beside):
            target.mkdir(parents=True, exist_ok=True)
            (target / probe).write_bytes(b"")
            (target / probe).unlink()
        beside.rmdir()
    except OSError as error:
        raise RegistryError(
            f"No se puede escribir en {folder} o a su lado: no se abrió la temporada."
        ) from error


def _stage(partial: Path, files: Mapping[str, bytes]) -> None:
    shutil.rmtree(partial, ignore_errors=True)
    for name, value in files.items():
        (partial / name).parent.mkdir(parents=True, exist_ok=True)
        (partial / name).write_bytes(value)


def _publish(
    opening: SeasonOpening, out: Path, artifacts: Path, names: Sequence[Sequence[str]]
) -> None:
    """Copy, manifest last. The partial folders stay whole until all is there."""
    clear_manifest(out)
    for folder, found in zip((artifacts, out), names, strict=True):
        for name in found:
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(_partial(folder, opening) / name, folder / name)
    shutil.copyfile(_partial(out, opening) / "manifest.json", out / "manifest.json")
    for folder in (artifacts, out):
        shutil.rmtree(_partial(folder, opening), ignore_errors=True)


def run_final(
    frozen: Frozen,
    ledger: OpeningLedgerPort,
    registry: ModelRegistryPort,
    load_opened: Callable[[Opening], Data],
    out: Path,
    artifacts: Path,
    *,
    season: str,
    reason: str,
    repeat_reason: str | None = None,
    workers: int | None = None,
    on_opened: Callable[[SeasonOpening], None] = lambda opening: None,
) -> Outcome:
    if season not in COHORT.sealed_seasons:
        raise RegistryError(f"Sólo se puede abrir: {', '.join(COHORT.sealed_seasons)}.")
    out, artifacts = out.resolve(), artifacts.resolve()  # "." has no name
    if out == artifacts:
        raise RegistryError("--out y --artifacts deben ser carpetas distintas.")
    # A folder that cannot be written must not cost an opening.
    for folder in (out, artifacts):
        _check_writable(folder)
    opening = open_season(
        ledger,
        SeasonOpening(
            season,
            reason,
            frozen.code_revision,
            frozen.setup_sha256,
            frozen.champion.version_id,
            repeat_reason,
        ),
    )
    on_opened(opening)
    opened = load_opened(Opening(season))
    if tuple(m for m in opened.matches if m.season != season) != frozen.data.matches:
        raise RegistryError(
            "Los partidos de las temporadas abiertas cambiaron al incluir la nueva: "
            "no se publica."
        )
    # The lists of the open seasons, whatever the opened one covers.
    opened = replace(opened, features=frozen.data.features, active=frozen.data.active)
    content, reports, stored = _outputs(
        frozen, opened, workers, opening, ledger.history(season)
    )
    # All on disk before the ledger calls it finished.
    _stage(_partial(artifacts, opening), stored)
    _stage(_partial(out, opening), reports)
    manifest = write_manifest(_partial(out, opening), content)
    try:
        complete_opening(ledger, opening, manifest["content_sha256"])
    except RegistryError:
        for folder in (artifacts, out):
            shutil.rmtree(_partial(folder, opening), ignore_errors=True)
        raise
    _publish(opening, out, artifacts, (tuple(stored), tuple(reports)))
    history = ledger.history(season)
    (out / "openings.md").write_text(
        render_openings(history), encoding="utf-8", newline="\n"
    )
    metrics = {
        version.version_id: [
            ModelMetric(_SPLIT, **{k: v for k, v in row.items() if k != "model"})
            for row in content["metrics"]
            if row["model"] == name
        ]
        for name, version in frozen.versions.items()
    }
    try:
        kept = registry.add_metrics(metrics)
    except Exception as error:
        raise RegistryError(
            f"La evaluación terminó y está publicada en {out}, pero no se guardaron "
            "sus métricas de test. Repite el mismo comando: con los mismos datos da "
            "el mismo resultado y sólo añade otra apertura al registro."
        ) from error
    return Outcome(manifest, opening, len(history), kept, content["retirement_command"])


def rehearsal(frozen: Frozen, history: Sequence[SeasonOpening]) -> str:
    """What a real run would evaluate. Nothing of the sealed season is in it."""
    needs = needs_repeat_reason(history, frozen.setup_sha256)
    (season,) = COHORT.sealed_seasons
    name = season_name(season)
    lines = [
        f"Ensayo: no se leyó nada de {name} ni se registró una apertura.",
        f"Campeón: {frozen.champion.version_id}.",
        f"Se evaluarían, con bloques mensuales de {name}:",
        *(
            f"  {LABELS[name]}: {v.version_id}, "
            + ", ".join(f"{k}={value:g}" for k, value in v.hyperparameters.items())
            for name, v in frozen.versions.items()
        ),
        f"Features de M4 a M6: {len(frozen.data.features)}.",
        f"Configuración congelada: {frozen.setup_sha256}.",
        f"Aperturas registradas: {len(history)}."
        + (" Ésta exigiría --repeat-reason." if needs else ""),
        f"Sin comprobar, porque exige leerla: que gold esté al día para {name}. "
        "Ejecuta antes python -m src.pipelines.transformation.cli metrics.",
        f"Para abrir: models final --open-season {season} --reason TEXTO.",
    ]
    return "\n".join(lines)
