export type HealthStatus = 'ok' | 'unavailable';

export function parseHealth(value: unknown): HealthStatus {
  if (typeof value === 'object' && value !== null && 'status' in value &&
      value.status === 'ok') return 'ok';
  return 'unavailable';
}
