import { expect, test } from 'vitest';
import { failure, stubApi } from '../test/api';
import { ApiError, apiGet } from './api';
import { shouldRetry } from './query';

test('builds relative URLs and skips empty parameters', async () => {
  const api = stubApi();
  await apiGet('/api/v1/leagues/{league_id}/metrics', {
    params: { league_id: 1 },
    query: { season: '2024', from: undefined, to: null },
  });
  expect(api.calls[0].pathname + api.calls[0].search).toBe('/api/v1/leagues/1/metrics?season=2024');
});

test('turns the error envelope into an ApiError', async () => {
  stubApi(() => failure(503, 'database_unavailable', 'req-42'));
  const error = await apiGet('/api/v1/leagues', {}).catch((found: unknown) => found);
  expect(error).toBeInstanceOf(ApiError);
  expect(error).toMatchObject({
    status: 503,
    code: 'database_unavailable',
    message: 'Fallo sintético database_unavailable.',
    requestId: 'req-42',
    details: {},
  });
});

test('keeps the request id of an answer without the envelope', async () => {
  stubApi(() => ({ status: 500, body: 'proxy', headers: { 'X-Request-ID': 'req-header' } }));
  await expect(apiGet('/api/v1/leagues', {})).rejects.toMatchObject({
    code: 'unreachable',
    requestId: 'req-header',
  });
});

test('reports a network failure and lets an abort through', async () => {
  stubApi(() => Promise.reject(new TypeError('connection refused')));
  await expect(apiGet('/api/v1/leagues', {})).rejects.toMatchObject({
    code: 'network_error',
    requestId: null,
  });
  const abort = new AbortController();
  abort.abort();
  stubApi();
  await expect(apiGet('/api/v1/leagues', { signal: abort.signal })).rejects.toMatchObject({
    name: 'AbortError',
  });
});

test('never retries a 4xx and stops after two retries', () => {
  const error = (status: number) => new ApiError(status, 'x', 'x', null);
  for (const status of [400, 404, 422, 429]) expect(shouldRetry(0, error(status))).toBe(false);
  expect(shouldRetry(0, error(503))).toBe(true);
  expect(shouldRetry(1, error(0))).toBe(true);
  expect(shouldRetry(2, error(503))).toBe(false);
});
