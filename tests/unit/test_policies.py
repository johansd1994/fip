import pytest
import yaml

from src.adapters.providers.api_football import LEAGUE_IDS
from src.config.policies import POLICIES_PATH, PolicyError, load_policies
from src.config.settings import Settings

KNOWN = frozenset({"alpha", "beta"})


def load(tmp_path, text):
    path = tmp_path / "policies.yaml"
    path.write_text(text, encoding="utf-8")
    return load_policies(path, KNOWN)


def scope(leagues="[beta, alpha]", seasons="[2022, 2023]"):
    return f"scope:\n  league_allowlist: {leagues}\n  season_allowlist: {seasons}\n"


def test_loads_in_configured_order(tmp_path):
    result = load(tmp_path, scope())
    assert result.competitions == ("beta", "alpha")
    assert result.seasons == (2022, 2023)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "scope: []",
        "scope: {}",
        "scope: [unclosed",
        scope(leagues="[]"),
        scope(leagues="alpha"),
        scope(leagues="[gamma]"),
        scope(leagues="[alpha, alpha]"),
        scope(leagues="[[alpha]]"),
        scope(seasons="[]"),
        scope(seasons='["2022"]'),
        scope(seasons="[2022.0]"),
        scope(seasons="[true]"),
        scope(seasons="[2022, 2022]"),
    ],
)
def test_rejects_invalid_policies(tmp_path, text):
    with pytest.raises(PolicyError):
        load(tmp_path, text)


def test_missing_file(tmp_path):
    with pytest.raises(PolicyError):
        load_policies(tmp_path / "absent.yaml", KNOWN)


def test_repository_policy_loads():
    result = load_policies(POLICIES_PATH, frozenset(LEAGUE_IDS))
    assert set(result.competitions) == set(LEAGUE_IDS)
    assert LEAGUE_IDS == {
        "premier_league": 39,
        "la_liga": 140,
        "serie_a": 135,
        "ligue_1": 61,
        "bundesliga": 78,
        "uefa_champions_league": 2,
        "uefa_europa_league": 3,
    }


def test_repository_quota_figures_match_the_defaults():
    document = yaml.safe_load(POLICIES_PATH.read_text(encoding="utf-8"))
    source = document["data_sources"]["api_football"]
    settings = Settings(_env_file=None)
    assert source["daily_budget"] == settings.api_football_daily_budget
    assert source["per_minute_budget"] == settings.api_football_per_minute_budget
    assert source["reserve_for_live"] == settings.api_football_live_reserve
