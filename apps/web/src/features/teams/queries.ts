import { useQuery } from '@tanstack/react-query';
import { apiGet } from '../../lib/api';
import type { Filters } from '../dashboard/filters';

export function useTeams(search: string, filters: Filters) {
  const query = {
    search: search || undefined,
    league_id: filters.leagueId ?? undefined,
    season: filters.query.season,
    limit: 100,
  };
  return useQuery({
    queryKey: ['teams', query],
    queryFn: ({ signal }) => apiGet('/api/v1/teams', { query, signal }),
  });
}

export function useTeamSquad(id: number) {
  return useQuery({
    queryKey: ['team-squad', id],
    queryFn: ({ signal }) =>
      apiGet('/api/v1/teams/{team_id}/squad', { params: { team_id: id }, signal }),
  });
}

export function useTeamMetrics(id: number | null, query: Filters['query'], enabled: boolean) {
  return useQuery({
    queryKey: ['team-metrics', id, query],
    queryFn: ({ signal }) =>
      apiGet('/api/v1/teams/{team_id}/metrics', { params: { team_id: id! }, query, signal }),
    enabled: enabled && id !== null,
  });
}
