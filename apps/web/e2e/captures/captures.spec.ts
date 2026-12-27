// Public screenshots. Synthetic data only, and each image says so.
import { test } from '../fixtures.ts';
import { SCREENS } from '../screens.ts';

const OUT = '../../../../docs/sprints/08-frontend-dashboards/captures';
const HEIGHT = { 360: 780, 768: 960, 1440: 900 };

// The last field scrolls to a section, to show what is below the first view.
const SHOTS: [screen: string, width: keyof typeof HEIGHT, theme: 'dark' | 'light', at?: string][] = [
  ['inicio', 1440, 'dark'],
  ['inicio', 1440, 'light'],
  ['inicio', 360, 'dark'],
  ['partido', 1440, 'dark', 'Matriz de marcadores'],
  ['partido', 360, 'light'],
  ['equipos', 1440, 'light', 'Evolución'],
  ['jugadores', 768, 'light'],
  ['modelos', 1440, 'dark', 'Calibración'],
  ['modelos', 768, 'light'],
  ['datos', 768, 'dark'],
];

for (const [name, width, theme, at] of SHOTS) {
  test(`${name}, ${width} px, ${theme}`, async ({ page }, info) => {
    await page.setViewportSize({ width, height: HEIGHT[width] });
    await page.emulateMedia({ colorScheme: theme, reducedMotion: 'reduce' });
    const screen = SCREENS.find((found) => found.name === name)!;
    await page.goto(screen.path);
    await screen.ready(page);
    await page.evaluate(() => {
      const label = document.createElement('p');
      label.textContent = 'DATOS SINTÉTICOS DE PRUEBA: equipos, jugadores y cifras inventados';
      label.style.cssText =
        'position:fixed;inset:0 0 auto;z-index:9;margin:0;padding:6px 12px;text-align:center;font-weight:700;font-size:12px;background:var(--warning);color:var(--canvas)';
      document.body.prepend(label);
      // Room for the label, which stays on screen wherever the page is scrolled.
      document.body.style.paddingTop = `${label.offsetHeight}px`;
    });
    if (at) await page.getByRole('heading', { name: at, exact: true }).evaluate((element) => {
      element.scrollIntoView();
      window.scrollBy(0, -56);
    });
    await page.screenshot({ path: `${info.config.rootDir}/${OUT}/${name}-${width}-${theme}.png` });
  });
}
