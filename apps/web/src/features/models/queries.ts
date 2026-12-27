import { useQueries, useQuery } from '@tanstack/react-query';
import { apiGet } from '../../lib/api';

export function useModelMetrics(ids: string[]) {
  return useQueries({
    queries: ids.map((id) => ({
      queryKey: ['model-metrics', id],
      queryFn: ({ signal }: { signal: AbortSignal }) =>
        apiGet('/api/v1/models/{model_version}/metrics', { params: { model_version: id }, signal }),
    })),
  });
}

export function useCalibration(id: string, split: 'validation' | 'test') {
  return useQuery({
    queryKey: ['calibration', id, split],
    queryFn: ({ signal }) =>
      apiGet('/api/v1/models/{model_version}/calibration', {
        params: { model_version: id },
        query: { split },
        signal,
      }),
  });
}
