import { cleanup } from '@testing-library/react';
import { afterEach, vi } from 'vitest';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  localStorage.clear();
  delete document.documentElement.dataset.theme;
});

// jsdom implements neither.
window.scrollTo = () => {};
window.matchMedia ??= (query: string) =>
  ({ matches: false, media: query }) as MediaQueryList;
