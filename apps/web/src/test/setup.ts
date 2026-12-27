import { cleanup, configure } from '@testing-library/react';
import { afterEach, vi } from 'vitest';

// The first test of a file also loads its route; on a busy machine that takes
// longer than the default second.
configure({ asyncUtilTimeout: 4000 });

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
