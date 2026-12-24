"""A synthetic world of two or three seasons. Teams and goals are invented.

Every league plays weekly from August to June; goals are Poisson draws from fixed
team strengths, so models have something real to learn.
"""

from collections.abc import Mapping
from datetime import UTC, datetime, timedelta

import numpy as np

from src.adapters.db.feature_store import Stored
from src.analytics.cohort import Opening
from src.domain.features import FeatureRequest, ResultRevision, build_features
from src.ml.baselines.contract import Data
from src.pipelines.features.build import load_schema
from src.pipelines.models.data import assemble

DOWNLOADED = datetime(2026, 1, 1, tzinfo=UTC)
HOME_ADVANTAGE = 0.3


def _pairs(teams: list[int], week: int) -> list[tuple[int, int]]:
    """Round robin by the circle method, home and away swapped each cycle."""
    rest = teams[1:]
    shift = week % len(rest)
    ring = [teams[0], *rest[shift:], *rest[:shift]]
    half = len(ring) // 2
    pairs = [(ring[i], ring[-1 - i]) for i in range(half)]
    return pairs if (week // len(rest)) % 2 == 0 else [(b, a) for a, b in pairs]


def inputs(
    *,
    leagues=("39", "140"),
    teams=6,
    rounds=44,
    seed=1,
    scores: Mapping[int, tuple[int, int]] | None = None,
    unplayed: frozenset[int] = frozenset(),
    newcomers: int = 1,
    first_fixture: int = 0,
    seasons: tuple[int, ...] = (2022, 2023),
) -> Stored:
    """`scores` overrides results; `unplayed` fixtures have none."""
    generator = np.random.default_rng(seed)
    revisions, requests, calendar = [], [], {}
    fixture = first_fixture
    for number, league in enumerate(leagues):
        base = 100 * (number + 1)
        strength = generator.normal(0, 0.35, (teams + newcomers, 2))
        # Its own stream: adding a season must not move the open ones.
        later = np.random.default_rng([seed, number])
        for season in seasons:
            draw = later if season > 2023 else generator
            ids = [base + n for n in range(teams)]
            if season >= 2023:  # the last teams are replaced by promoted ones
                ids[teams - newcomers :] = [base + teams + n for n in range(newcomers)]
            calendar[(league, str(season))] = frozenset(ids)
            for week in range(rounds):
                for slot, (home, away) in enumerate(_pairs(ids, week)):
                    fixture += 1
                    kickoff = datetime(season, 8, 6, 14, tzinfo=UTC) + timedelta(
                        weeks=week, hours=2 * slot
                    )
                    h, a = home - base, away - base
                    drawn = (
                        int(
                            draw.poisson(
                                np.exp(HOME_ADVANTAGE + strength[h, 0] - strength[a, 1])
                            )
                        ),
                        int(draw.poisson(np.exp(strength[a, 0] - strength[h, 1]))),
                    )
                    score = (scores or {}).get(fixture, drawn)
                    played = fixture not in unplayed
                    revisions.append(
                        ResultRevision(
                            fixture_id=fixture,
                            league=league,
                            season=str(season),
                            home=home,
                            away=away,
                            kickoff=kickoff,
                            status="FT" if played else "PST",
                            goals_home=score[0] if played else None,
                            goals_away=score[1] if played else None,
                            available_at=DOWNLOADED,
                            sequence=("p", 1),
                            counts_for_form=True,
                        )
                    )
                    requests.append(
                        FeatureRequest(
                            fixture, home, away, league, str(season), kickoff
                        )
                    )
    return Stored(revisions, calendar, requests)


def world(*, opening: Opening | None = None, **options) -> Data:
    stored = inputs(**options)
    built = build_features(stored.revisions, stored.calendar, stored.requests)
    schema = load_schema()
    values = {row.fixture_id: row.values for row in built}
    labels = {
        r.fixture_id: (r.goals_home, r.goals_away)
        for r in stored.revisions
        if r.goals_home is not None and r.goals_away is not None
    }
    return assemble(stored, built, values, labels, schema.active, opening=opening)
