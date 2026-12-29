"""Synthetic 11footy rows and database files. Invented ids and names only."""

import sqlite3

_CODES = ("PL", "CL", "CLQ")


def match(match_id=1, *, code="PL", season=2025, home=901, away=902, **values):
    return {
        "match_id": match_id,
        "competition_code": code,
        "competition_name": f"Competition {code}",
        "country": "Nowhere",
        "season": season,
        "stage": None,
        "matchday": 1,
        "kickoff_utc": f"{season}-08-17T14:00:00Z",
        "status": "played",
        "home_team_id": home,
        "home_name": f"Club {home - 900}",
        "away_team_id": away,
        "away_name": f"Club {away - 900}",
        "home_goals": 2,
        "away_goals": 1,
        "home_goals_on_pitch": None,
        "away_goals_on_pitch": None,
        "home_goals_regular_time": None,
        "away_goals_regular_time": None,
        "extra_time_played": 0,
        "shootout_home_goals": None,
        "shootout_away_goals": None,
    } | values


def database(path, *rows, drop=None):
    """A file with the columns the reader needs; drop removes one of matches."""
    skip = ("competition_name", "country", "season", "home_name", "away_name")
    columns = [c for c in match() if c not in skip and c != drop] + ["season_id"]
    db = sqlite3.connect(path)
    db.execute(f"CREATE TABLE matches ({', '.join(columns)})")
    db.execute("CREATE TABLE seasons (season_id INTEGER PRIMARY KEY, season INTEGER)")
    db.execute("CREATE TABLE teams (team_id INTEGER PRIMARY KEY, name TEXT)")
    db.execute("CREATE TABLE competitions (code TEXT, name TEXT, country TEXT)")
    db.executemany(
        "INSERT INTO competitions VALUES (?, ?, 'Nowhere')",
        [(code, f"Competition {code}") for code in _CODES],
    )
    for row in rows:
        db.execute("INSERT OR IGNORE INTO seasons VALUES (?, ?)", (row["season"],) * 2)
        for side in ("home", "away"):
            db.execute(
                "INSERT OR IGNORE INTO teams VALUES (?, ?)",
                (row[f"{side}_team_id"], row[f"{side}_name"]),
            )
        values = row | {"season_id": row["season"]}
        db.execute(
            f"INSERT INTO matches VALUES ({', '.join('?' * len(columns))})",
            [values[c] for c in columns],
        )
    db.commit()
    db.close()
    return path


def sheets_table(path, *rows):
    """rows: (match, team, player, started, minutes, minute_on)."""
    db = sqlite3.connect(path)
    db.execute(
        "CREATE TABLE match_players "
        "(match_id, team_id, player_id, started, minutes_played, minute_on)"
    )
    db.executemany("INSERT INTO match_players VALUES (?, ?, ?, ?, ?, ?)", rows)
    db.commit()
    db.close()
    return path


_PLAYED = (
    "minutes_played goals assists own_goals shots shots_on_target key_passes "
    "fouls_committed fouls_suffered yellow_cards red_cards saves goals_conceded "
    "shots_faced offsides appeared came_on"
).split()


def line(match_id, team, player, *, started=1, position="CM", shirt=None, **values):
    """A player of a sheet. Statistics default to zero, saves to unknown."""
    stats = dict.fromkeys(_PLAYED, 0) | {
        "minutes_played": 90 if started else 0,
        "saves": None,
        "appeared": 0 if started else values.get("came_on", 0),
    }
    return (
        {
            "match_id": match_id,
            "team_id": team,
            "player_id": player,
            "started": started,
            "position_code": position,
            "shirt_number": shirt,
            "minute_on": None,
        }
        | stats
        | values
    )


def sheet_tables(path, lines, formations=()):
    """formations: (match, team, formation)."""
    listed = (
        "match_id team_id player_id started position_code shirt_number minute_on "
        "minutes_played"
    ).split()
    counted = ["match_id", "team_id", "player_id", *_PLAYED]
    db = sqlite3.connect(path)
    for table, columns in (
        ("match_players", listed),
        ("player_match_statistics", counted),
    ):
        db.execute(f"CREATE TABLE {table} ({', '.join(columns)})")
        db.executemany(
            f"INSERT INTO {table} VALUES ({', '.join('?' * len(columns))})",
            [[row[c] for c in columns] for row in lines],
        )
    db.execute("CREATE TABLE match_team_sheets (match_id, team_id, formation)")
    db.executemany("INSERT INTO match_team_sheets VALUES (?, ?, ?)", formations)
    db.commit()
    db.close()
    return path


def players_database(path, players, merges=()):
    """players: (id, name, short name)."""
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE players (player_id, name, short_name)")
    db.execute("CREATE TABLE player_merges (retired_id, kept_id)")
    db.executemany("INSERT INTO players VALUES (?, ?, ?)", players)
    db.executemany("INSERT INTO player_merges VALUES (?, ?)", merges)
    db.commit()
    db.close()
    return path
