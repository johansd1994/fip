"""Synthetic Open Matchday files and their download. Invented names only."""

import csv
import io

import httpx

# The columns in use, the one only checked and two that must never be stored.
COLUMNS = (
    "gw",
    "date",
    "time",
    "home",
    "away",
    "ft_home",
    "ft_away",
    "ft_result",
    "home_xg",
    "odds_home",
    "source",
)
FOLDERS = {"ENG_1_premier-league": 39, "UEFA_1_champions-league": 2}
COMMIT = "a" * 40
BASE = "https://raw.githubusercontent.com/o/r/{commit}/data/{folder}/results_2627.csv"
LATEST = "https://api.github.com/repos/o/r/commits/master"


def result(home, away, day, score, time="15:00", **values):
    goals_home, goals_away = score
    winner = "D"
    if goals_home != goals_away:
        winner = "H" if goals_home > goals_away else "A"
    return {
        "gw": 1,
        "date": day,
        "time": time,
        "home": home,
        "away": away,
        "ft_home": goals_home,
        "ft_away": goals_away,
        "ft_result": winner,
        "home_xg": "1.7",
        "odds_home": "2.5",
        "source": "fixturedl",
    } | values


def csv_bytes(rows, columns=COLUMNS):
    out = io.StringIO()
    writer = csv.DictWriter(out, columns, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue().encode("utf-8")


PLAYERS_URL = BASE.replace("results_2627", "players_2627")
PLAYER_COLUMNS = (
    "gw,date,home,away,team,side,player_id,name,position,starter,minutes,goals,"
    "assists,shots,sot,fouls_committed,fouls_suffered,yellow,red,own_goals,saves,"
    "goals_conceded,shots_faced,xg"
).split(",")


def appearance(home, away, day, side, player_id, name, **values):
    """`team` is spelled another way, as the source does; it is never read."""
    return {
        "gw": 1,
        "date": day,
        "home": home,
        "away": away,
        "team": f"{home if side == 'H' else away} FC",
        "side": side,
        "player_id": player_id,
        "name": name,
        "position": "CM",
        "starter": 1,
        **dict.fromkeys(PLAYER_COLUMNS[10:23], 0),
        "minutes": 90,
        "shots": 1,
        "xg": "0.4",
    } | values


def config_text(players=False, aliases=None):
    folders = ", ".join(f"{name}: {league}" for name, league in FOLDERS.items())
    return (
        f"open_matchday: {{url: '{BASE}', latest: '{LATEST}', season: 2026, "
        f"folders: {{{folders}}}"
        + (f", players: '{PLAYERS_URL}'" if players else "")
        + (f", aliases: {aliases}" if aliases else "")
        + "}\n"
    )


def server(files, commit=COMMIT, requests=None):
    """A transport that answers as the two hosts; files maps folder to bytes."""

    def handler(request):
        if requests is not None:
            requests.append(request)
        if request.url.host == "api.github.com":
            # Asked for the commit alone; otherwise the answer carries every
            # change of it, and a large commit is over the download limit.
            if request.headers["accept"] == "application/vnd.github.sha":
                return httpx.Response(200, text=commit or "")
            changes = "x" * (2 << 20)
            return httpx.Response(200, json={"sha": commit, "files": changes})
        folder, name = request.url.path.split("/")[-2:]
        found = files.get(f"{folder}/players" if "players" in name else folder)
        if found is None:
            return httpx.Response(404)
        return httpx.Response(200, content=found)

    return httpx.MockTransport(handler)
