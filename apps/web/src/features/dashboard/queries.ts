import { useInfiniteQuery, useQuery } from '@tanstack/react-query';
import { apiGet } from '../../lib/api';
import type { Filters, League } from './filters';

const PAGE = 25;

export function useLeagues() {
  return useQuery({
    queryKey: ['leagues'],
    queryFn: async ({ signal }) => {
      const leagues: League[] = [];
      let cursor: string | undefined;
      do {
        const page = await apiGet('/api/v1/leagues', { query: { limit: 100, cursor }, signal });
        leagues.push(...page.items);
        cursor = page.next_cursor ?? undefined;
      } while (cursor);
      return leagues;
    },
  });
}

export function useLeagueMetrics(leagueId: number, query: Filters['query']) {
  return useQuery({
    queryKey: ['league-metrics', leagueId, query],
    queryFn: ({ signal }) =>
      apiGet('/api/v1/leagues/{league_id}/metrics', {
        params: { league_id: leagueId },
        query,
        signal,
      }),
  });
}

// The filters are the key, so a cursor never outlives the filters that issued it.
export function useFixtures(leagueId: number | null, query: Filters['query']) {
  return useInfiniteQuery({
    queryKey: ['fixtures', leagueId, query],
    queryFn: ({ pageParam, signal }) =>
      apiGet('/api/v1/fixtures', {
        query: { ...query, league_id: leagueId ?? undefined, limit: PAGE, cursor: pageParam },
        signal,
      }),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  });
}
