import { cleanup, configure } from '@testing-library/react';
import { afterEach, vi } from 'vitest';

// The first test of a file also loads its route, and each query that finds nothing
// yet can take half a second: several times that on a busy machine.
configure({ asyncUtilTimeout: 12_000 });

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  localStorage.clear();
  delete document.documentElement.dataset.theme;
});

// jsdom implements none of these.
window.ResizeObserver ??= class {
  observe() {}
  unobserve() {}
  disconnect() {}
};
window.scrollTo = () => {};
window.matchMedia ??= (query: string) =>
  ({ matches: false, media: query }) as MediaQueryList;
