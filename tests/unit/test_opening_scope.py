"""2024/25 stays closed unless an explicit opening is passed. All data is synthetic."""

import pytest

from src.analytics.cohort import COHORT, Opening, SealedSeason
from src.config.settings import ROOT
from src.domain.features import build_features
from src.pipelines.features.build import build_rows, load_schema
from src.pipelines.models.data import assemble
from tests.synthetic_models import inputs

SCHEMA = load_schema()
OPENING = Opening("2024")


@pytest.fixture(scope="module")
def stored():
    return inputs(leagues=("39",), rounds=6, seasons=(2022, 2023, 2024))


def test_an_opening_admits_only_its_declared_season():
    assert COHORT.readable() == COHORT.open_seasons == ("2022", "2023")
    assert COHORT.readable(OPENING) == ("2022", "2023", "2024")
    COHORT.require_open("2024", OPENING)
    for label, opening in (("2024", None), ("2025", OPENING), ("2025", None)):
        with pytest.raises(SealedSeason):
            COHORT.require_open(label, opening)
    assert COHORT.readable(Opening("2025")) == COHORT.open_seasons
    with pytest.raises(SealedSeason):
        COHORT.require_open("2025", Opening("2025"))


def test_building_and_assembling_are_sealed_by_default(stored):
    with pytest.raises(SealedSeason):
        build_rows(stored, SCHEMA)
    rows = build_rows(stored, SCHEMA, OPENING)
    built = build_features(stored.revisions, stored.calendar, stored.requests)
    values = {r.fixture_id: r.values for r in built}
    arguments = (stored, rows, values, {}, SCHEMA.active)
    with pytest.raises(SealedSeason):
        assemble(*arguments)
    data = assemble(*arguments, opening=OPENING)
    assert {(m.season, m.split) for m in data.matches} == {
        ("2022", "train"),
        ("2023", "validation"),
        ("2024", "test"),
    }


def test_only_the_final_command_creates_an_opening():
    found = [
        path.relative_to(ROOT).as_posix()
        for path in (ROOT / "src").rglob("*.py")
        for line in path.read_text("utf-8").splitlines()
        if "Opening(" in line.replace("SeasonOpening(", "")
        and not line.startswith("class ")
    ]
    assert found == ["src/pipelines/models/final.py"]
