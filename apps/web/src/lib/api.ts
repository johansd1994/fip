import type { components, paths } from './api-types';

export type Schemas = components['schemas'];
type GetPath = {
  [P in keyof paths]: paths[P] extends { get: { responses: { 200: unknown } } } ? P : never;
}[keyof paths];
type Parameters<P extends GetPath> = paths[P]['get'] extends { parameters: infer Found }
  ? Found
  : never;
type Answer<P extends GetPath> = paths[P]['get'] extends {
  responses: { 200: { content: { 'application/json': infer Body } } };
}
  ? Body
  : never;

export class ApiError extends Error {
  constructor(
    readonly status: number, // 0: no answer at all
    readonly code: string,
    message: string,
    readonly requestId: string | null,
    readonly details: Record<string, unknown> = {},
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

type Options<P extends GetPath> = {
  params?: Parameters<P> extends { path?: infer Path } ? Path : never;
  query?: Parameters<P> extends { query?: infer Query } ? Query : never;
  signal?: AbortSignal;
};

/** GET a path of the local API. Always relative: the browser talks to its own origin. */
export async function apiGet<P extends GetPath>(path: P, options: Options<P>): Promise<Answer<P>> {
  const params = (options.params ?? {}) as Record<string, unknown>;
  const query = new URLSearchParams();
  for (const [name, value] of Object.entries(options.query ?? {})) {
    if (value !== undefined && value !== null) query.set(name, String(value));
  }
  const url = path.replace(/\{(\w+)\}/g, (_, name: string) =>
    encodeURIComponent(String(params[name])),
  );
  return request(query.size ? `${url}?${query}` : url, {
    headers: { Accept: 'application/json' },
    signal: options.signal,
  });
}

/** The only write of the API: enqueue a local job. The browser adds Origin itself. */
export function createJob(job: Schemas['JobRequest']): Promise<Schemas['JobAccepted']> {
  return request('/api/v1/jobs', {
    method: 'POST',
    headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
    body: JSON.stringify(job),
  });
}

async function request<Answer>(url: string, init: RequestInit): Promise<Answer> {
  let response: Response;
  let body: unknown;
  try {
    response = await fetch(url, init);
    body = await response.json().catch((error: unknown) => {
      if (error instanceof SyntaxError) return null;
      throw error;
    });
  } catch (error) {
    if (init.signal?.aborted) throw error;
    throw new ApiError(0, 'network_error', 'No se pudo conectar con la API local.', null);
  }
  if (response.ok && body !== null) return body as Answer;
  const found = (body as Partial<Schemas['ErrorEnvelope']> | null)?.error;
  throw new ApiError(
    response.status,
    found?.code ?? 'unreachable',
    found?.message ?? 'La API local no respondió como se esperaba.',
    found?.request_id ?? response.headers.get('X-Request-ID'),
    found?.details,
  );
}
