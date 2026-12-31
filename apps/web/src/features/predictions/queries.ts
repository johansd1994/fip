import { useQuery } from '@tanstack/react-query';
import { apiGet, type Schemas } from '../../lib/api';

export function useUpcoming(leagueId: number | null) {
  return useQuery({
    queryKey: ['upcoming', leagueId],
    queryFn: async ({ signal }) => {
      const items: Schemas['UpcomingFixture'][] = [];
      let first: Schemas['UpcomingCollection'] | undefined;
      let cursor: string | undefined;
      // A week of matches: read it whole, so that no day is shown cut in half.
      do {
        const page = await apiGet('/api/v1/predictions/upcoming', {
          query: { league: leagueId ?? undefined, limit: 100, cursor },
          signal,
        });
        items.push(...page.items);
        first ??= page;
        cursor = page.next_cursor ?? undefined;
      } while (cursor);
      return { ...first!, items };
    },
    // A match leaves the list when it starts, so an open page has to ask again.
    refetchInterval: 60_000,
    refetchOnMount: 'always',
    refetchOnWindowFocus: true,
  });
}

export function useCardPerformance() {
  return useQuery({
    queryKey: ['card-performance'],
    queryFn: ({ signal }) => apiGet('/api/v1/predictions/cards/performance', { signal }),
  });
}

export function usePerformance() {
  return useQuery({
    queryKey: ['performance'],
    queryFn: ({ signal }) => apiGet('/api/v1/predictions/performance', { signal }),
  });
}
