"""Write the EDA report, its charts and the manifest that identifies them."""

import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import Engine

from src.adapters.db.eda_queries import QUERIES, fetch, open_results, read_only
from src.adapters.db.gold_store import SOURCE_SQL
from src.analytics.cohort import COHORT, METRIC_VERSION, Group
from src.analytics.stats import REPLICATES, SEED
from src.config.settings import ROOT
from src.pipelines.reporting.charts import render_charts
from src.pipelines.reporting.markdown import render


def _sha(data: str | bytes) -> str:
    data = data.encode() if isinstance(data, str) else data
    return hashlib.sha256(data).hexdigest()


def _git() -> dict[str, Any]:
    def run(*arguments: str) -> str | None:
        try:
            return subprocess.run(
                ["git", *arguments],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=True,
            ).stdout.strip()
        except (OSError, subprocess.CalledProcessError):
            return None

    status = run("status", "--porcelain")
    return {
        "commit": run("rev-parse", "HEAD"),
        "dirty": None if status is None else bool(status),
    }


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
    # The manifest goes last: without it, the directory is an incomplete run.
    (out / "manifest.json").unlink(missing_ok=True)
    for name, data_bytes in outputs.items():
        (out / name).write_bytes(data_bytes)

    payloads = [row["sha256"] for row in data["payloads"]]
    [observed] = data["observed"]
    [quality] = data["quality"]
    content = {
        "git": _git(),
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
            name: _sha(sql)
            for name, sql in {**QUERIES, "gold_source": SOURCE_SQL}.items()
        },
        "source": {
            "provider": "API-Football",
            "payloads": len(payloads),
            "payloads_sha256": _sha("\n".join(payloads)),
            "observed_from": str(observed["first_day"]),
            "observed_to": str(observed["last_day"]),
        },
        "counts": _counts(data, len(matches)),
        "quality": dict(quality),
        "outputs": {name: _sha(value) for name, value in outputs.items()},
    }
    manifest = {
        "content": content,
        "content_sha256": _sha(json.dumps(content, sort_keys=True)),
        "generated_at": datetime.now(UTC).isoformat(),
    }
    (out / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return manifest
