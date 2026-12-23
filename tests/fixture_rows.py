"""Synthetic API-Football fixture rows. Invented ids and names only."""

PARAMS = {"league": 39, "season": 2024}


def team(team_id, name=None):
    return {"id": team_id, "name": name or f"Club {team_id}"}


def fixture_row(
    fixture_id=1000,
    *,
    home=1,
    away=2,
    home_name=None,
    away_name=None,
    kickoff="2024-08-17T14:00:00+00:00",
    status="FT",
    round_name="Regular Season - 1",
    venue_id=500,
    goals=(2, 1),
    fulltime=(2, 1),
    extratime=(None, None),
    penalty=(None, None),
    league=39,
    season=2024,
):
    def pair(values):
        return {"home": values[0], "away": values[1]}

    return {
        "fixture": {
            "id": fixture_id,
            "date": kickoff,
            "status": {"short": status},
            "venue": {
                "id": venue_id,
                "name": f"Ground {venue_id}" if venue_id else "Unlisted",
                "city": "Town",
            },
        },
        "league": {
            "id": league,
            "season": season,
            "name": f"League {league}",
            "country": "Nowhere",
            "round": round_name,
        },
        "teams": {
            "home": team(home, home_name),
            "away": team(away, away_name),
        },
        "goals": pair(goals),
        "score": {
            "fulltime": pair(fulltime),
            "extratime": pair(extratime),
            "penalty": pair(penalty),
        },
    }
