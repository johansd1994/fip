import { useQuery } from '@tanstack/react-query';
import { apiGet, type Schemas } from '../../lib/api';

export function useFixture(id: number) {
  return useQuery({
    queryKey: ['fixture', id],
    queryFn: ({ signal }) =>
      apiGet('/api/v1/fixtures/{fixture_id}', { params: { fixture_id: id }, signal }),
  });
}

/** Without a version the API answers with the champion's. */
export function usePrediction(id: number, version?: string) {
  return useQuery({
    queryKey: ['prediction', id, version ?? null],
    queryFn: ({ signal }) =>
      apiGet('/api/v1/fixtures/{fixture_id}/predictions', {
        params: { fixture_id: id },
        query: { model_version: version },
        signal,
      }),
  });
}

export function useModels() {
  return useQuery({
    queryKey: ['models'],
    queryFn: async ({ signal }) => {
      const items: Schemas['Model'][] = [];
      let meta: Pick<Schemas['ModelCollection'], 'source' | 'as_of' | 'freshness'> | undefined;
      let cursor: string | undefined;
      do {
        const page = await apiGet('/api/v1/models', { query: { limit: 100, cursor }, signal });
        items.push(...page.items);
        meta = page;
        cursor = page.next_cursor ?? undefined;
      } while (cursor);
      const { source, as_of, freshness } = meta!;
      return { items, source, as_of, freshness };
    },
  });
}

export function useInjuries(id: number) {
  return useQuery({
    queryKey: ['injuries', id],
    queryFn: ({ signal }) =>
      apiGet('/api/v1/fixtures/{fixture_id}/injuries', { params: { fixture_id: id }, signal }),
  });
}

export function useStatistics(id: number) {
  return useQuery({
    queryKey: ['statistics', id],
    queryFn: ({ signal }) =>
      apiGet('/api/v1/fixtures/{fixture_id}/statistics', { params: { fixture_id: id }, signal }),
  });
}

export function useEvents(id: number) {
  return useQuery({
    queryKey: ['events', id],
    queryFn: async ({ signal }) => {
      const read = (cursor?: string) =>
        apiGet('/api/v1/fixtures/{fixture_id}/events', {
          params: { fixture_id: id },
          query: { limit: 100, cursor },
          signal,
        });
      const first = await read();
      // A match has a few dozen events: read them all instead of paging them.
      const items = first.items && [...first.items];
      let cursor = first.next_cursor;
      while (items && cursor) {
        const page = await read(cursor);
        items.push(...(page.items ?? []));
        cursor = page.next_cursor;
      }
      return { ...first, items };
    },
  });
}
