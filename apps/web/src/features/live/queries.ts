import { useQuery } from '@tanstack/react-query';
import { apiGet, type Schemas } from '../../lib/api';

/** The channel does not announce the worker, the quota or staleness: they are asked for. */
export const EVERY = 30_000;

/** The API is on this machine: it is worth asking even with the network down. */
const LOCAL = { networkMode: 'always', refetchOnMount: 'always' } as const;

export const boardKey = ['live', 'board'] as const;

export function useBoard() {
  return useQuery({
    queryKey: boardKey,
    queryFn: ({ signal }) => apiGet('/api/v1/live', { signal }),
    refetchInterval: EVERY,
    refetchOnWindowFocus: true,
    ...LOCAL,
  });
}

export const historyKey = (id: number) => ['live', 'history', id] as const;

/** Read whole through the cursor, and asked for like the board: a channel can go silent. */
export function useHistory(id: number) {
  return useQuery({
    queryKey: historyKey(id),
    queryFn: async ({ signal }) => {
      const items: Schemas['LiveStateItem'][] = [];
      let cursor: string | undefined;
      do {
        const page = await apiGet('/api/v1/fixtures/{fixture_id}/live', {
          params: { fixture_id: id },
          query: { limit: 100, cursor },
          signal,
        });
        items.push(...page.items);
        cursor = page.next_cursor ?? undefined;
      } while (cursor);
      return items;
    },
    refetchInterval: EVERY,
    ...LOCAL,
  });
}
