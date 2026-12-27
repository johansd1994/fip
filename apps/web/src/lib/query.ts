import { QueryClient } from '@tanstack/react-query';
import { ApiError } from './api';

/** A 4xx answers the same every time; anything else gets two more tries. */
export function shouldRetry(failures: number, error: unknown): boolean {
  if (error instanceof ApiError && error.status >= 400 && error.status < 500) return false;
  return failures < 2;
}

export function createQueryClient(options: { retryDelay?: number } = {}): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: { retry: shouldRetry, staleTime: 60_000, refetchOnWindowFocus: false, ...options },
    },
  });
}
