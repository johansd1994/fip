"""Write the EDA report, its charts and the manifest that identifies them."""

from pathlib import Path
from typing import Any

from sqlalchemy import Engine

from src.adapters.db.eda_queries import QUERIES, fetch, open_results, read_only
from src.adapters.db.gold_store import SOURCE_SQL
from src.analytics.cohort import COHORT, METRIC_VERSION, Group
from src.analytics.stats import REPLICATES, SEED
from src.pipelines.manifest import clear_manifest, git_state, sha256, write_manifest
from src.pipelines.reporting.charts import render_charts
from src.pipelines.reporting.markdown import render


def _counts(data: dict, open_count: int) -> dict[str, int]:
    groups = dict.fromkeys((group.value for group in Group), 0)
    for row in data["coverage"]:
        groups[COHORT.group(row["league"], row["stage"]).value] += row["fixtures"]
    return {
        "fixtures": sum(groups.values()),
        **groups,
        "with_metrics": sum(row["gold"] for row in data["coverage"]),
        "open_results": open_count,
    }


def write_report(engine: Engine, out: Path) -> dict[str, Any]:
    """Everything in manifest["content"] depends only on code and data."""
    with read_only(engine) as connection:
        data = {name: fetch(connection, name) for name in QUERIES if name != "results"}
        matches = open_results(connection)
    charts = render_charts(matches)
    report = render(data, matches, list(charts))
    outputs = {"report.md": report.encode("utf-8"), **charts}
    out.mkdir(parents=True, exist_ok=True)
    clear_manifest(out)
    for name, data_bytes in outputs.items():
        (out / name).write_bytes(data_bytes)

    payloads = [row["sha256"] for row in data["payloads"]]
    [observed] = data["observed"]
    [quality] = data["quality"]
    content = {
        "git": git_state(),
        "metric_version": METRIC_VERSION,
        "seed": SEED,
        "bootstrap_replicates": REPLICATES,
        "cohort": {
            "provider": COHORT.provider,
            "competitions": {
                c.external_id: {"name": c.name, "cup": c.cup}
                for c in COHORT.competitions
            },
            "seasons": {s.label: s.role.value for s in COHORT.seasons},
            "sealed_seasons": list(COHORT.sealed_seasons),
            "main": "regular_season of the leagues",
            "apart": ["relegation of the leagues", "every stage of the cups"],
        },
        "sql": {
            name: sha256(sql)
            for name, sql in {**QUERIES, "gold_source": SOURCE_SQL}.items()
        },
        "source": {
            "provider": "API-Football",
            "payloads": len(payloads),
            "payloads_sha256": sha256("\n".join(payloads)),
            "observed_from": str(observed["first_day"]),
            "observed_to": str(observed["last_day"]),
        },
        "counts": _counts(data, len(matches)),
        "quality": dict(quality),
        "outputs": {name: sha256(value) for name, value in outputs.items()},
    }
    return write_manifest(out, content)
