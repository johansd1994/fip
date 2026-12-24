"""An in-memory model registry, and versions to put in it."""

from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta

from src.application.ports import ModelState, ModelVersion


def version(version_id, **changes):
    return replace(
        ModelVersion(
            version_id=version_id,
            family="m1",
            hyperparameters={"k": 20.0},
            fallback_hyperparameters={"strength": 10.0},
            chosen_by_rule=True,
            feature_version="pre_match-1",
            schema_sha256="a" * 64,
            dataset_sha256="b" * 64,
            model_source_sha256="c" * 64,
            evaluation_sha256="d" * 64,
            artifact_path=version_id,
            artifact_sha256="e" * 64,
            code_revision="f" * 40,
        ),
        **changes,
    )


class FakeRegistry:
    def __init__(self, *versions, fail_on_add=False):
        self.stored = {v.version_id: v for v in versions}
        self.metric_rows = {}
        self.changes = []
        self.fail_on_add = fail_on_add

    def add(self, entries):
        if self.fail_on_add:
            raise RuntimeError("insert failed")
        new = []
        for found, metrics in entries:
            if found.version_id not in self.stored:
                self.stored[found.version_id] = found
                self.metric_rows[found.version_id] = list(metrics)
                new.append(found.version_id)
        return new

    @contextmanager
    def locked(self, target, phase):
        yield self

    def version(self, version_id):
        return self.stored.get(version_id)

    def champion(self, target="result_90", phase="pre_match"):
        return next(
            (v for v in self.stored.values() if v.state is ModelState.CHAMPION), None
        )

    def history(self, target="result_90", phase="pre_match"):
        return list(self.changes)

    def apply(self, change):
        for key, state in (
            (change.previous_version_id, ModelState.RETIRED),
            (change.version_id, ModelState.CHAMPION),
        ):
            if key is not None:
                self.stored[key] = replace(self.stored[key], state=state)
        self.changes.append(change)

    def versions(self):
        return list(self.stored.values())

    def add_metrics(self, entries):
        differ = []
        for version_id, metrics in entries.items():
            rows = self.metric_rows.setdefault(version_id, [])
            splits = {m.split for m in metrics}
            stored = {r for r in rows if r.split in splits}
            if not stored:
                rows += metrics
            elif stored != set(metrics):
                differ.append(version_id)
        return differ

    def metrics(self, segment, metric, split):
        return {
            key: row
            for key, rows in self.metric_rows.items()
            for row in rows
            if (row.segment, row.metric, row.split) == (segment, metric, split)
        }


class FakeOpenings:
    """The season openings in memory."""

    def __init__(self):
        self.rows = []

    @contextmanager
    def locked(self, season):
        yield self

    def history(self, season="2024"):
        return [row for row in self.rows if row.season == season]

    def record(self, opening):
        row = replace(
            opening,
            opening_id=len(self.rows) + 1,
            opened_at=datetime(2027, 1, 1, tzinfo=UTC) + timedelta(len(self.rows)),
        )
        self.rows.append(row)
        return row

    def complete(self, opening_id, content_sha256):
        row = self.rows[opening_id - 1]
        self.rows[opening_id - 1] = replace(row, content_sha256=content_sha256)
