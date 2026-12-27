import { useInfiniteQuery, useQuery } from '@tanstack/react-query';
import { apiGet, type Schemas } from '../../lib/api';

export function useQuota() {
  return useQuery({
    queryKey: ['quota'],
    queryFn: ({ signal }) => apiGet('/api/v1/data/quota', { signal }),
  });
}

/** A few dozen league seasons: read them all. */
export function useCoverage() {
  return useQuery({
    queryKey: ['coverage'],
    queryFn: async ({ signal }) => {
      const read = (cursor?: string) =>
        apiGet('/api/v1/data/coverage', { query: { limit: 100, cursor }, signal });
      const first = await read();
      const items: Schemas['Coverage'][] = [...first.items];
      let cursor = first.next_cursor;
      while (cursor) {
        const page = await read(cursor);
        items.push(...page.items);
        cursor = page.next_cursor;
      }
      return { ...first, items };
    },
  });
}

export function useRuns(state: Schemas['RunState'] | undefined) {
  return useInfiniteQuery({
    queryKey: ['runs', state ?? null],
    queryFn: ({ pageParam, signal }) =>
      apiGet('/api/v1/data/runs', { query: { state, limit: 10, cursor: pageParam }, signal }),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  });
}

export const POLL_MS = 2000;

/** Asked again until the job ends or a request fails; leaving the page stops it too. */
export function useJob(id: string) {
  return useQuery({
    queryKey: ['job', id],
    queryFn: ({ signal }) =>
      apiGet('/api/v1/jobs/{job_id}', { params: { job_id: id }, signal }),
    staleTime: 0,
    refetchInterval: (query) => {
      const state = query.state.data?.state;
      return query.state.error || state === 'succeeded' || state === 'failed' ? false : POLL_MS;
    },
  });
}
