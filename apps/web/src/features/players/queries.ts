import { useInfiniteQuery, useQuery } from '@tanstack/react-query';
import { apiGet } from '../../lib/api';
import type { Filters } from '../dashboard/filters';

export const MIN_SEARCH = 2;

/** Keyed by the text: an answer to an older search never replaces a newer one. */
export function usePlayers(search: string) {
  return useInfiniteQuery({
    queryKey: ['players', search],
    queryFn: ({ pageParam, signal }) =>
      apiGet('/api/v1/players', { query: { search, limit: 20, cursor: pageParam }, signal }),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (last) => last.next_cursor ?? undefined,
    enabled: search.length >= MIN_SEARCH,
  });
}

export function usePlayerMetrics(id: number, query: Filters['query']) {
  return useQuery({
    queryKey: ['player-metrics', id, query],
    queryFn: ({ signal }) =>
      apiGet('/api/v1/players/{player_id}/metrics', { params: { player_id: id }, query, signal }),
  });
}
