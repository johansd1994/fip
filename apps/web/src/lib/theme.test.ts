import { expect, test, vi } from 'vitest';
import { applyTheme, initialTheme } from './theme';

const prefersLight = (light: boolean) =>
  vi.stubGlobal('matchMedia', () => ({ matches: light }));

test('follows the system until a theme is chosen, then remembers it', () => {
  prefersLight(true);
  expect(initialTheme()).toBe('light');
  prefersLight(false);
  expect(initialTheme()).toBe('dark');
  applyTheme('light');
  expect(document.documentElement.dataset.theme).toBe('light');
  // Applying alone does not choose: the system still rules.
  expect(initialTheme()).toBe('dark');
  applyTheme('light', true);
  expect(initialTheme()).toBe('light');
});

test('works without storage', () => {
  vi.stubGlobal('localStorage', {
    getItem: () => { throw new Error('denied'); },
    setItem: () => { throw new Error('denied'); },
  });
  prefersLight(false);
  expect(() => applyTheme('light', true)).not.toThrow();
  expect(initialTheme()).toBe('dark');
});
