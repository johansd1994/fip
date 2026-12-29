"""Silver with several providers. All data is synthetic.

The API-Football parser reads the rows of the other providers too: only the
provider name they are stored under matters here.
"""

from datetime import timedelta

import pytest
from alembic import command
from sqlalchemy import inspect, text

from src.adapters.db.raw_payload_store import PostgresRawPayloadStore
from src.adapters.db.silver_links import EntityLink, link_entities
from src.adapters.db.silver_store import PostgresSilverStore
from src.adapters.providers.api_football_fixtures import ApiFootballFixtureParser
from src.application.ports import PayloadSource, RawPayload
from src.application.transform import TransformPayloads
from src.domain.providers import API_FOOTBALL, ELEVEN_FOOTY, OPEN_MATCHDAY
from tests.fixture_rows import fixture_row
from tests.integration.test_quota_ledger import (
    database,  # noqa: F401  (fixture: guarded, migrated test database)
)
from tests.integration.test_silver_store import CURRENT, NOW, counts, query
from tests.integration.test_silver_store import engine as silver_engine  # noqa: F401

pytestmark = pytest.mark.integration

LATER = "2025-10-20T14:00:00+00:00"
KNOCKOUT = "Round of 16"


@pytest.fixture
def engine(silver_engine):  # noqa: F811
    def clean():
        with silver_engine.begin() as connection:
            connection.execute(text("TRUNCATE metadata.entity_links"))

    clean()
    yield silver_engine
    clean()


def row(fixture_id=1000, *, season=2025, kickoff="2025-08-17T14:00:00+00:00", **kw):
    return fixture_row(fixture_id, season=season, kickoff=kickoff, **kw)


def pending(fixture_id=1000, **kw):
    return row(fixture_id, status="NS", goals=(None, None), fulltime=(None, None), **kw)


def other(fixture_id="e1", **kw):
    """A row of another provider, with its own ids."""
    values = {"home": 901, "away": 902, "home_name": "Club 1", "away_name": "Club 2"}
    made = row(9000, **values | kw)
    made["fixture"]["id"] = 9000 + int(fixture_id[1:])
    made["fixture"]["venue"]["id"] = None
    return made


def publish(engine, provider, *rows, days=0):  # noqa: F811
    """Stores one payload and transforms it."""
    season = rows[0]["league"]["season"]
    store = PostgresRawPayloadStore(engine)
    store.save(
        store.start_run(provider, "synthetic"),
        RawPayload(
            provider,
            "fixtures",
            {"league": 39, "season": season},
            NOW + timedelta(days=days),
            PayloadSource.LOCAL_IMPORT,
            len(rows),
            list(rows),
        ),
    )
    return TransformPayloads(
        store, PostgresSilverStore(engine), (ApiFootballFixtureParser(),)
    ).execute(provider, "synthetic")


def entity_id(engine, entity, external, provider=API_FOOTBALL):  # noqa: F811
    [found] = query(
        engine,
        f"SELECT {entity}_id AS id FROM silver.{entity}_external_ids "
        f"WHERE provider = '{provider}' AND external_id = '{external}'",
    )
    return found["id"]


def link(engine, *links, provider=ELEVEN_FOOTY):  # noqa: F811
    """What the import of another provider does before publishing its rows."""
    wanted = [
        EntityLink(
            entity,
            external,
            entity_id(engine, entity, known),
            "synthetic",
            {"matches": 3},
        )
        for entity, external, known in links
    ]
    with engine.begin() as connection:
        link_entities(connection, provider, wanted)


def link_all(engine, provider=ELEVEN_FOOTY):  # noqa: F811
    link(
        engine,
        ("league", "39", "39"),
        ("team", "901", "1"),
        ("team", "902", "2"),
        provider=provider,
    )


def current(engine):  # noqa: F811
    return query(engine, f"{CURRENT} ORDER BY fixture_id")


def quarantined(engine):  # noqa: F811
    found = query(engine, "SELECT rule_id FROM bronze.quarantine")
    return sorted(r["rule_id"] for r in found)


def discrepancies(engine):  # noqa: F811
    return query(
        engine,
        "SELECT provider, field, stored_value, incoming_value "
        "FROM metadata.source_discrepancies ORDER BY field",
    )


def links(engine, entity):  # noqa: F811
    return query(
        engine,
        "SELECT * FROM metadata.entity_links "
        f"WHERE entity_type = '{entity}' ORDER BY provider, external_id",
    )


def test_a_lower_provider_finishes_a_match_that_the_higher_shows_unfinished(engine):
    publish(engine, API_FOOTBALL, pending())
    link_all(engine)
    report = publish(engine, ELEVEN_FOOTY, other(fulltime=(3, 2)), days=1)
    assert (report.created, report.added, report.quarantined) == (0, 1, 0)
    [match] = current(engine)
    assert (match["status"], match["ft_home"]) == ("FT", 3)
    [made] = links(engine, "fixture")
    assert (made["provider"], made["external_id"]) == (ELEVEN_FOOTY, "9001")
    assert made["entity_id"] == match["fixture_id"]
    assert made["method"] == "season_and_teams"
    assert made["evidence"]["candidates"] == 1
    assert discrepancies(engine) == []


@pytest.mark.parametrize("status", ["NS", "PST"])
def test_an_unfinished_status_never_replaces_a_result_of_another_source(engine, status):
    publish(engine, API_FOOTBALL, pending())
    link_all(engine)
    publish(engine, ELEVEN_FOOTY, other(), days=1)
    report = publish(
        engine,
        API_FOOTBALL,
        # Another venue, so that the answer is stored as new content.
        row(status=status, venue_id=501, goals=(None, None), fulltime=(None, None)),
        days=2,
    )
    assert (report.added, report.quarantined) == (0, 0)
    assert current(engine)[0]["status"] == "FT"
    assert [(d["provider"], d["field"]) for d in discrepancies(engine)] == [
        (API_FOOTBALL, "score_90"),
        (API_FOOTBALL, "status"),
    ]


def test_a_lower_result_is_a_discrepancy_and_the_higher_one_stays(engine):
    publish(engine, API_FOOTBALL, row(fulltime=(2, 1)))
    link_all(engine)
    report = publish(
        engine,
        ELEVEN_FOOTY,
        other(fulltime=(0, 2), kickoff="2025-08-18T14:00:00+00:00"),
        days=1,
    )
    assert report.added == 0 and current(engine)[0]["ft_home"] == 2
    assert [
        (d["field"], d["stored_value"], d["incoming_value"])
        for d in discrepancies(engine)
    ] == [
        (
            "kickoff_at",
            "2025-08-17T14:00:00+00:00",
            "2025-08-18T14:00:00+00:00",
        ),
        ("score_90", "2-1", "0-2"),
    ]
    # Neither a venue nor an observation comes from what was not written.
    assert counts(engine)["silver.venues"] == 1
    assert counts(engine)["silver.fixture_observations"] == 1


def test_reprocessing_repeats_no_discrepancy_or_link(engine):
    publish(engine, API_FOOTBALL, row())
    link_all(engine)
    publish(engine, ELEVEN_FOOTY, other(fulltime=(0, 2)), days=1)
    before = (discrepancies(engine), links(engine, "fixture"), counts(engine))
    parser = ApiFootballFixtureParser()
    parser.version = "synthetic-next"
    TransformPayloads(
        PostgresRawPayloadStore(engine), PostgresSilverStore(engine), (parser,)
    ).execute(ELEVEN_FOOTY, "synthetic")
    assert (discrepancies(engine), links(engine, "fixture"), counts(engine)) == before


@pytest.mark.parametrize("season", [2022, 2023, 2024])
def test_the_evaluated_seasons_stay_api_football_only(engine, season):
    publish(engine, API_FOOTBALL, pending(season=season))
    link(engine, ("league", "39", "39"), ("team", "901", "1"), ("team", "902", "2"))
    report = publish(
        engine,
        ELEVEN_FOOTY,
        other(season=season),
        other("e2", season=season, home=902, away=901),
        days=1,
    )
    assert (report.created, report.added, report.quarantined) == (0, 0, 1)
    assert current(engine)[0]["status"] == "NS"
    assert quarantined(engine) == ["DQ_SEASON"]
    # The match is still recognised: its detail will be needed.
    assert len(links(engine, "fixture")) == 1
    assert [d["field"] for d in discrepancies(engine)] == ["score_90", "status"]
    [failed] = query(
        engine,
        "SELECT failed FROM metadata.data_quality_results WHERE rule_id = 'DQ_SEASON'",
    )
    assert failed["failed"] == 1


def test_a_new_provider_creates_no_league(engine):
    report = publish(engine, ELEVEN_FOOTY, other())
    assert (report.created, report.quarantined) == (0, 1)
    assert quarantined(engine) == ["DQ_LEAGUE"]
    assert set(v for k, v in counts(engine).items() if k.startswith("silver.")) == {0}


def test_a_league_season_match_is_recognised_on_any_date(engine):
    publish(engine, API_FOOTBALL, pending())
    link_all(engine)
    publish(engine, ELEVEN_FOOTY, other(kickoff=LATER), days=1)
    assert counts(engine)["silver.fixtures"] == 1
    assert current(engine)[0]["status"] == "FT"


def test_a_cup_match_outside_the_window_is_quarantined(engine):
    publish(engine, API_FOOTBALL, pending(round_name=KNOCKOUT))
    link_all(engine)
    report = publish(
        engine, ELEVEN_FOOTY, other(round_name=KNOCKOUT, kickoff=LATER), days=1
    )
    assert (report.created, report.quarantined) == (0, 1)
    assert quarantined(engine) == ["DQ_FIXTURE_MATCH"]
    assert counts(engine)["silver.fixtures"] == 1


def test_two_cup_candidates_are_ambiguous(engine):
    publish(
        engine,
        API_FOOTBALL,
        pending(round_name=KNOCKOUT),
        pending(1001, round_name=KNOCKOUT, kickoff="2025-08-19T14:00:00+00:00"),
    )
    link_all(engine)
    report = publish(engine, ELEVEN_FOOTY, other(round_name=KNOCKOUT), days=1)
    assert (report.added, report.quarantined) == (0, 1)
    assert links(engine, "fixture") == []


def test_two_rows_never_take_the_same_fixture(engine):
    publish(engine, API_FOOTBALL, pending())
    link_all(engine)
    report = publish(engine, ELEVEN_FOOTY, other(), other("e2"), days=1)
    assert (report.created, report.added, report.quarantined) == (0, 0, 2)
    assert quarantined(engine) == ["DQ_FIXTURE_MATCH"] * 2
    assert links(engine, "fixture") == []


def test_api_football_reuses_what_another_source_created(engine):
    publish(engine, API_FOOTBALL, row(home=3, away=4))
    link(engine, ("league", "39", "39"))
    publish(
        engine,
        ELEVEN_FOOTY,
        other(home_name="Atlético Nuevo", away_name="Union Nueva"),
        days=1,
    )
    before = counts(engine)
    report = publish(
        engine,
        API_FOOTBALL,
        row(
            2000,
            home=11,
            away=12,
            home_name="ATLETICO NUEVO",
            away_name="union nueva",
        ),
        days=2,
    )
    assert (report.created, report.quarantined, report.mapping_reviews) == (0, 0, 0)
    after = counts(engine)
    assert after["silver.teams"] == before["silver.teams"]
    assert after["silver.fixtures"] == before["silver.fixtures"] == 2
    home = entity_id(engine, "team", "11")
    assert home == entity_id(engine, "team", "901", ELEVEN_FOOTY)
    [made] = [r for r in links(engine, "team") if r["external_id"] == "11"]
    assert (made["method"], made["entity_id"]) == ("name_in_season", home)
    assert made["evidence"]["candidates"] == 2
    # The higher provider names it from now on.
    [team] = query(engine, f"SELECT name FROM silver.teams WHERE team_id = {home}")
    assert team["name"] == "ATLETICO NUEVO"


@pytest.mark.parametrize("name", ["Unrelated", "Union Nueva"])
def test_an_unknown_team_never_duplicates_an_unlinked_one(engine, name):
    publish(engine, API_FOOTBALL, row(home=3, away=4))
    link(engine, ("league", "39", "39"))
    publish(
        engine,
        ELEVEN_FOOTY,
        other(home_name="Union Nueva", away_name="Union Nueva"),
        days=1,
    )
    before = counts(engine)
    report = publish(
        engine, API_FOOTBALL, row(2000, home=11, away=3, home_name=name), days=2
    )
    assert (report.created, report.quarantined) == (0, 1)
    assert quarantined(engine) == ["DQ_TEAM_MATCH"]
    assert counts(engine)["silver.teams"] == before["silver.teams"]


def test_a_lower_provider_renames_nothing(engine):
    publish(engine, API_FOOTBALL, pending())
    link_all(engine)
    before = query(engine, "SELECT name, country FROM silver.leagues")
    made = other(home_name="Otro Nombre", kickoff=LATER)
    made["league"] |= {"name": "Another League", "country": "Elsewhere"}
    publish(engine, ELEVEN_FOOTY, made, days=1)
    assert query(engine, "SELECT name, country FROM silver.leagues") == before
    [team] = query(engine, "SELECT name FROM silver.teams WHERE team_id = 1")
    assert team["name"] == "Club 1"
    names = query(engine, "SELECT name FROM silver.team_names WHERE team_id = 1")
    assert {r["name"] for r in names} == {"Club 1", "Otro Nombre"}


def test_the_third_provider_ranks_below_the_second(engine):
    publish(engine, API_FOOTBALL, pending())
    link_all(engine)
    link_all(engine, OPEN_MATCHDAY)
    publish(engine, ELEVEN_FOOTY, other(fulltime=(1, 0)), days=1)
    publish(engine, OPEN_MATCHDAY, other(fulltime=(5, 0)), days=2)
    assert current(engine)[0]["ft_home"] == 1
    assert [d["provider"] for d in discrepancies(engine)] == [OPEN_MATCHDAY]


def test_downgrade_refuses_while_there_are_links(database, engine):  # noqa: F811
    config = database[1]
    publish(engine, API_FOOTBALL, row())
    link_all(engine)
    with pytest.raises(RuntimeError):
        command.downgrade(config, "0014")
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE metadata.entity_links"))
    command.downgrade(config, "0014")
    assert not inspect(engine).has_table("entity_links", schema="metadata")
    command.upgrade(config, "head")
    assert inspect(engine).has_table("source_discrepancies", schema="metadata")


def test_a_higher_result_over_a_different_lower_one_is_saved(engine):
    publish(engine, API_FOOTBALL, pending())
    link_all(engine)
    publish(engine, ELEVEN_FOOTY, other(fulltime=(3, 2)), days=1)
    publish(engine, API_FOOTBALL, row(fulltime=(2, 1)), days=2)
    assert current(engine)[0]["ft_home"] == 2
    [found] = discrepancies(engine)
    assert (found["provider"], found["field"]) == (API_FOOTBALL, "score_90")
    assert (found["stored_value"], found["incoming_value"]) == ("3-2", "2-1")


def eleven_season(engine, *rows):  # noqa: F811
    """API-Football knows teams 3 and 4; another source brought the rest."""
    # Weeks apart, so that the calendar says nothing about the newcomers yet.
    publish(engine, API_FOOTBALL, row(home=3, away=4, kickoff=LATER))
    link(engine, ("league", "39", "39"), ("team", "903", "3"))
    publish(engine, ELEVEN_FOOTY, *rows, days=1)


def newcomer(fixture_id="e1", team=901, **kw):
    values = {"home": team, "away": 903, "home_name": f"Nuevo {team}"}
    return other(fixture_id, **values | {"away_name": "Club 3"} | kw)


def test_the_calendar_names_an_unknown_team_before_its_name_does(engine):
    eleven_season(engine, newcomer())
    report = publish(
        engine, API_FOOTBALL, row(2000, home=11, away=3, home_name="Otro"), days=2
    )
    assert (report.created, report.quarantined) == (0, 0)
    [made] = [r for r in links(engine, "team") if r["external_id"] == "11"]
    assert made["method"] == "calendar"
    assert made["entity_id"] == entity_id(engine, "team", "901", ELEVEN_FOOTY)


def test_disagreeing_calendar_votes_fall_back_to_the_name(engine):
    second = newcomer("e2", team=905, home=903, away=905, away_name="Nuevo 905")
    eleven_season(engine, newcomer(), second)
    report = publish(
        engine,
        API_FOOTBALL,
        row(2000, home=11, away=3, home_name="Otro"),
        row(2001, home=3, away=11, away_name="Otro"),
        days=2,
    )
    assert (report.created, report.quarantined) == (0, 2)
    assert quarantined(engine) == ["DQ_TEAM_MATCH"] * 2


def manual_links(engine, provider, *wanted):  # noqa: F811
    with engine.begin() as connection:
        link_entities(
            connection,
            provider,
            [EntityLink(entity, ext, to, "manual", {}) for entity, ext, to in wanted],
        )


def test_a_quarantined_calendar_is_published_after_the_link_exists(engine):
    publish(engine, API_FOOTBALL, row(home=3, away=4))
    link(engine, ("league", "39", "39"))
    publish(engine, ELEVEN_FOOTY, other(), days=1)
    unknown = row(2000, home=11, away=12, home_name="Otro")
    publish(engine, API_FOOTBALL, unknown, days=2)

    def rerun():
        return TransformPayloads(
            PostgresRawPayloadStore(engine),
            PostgresSilverStore(engine),
            (ApiFootballFixtureParser(),),
        ).execute(API_FOOTBALL, "synthetic")

    assert rerun().payloads == 0  # nothing changed, so nothing to try again
    rows = "SELECT rule_id, resolved_at FROM bronze.quarantine"
    # An unrelated link: the row is tried again and still fails, as it was.
    manual_links(engine, OPEN_MATCHDAY, ("league", "39", 1))
    before = query(engine, rows)
    assert rerun().quarantined == 1 and query(engine, rows) == before
    teams = [
        ("team", ext, entity_id(engine, "team", known, ELEVEN_FOOTY))
        for ext, known in (("11", "901"), ("12", "902"))
    ]
    manual_links(engine, API_FOOTBALL, *teams)
    report = rerun()
    assert (report.payloads, report.quarantined, report.created) == (1, 0, 0)
    assert query(engine, rows)[0]["resolved_at"] is not None
    assert len(links(engine, "fixture")) == 1
    assert rerun().payloads == 0


@pytest.mark.parametrize("name, twin", [("Club 11", False), ("Nadie", True)])
def test_a_lower_provider_needs_the_calendar_to_take_a_namesake(engine, name, twin):
    publish(engine, API_FOOTBALL, pending(home=11, away=3))
    link(engine, ("league", "39", "39"), ("team", "903", "3"))
    far = newcomer(home_name=name, kickoff=LATER)
    report = publish(engine, ELEVEN_FOOTY, far, days=1)
    # A namesake the calendar does not confirm waits; another name is a new team.
    assert (report.created, report.quarantined) == ((1, 0) if twin else (0, 1))
    assert counts(engine)["silver.teams"] == (3 if twin else 2)


def test_a_lower_provider_links_the_team_its_calendar_shows(engine):
    publish(engine, API_FOOTBALL, pending(home=11, away=3))
    link(engine, ("league", "39", "39"), ("team", "903", "3"))
    report = publish(engine, ELEVEN_FOOTY, newcomer(home_name="Otro"), days=1)
    assert (report.created, report.added, report.quarantined) == (0, 1, 0)
    [made] = [r for r in links(engine, "team") if r["external_id"] == "901"]
    assert made["method"] == "calendar"
    assert made["entity_id"] == entity_id(engine, "team", "11")


def history(engine):  # noqa: F811
    found = query(engine, "SELECT observed_at, status FROM silver.fixture_revisions")
    return sorted((r["observed_at"], r["status"]) for r in found)


@pytest.mark.parametrize("order", [(1, 2), (2, 1)])
def test_an_older_observation_processed_late_is_history_not_a_discrepancy(
    engine, order
):
    publish(engine, API_FOOTBALL, pending())
    link_all(engine)
    # API-Football still saw it unplayed before the other source saw the result.
    calls = {
        1: (API_FOOTBALL, pending(venue_id=501)),
        2: (ELEVEN_FOOTY, other(fulltime=(3, 2))),
    }
    for day in order:
        provider, made = calls[day]
        publish(engine, provider, made, days=day)
    assert discrepancies(engine) == []
    assert [status for _, status in history(engine)] == ["NS", "NS", "FT"]
    assert current(engine)[0]["status"] == "FT"


def bare(made):
    """Without a venue, as the other sources send it."""
    made["fixture"]["venue"]["id"] = None
    return made


def test_a_confirmed_result_belongs_to_the_higher_source(engine):
    publish(engine, API_FOOTBALL, pending())
    link_all(engine)
    publish(engine, ELEVEN_FOOTY, other(fulltime=(3, 2)), days=1)
    publish(engine, API_FOOTBALL, bare(row(fulltime=(3, 2))), days=2)
    assert counts(engine)["silver.fixture_revisions"] == 2  # identical: no third
    report = publish(engine, ELEVEN_FOOTY, other(fulltime=(1, 0)), days=3)
    assert report.added == 0 and current(engine)[0]["ft_home"] == 3
    [found] = discrepancies(engine)
    assert (found["provider"], found["incoming_value"]) == (ELEVEN_FOOTY, "1-0")


def test_a_higher_source_confirming_unplayed_does_not_block_the_result(engine):
    publish(engine, API_FOOTBALL, pending())
    link_all(engine)
    swapped = {"home": 902, "away": 901}
    unplayed = {"status": "NS", "goals": (None, None), "fulltime": (None, None)}
    publish(engine, ELEVEN_FOOTY, other("e2", **swapped, **unplayed), days=1)
    publish(engine, API_FOOTBALL, bare(pending(2000, home=2, away=1)), days=2)
    assert len(links(engine, "fixture")) == 1
    report = publish(engine, ELEVEN_FOOTY, other("e2", **swapped), days=3)
    assert report.added == 1 and current(engine)[-1]["status"] == "FT"


def chain(engine):  # noqa: F811
    """API-Football: 11 meets 3, and 12 meets 11. Only team 3 is linked."""
    publish(engine, API_FOOTBALL, row(home=11, away=3), row(1001, home=12, away=11))
    link(engine, ("league", "39", "39"), ("team", "903", "3"))


def test_a_link_found_in_a_payload_helps_its_other_rows(engine):
    chain(engine)
    # The second row says nothing until the first one has named team 901.
    second = newcomer("e2", team=912, away=901, away_name="Nuevo 901")
    report = publish(engine, ELEVEN_FOOTY, second, newcomer(), days=1)
    assert (report.created, report.quarantined) == (0, 0)
    made = {r["external_id"]: r["entity_id"] for r in links(engine, "team")}
    assert made["901"] == entity_id(engine, "team", "11")
    assert made["912"] == entity_id(engine, "team", "12")


def test_claims_stay_one_to_one_across_rounds(engine):
    chain(engine)
    publish(engine, API_FOOTBALL, row(1002, home=13, away=12), days=1)
    report = publish(
        engine,
        ELEVEN_FOOTY,
        newcomer(),
        newcomer("e2", team=912, away=901, away_name="Nuevo 901"),
        # 913 visits the second one as team 13 does, and also meets 903 as 11.
        newcomer("e3", team=913, away=912, away_name="Nuevo 912"),
        newcomer("e4", team=913),
        days=2,
    )
    assert (report.created, report.quarantined) == (0, 4)
    assert quarantined(engine) == ["DQ_TEAM_MATCH"] * 4


def test_teams_named_through_a_refused_one_settle_in_quarantine(engine):
    api = ((11, 3), (3, 12), (13, 12), (14, 11), (15, 14))
    rows = [row(1000 + i, home=h, away=a) for i, (h, a) in enumerate(api)]
    publish(engine, API_FOOTBALL, *rows)
    link(engine, ("league", "39", "39"), ("team", "903", "3"))
    # 901 is team 11 until 912 is named, and then also team 13. By then it has
    # named 914, which with 915 could go on naming each other in turns.
    pairs = ((901, 903), (903, 912), (901, 912), (914, 901), (915, 914))
    made = []
    for i, (home, away) in enumerate(pairs):
        names = {"home_name": f"Nuevo {home}", "away_name": f"Nuevo {away}"}
        made.append(other(f"e{i + 1}", home=home, away=away, **names))
    report = publish(engine, ELEVEN_FOOTY, *made, days=1)
    assert (report.created, report.quarantined) == (0, 4)
    assert quarantined(engine) == ["DQ_TEAM_MATCH"] * 4
    assert entity_id(engine, "team", "912", ELEVEN_FOOTY) == entity_id(
        engine, "team", "12"
    )


def test_conflicting_votes_quarantine_a_lower_team_without_namesake(engine):
    publish(engine, API_FOOTBALL, row(home=11, away=3), row(1001, home=3, away=12))
    link(engine, ("league", "39", "39"), ("team", "903", "3"))
    back = newcomer("e2", home=903, away=901, away_name="Nuevo 901")
    back["teams"]["home"]["name"] = "Club 3"
    report = publish(engine, ELEVEN_FOOTY, newcomer(), back, days=1)
    assert (report.created, report.quarantined) == (0, 2)
    assert quarantined(engine) == ["DQ_TEAM_MATCH"] * 2


def final_state(engine):  # noqa: F811
    match = current(engine)[-1]  # after the one of late_setup
    found = [
        (d["provider"], d["field"], d["stored_value"], d["incoming_value"])
        for d in discrepancies(engine)
    ]
    return match["status"], match["ft_home"], match["ft_away"], sorted(found)


def reprocess(engine):  # noqa: F811
    parser = ApiFootballFixtureParser()
    parser.version = "synthetic-again"
    use_case = TransformPayloads(
        PostgresRawPayloadStore(engine), PostgresSilverStore(engine), (parser,)
    )
    for provider in (API_FOOTBALL, ELEVEN_FOOTY):
        use_case.execute(provider, "synthetic")


def known_too_early(engine):  # noqa: F811
    return query(
        engine,
        "SELECT 1 FROM silver.fixture_revisions r "
        "JOIN bronze.raw_payloads p USING (payload_id) "
        "WHERE r.available_at < p.observed_at OR r.observed_at < p.observed_at",
    )


def late_setup(engine):  # noqa: F811
    """A match only another source can create: the season is open to it."""
    publish(engine, API_FOOTBALL, pending(5000, home=2, away=1))
    link_all(engine)


def both_sources(engine, order, lower):  # noqa: F811
    calls = [(API_FOOTBALL, bare(row(fulltime=(3, 2))), 1)]
    calls += [
        (ELEVEN_FOOTY, other(fulltime=score), day)
        for day, score in enumerate(lower, start=2)
    ]
    for provider, made, day in calls if order == "punctual" else calls[1:] + calls[:1]:
        publish(engine, provider, made, days=day)


@pytest.mark.parametrize("order", ["punctual", "late"])
@pytest.mark.parametrize(
    "lower", [[(1, 0)], [(1, 0), (0, 0), (4, 1)]], ids=["one", "several"]
)
def test_a_late_higher_result_ends_as_if_it_had_been_punctual(engine, order, lower):
    late_setup(engine)
    both_sources(engine, order, lower)
    expected = sorted(
        (ELEVEN_FOOTY, "score_90", "3-2", f"{home}-{away}") for home, away in lower
    )
    status, home, away, found = final_state(engine)
    assert (status, home, away) == ("FT", 3, 2)
    assert found == expected
    assert known_too_early(engine) == []
    before = (final_state(engine), counts(engine))
    reprocess(engine)
    assert (final_state(engine), counts(engine)) == before
    # The result is API-Football's now, whichever revision carries it.
    report = publish(engine, ELEVEN_FOOTY, other(fulltime=(2, 2)), days=9)
    assert report.added == 0 and current(engine)[-1]["ft_home"] == 3


def test_a_later_higher_answer_keeps_what_it_said(engine):
    late_setup(engine)
    publish(engine, ELEVEN_FOOTY, other(fulltime=(1, 0)), days=2)
    # Judged against the other source, it repeats it and adds no revision.
    publish(engine, API_FOOTBALL, bare(row(fulltime=(1, 0))), days=3)
    publish(engine, API_FOOTBALL, bare(row(fulltime=(3, 2))), days=1)
    assert current(engine)[-1]["ft_home"] == 1


def test_a_late_unfinished_observation_changes_nothing(engine):
    late_setup(engine)
    publish(engine, ELEVEN_FOOTY, other(fulltime=(1, 0)), days=2)
    publish(engine, API_FOOTBALL, bare(pending()), days=1)
    assert final_state(engine) == ("FT", 1, 0, [])
    assert counts(engine)["silver.fixture_revisions"] == 3  # with late_setup's
