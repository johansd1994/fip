"""The link-players report: counts and a sample to review. Writes no database."""

import random
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from sqlalchemy import Connection, Engine

from src.adapters.db.dataset_import import Matches, calendar_team_links
from src.adapters.db.eda_queries import read_only
from src.adapters.db.player_link_queries import (
    existing_players,
    source_links,
    stored_fixtures,
    team_names,
)
from src.adapters.providers.eleven_footy import to_fixture
from src.config.settings import ROOT
from src.domain.fixtures import InvalidFixture
from src.domain.player_links import (
    Candidate,
    Decision,
    ExistingPlayer,
    SheetEntry,
    SourceMatch,
    build_candidates,
    link_players,
    pair_matches,
)

SAMPLE_DIR = ROOT / "artifacts" / "player_links"  # ignored by git


@dataclass(frozen=True)
class FootySources:
    matches: Matches
    sheets: list[SheetEntry]
    names: dict[int, tuple[str, str | None]]
    merges: dict[int, int]


@dataclass(frozen=True)
class LinkResult:
    players: dict[int, ExistingPlayer]
    candidates: dict[int, Candidate]
    decisions: list[Decision]
    covered: frozenset[int]  # fixtures that have a team sheet
    teams: dict[int, str]
    calendar_teams: int  # linked in memory only


def _source_matches(
    matches: Matches,
    seasons: set[str],
    teams: Mapping[str, int],
    leagues: Mapping[str, int],
) -> list[SourceMatch]:
    found = []
    for (code, season), rows in matches.items():
        if str(season) not in seasons or code not in leagues:
            continue
        for row in rows:
            try:
                f = to_fixture(row)
            except InvalidFixture:
                continue
            home = teams.get(f.home.external_id)
            away = teams.get(f.away.external_id)
            if home is not None and away is not None:
                found.append(
                    SourceMatch(
                        int(f.external_id),
                        leagues[code],
                        f.season_label,
                        home,
                        away,
                        f.kickoff_at,
                        f.stage,
                    )
                )
    return found


def _seasons(players: Sequence[ExistingPlayer]) -> set[str]:
    return {season for p in players for _, season in p.teams}


def _link(
    connection: Connection,
    players: Sequence[ExistingPlayer],
    sources: FootySources,
    codes: Mapping[str, int],
) -> LinkResult:
    links = source_links(connection)
    leagues = {c: links.leagues[c] for c in codes if c in links.leagues}
    calendar = calendar_team_links(connection, sources.matches, leagues)
    teams = links.teams | {e: found.team for e, found in calendar.items()}
    seasons = _seasons(players)
    pairs = pair_matches(
        _source_matches(sources.matches, seasons, teams, leagues),
        stored_fixtures(connection, seasons),
    )
    candidates = build_candidates(
        sources.sheets, sources.names, sources.merges, teams, pairs
    )
    return LinkResult(
        {p.player_id: p for p in players},
        {c.player_id: c for c in candidates},
        link_players(players, candidates, frozenset(teams.values())),
        frozenset(pairs[s.match_id] for s in sources.sheets if s.match_id in pairs),
        team_names(connection),
        len(calendar),
    )


def _cell(value: object) -> str:
    return str(value).replace("|", "/").replace("\n", " ")


_HEADER = (
    "Nuestro nombre",
    "Nombre en 11footy",
    "Equipo",
    "Temporada",
    "Método",
    "Bajas seguras (con planilla)",
    "Partidos jugados",
    "Convocatorias",
    "ID nuestro",
    "ID 11footy",
)


def _sample_row(result: LinkResult, decision: Decision) -> str:
    player = result.players[decision.player_id]
    assert decision.candidate_id is not None
    candidate = result.candidates[decision.candidate_id]
    teams = sorted(player.teams, key=lambda t: (t[1], result.teams[t[0]]))
    seasons = sorted({season for _, season in teams})
    values = (
        player.names[0],
        candidate.name,
        "; ".join(dict.fromkeys(result.teams[t] for t, _ in teams)),
        "; ".join(seasons),
        decision.method,
        f"{len(player.absences)} ({len(player.absences & result.covered)})",
        sum(candidate.appearances.get(s, 0) for s in seasons),
        sum(candidate.sheets.get(s, 0) for s in seasons),
        player.player_id,
        candidate.player_id,
    )
    return "| " + " | ".join(map(_cell, values)) + " |"


def _write_sample(result: LinkResult, size: int, seed: int, output: Path) -> int:
    linked = sorted(
        (d for d in result.decisions if d.reason is None), key=lambda d: d.player_id
    )
    chosen = random.Random(seed).sample(linked, min(size, len(linked)))
    lines = [
        f"# Muestra de {len(chosen)} uniones de {len(linked)} (semilla {seed})",
        "",
        "Ninguna unión está guardada. Datos de terceros: no copiar al repositorio.",
        "Partidos y convocatorias son de las temporadas indicadas, en las siete "
        "competiciones.",
        "",
        "| " + " | ".join(_HEADER) + " |",
        "|" + " --- |" * len(_HEADER),
        *(_sample_row(result, d) for d in chosen),
    ]
    output.write_text("\n".join(lines) + "\n", "utf-8")
    return len(chosen)


def _listed(values: Mapping[Any, int]) -> str:
    ordered = sorted(values.items(), key=lambda v: (-v[1], str(v[0])))
    return ", ".join(f"{k}: {n}" for k, n in ordered) or "ninguno"


def _print(result: LinkResult) -> None:
    decisions = result.decisions
    methods = Counter(d.method for d in decisions if d.reason is None)
    reasons = Counter(d.reason.value for d in decisions if d.reason is not None)
    unchecked = sum(
        1
        for d in decisions
        if d.reason is None
        and not result.players[d.player_id].absences & result.covered
    )
    print("Sólo informe: no se escribió nada en la base.")
    print(f"Jugadores: {len(decisions)}. Vinculados: {sum(methods.values())}.")
    print(f"Por método: {_listed(methods)}.")
    print(f"Sin vínculo por motivo: {_listed(reasons)}.")
    print(f"Vinculados sin ninguna baja que comprobar: {unchecked}.")
    print(f"Equipos vinculados sólo en memoria: {result.calendar_teams}.")


def stored_links(
    connection: Connection, sources: FootySources, codes: Mapping[str, int]
) -> list[Decision]:
    """The reviewed link rule over the stored players, with the sheets of the
    seasons they were seen in."""
    players = existing_players(connection)
    seasons = _seasons(players)
    seen = [s for s in sources.sheets if s.season in seasons]
    return _link(connection, players, replace(sources, sheets=seen), codes).decisions


def report_links(
    engine: Engine,
    read_sources: Callable[[set[str]], FootySources],
    codes: Mapping[str, int],
    size: int,
    seed: int,
    output: Path,
) -> LinkResult:
    with read_only(engine) as connection:
        players = existing_players(connection)
    sources = read_sources(_seasons(players))
    with read_only(engine) as connection:
        result = _link(connection, players, sources, codes)
    _print(result)
    written = _write_sample(result, size, seed, output)
    print(f"Muestra de {written} uniones en {output}")
    return result
