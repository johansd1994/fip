export type Theme = 'dark' | 'light';
const KEY = 'fip-theme';

// Storage may be denied; a preference is not worth a broken page.
export function stored(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

export function store(key: string, value: string): void {
  try {
    localStorage.setItem(key, value);
  } catch {
    // Kept only for this visit.
  }
}

export function initialTheme(): Theme {
  const saved = stored(KEY);
  if (saved === 'dark' || saved === 'light') return saved;
  return window.matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark';
}

export function applyTheme(theme: Theme, chosen = false): void {
  document.documentElement.dataset.theme = theme;
  if (chosen) store(KEY, theme);
}
