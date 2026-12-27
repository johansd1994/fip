import type { Schemas } from '../../lib/api';
import { dayEnd, dayStart } from '../../lib/format';

export type League = Schemas['League'];
export const ALL_SEASONS = 'all';

/** Seasons that hold at least one match, latest first. */
export function seasonsWithMatches(leagues: League[], leagueId: number | null): string[] {
  const found = leagues
    .filter((league) => leagueId === null || league.id === leagueId)
    .flatMap((league) => league.seasons)
    .filter((season) => season.fixtures > 0)
    .map((season) => season.season);
  return [...new Set(found)].sort().reverse();
}

/** The filters as written in the URL, resolved against what the API holds. */
export function readFilters(search: URLSearchParams, leagues: League[], allByDefault = false) {
  const id = Number(search.get('league'));
  // An id nothing answers to would filter while the selector shows every league.
  const leagueId = leagues.some((league) => league.id === id) ? id : null;
  const seasons = seasonsWithMatches(leagues, leagueId);
  const season = search.get('season') ?? (allByDefault ? undefined : seasons[0]) ?? ALL_SEASONS;
  const from = search.get('from') ?? '';
  const to = search.get('to') ?? '';
  const start = from ? dayStart(from) : null;
  const end = to ? dayEnd(to) : null;
  let problem: string | null = null;
  if ((from && !start) || (to && !end)) problem = 'Una de las fechas no es válida.';
  else if (start && end && start > end) problem = 'La fecha «Desde» es posterior a «Hasta».';
  const query = {
    season: season === ALL_SEASONS ? undefined : season,
    from: start ?? undefined,
    to: end ?? undefined,
  };
  return { leagueId, season, seasons, from, to, problem, query };
}

export type Filters = ReturnType<typeof readFilters>;
