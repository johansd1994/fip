// Automated accessibility checks, run inside the page. They find what a machine can find;
// they say nothing about how a screen reader reads the screen.

/** Names, structure, labels and reachable scroll areas. Returns what is wrong. */
export function structure(): string[] {
  const found: string[] = [];
  const all = <E extends Element = HTMLElement>(selector: string, root: ParentNode = document) =>
    [...root.querySelectorAll<E>(selector)];
  const shown = (element: Element) =>
    element.getClientRects().length > 0 && getComputedStyle(element).visibility !== 'hidden';
  const say = (what: string, element?: Element) =>
    found.push(element ? `${what}: ${element.outerHTML.slice(0, 120)}` : what);
  const referenced = (element: Element, attribute: string) =>
    (element.getAttribute(attribute) ?? '').split(' ').filter(Boolean);
  const name = (element: Element): string =>
    (
      referenced(element, 'aria-labelledby').map((id) => document.getElementById(id)?.textContent).join(' ') ||
      element.getAttribute('aria-label') ||
      [...((element as HTMLInputElement).labels ?? [])].map((label) => label.textContent).join(' ') ||
      (element.matches('input, select') ? '' : element.textContent) ||
      element.getAttribute('title') ||
      ''
    ).trim();

  if (document.documentElement.lang !== 'es') say('lang is not es');
  if (!document.title.endsWith(' · FIP')) say(`title: ${document.title}`);
  if (all('main').length !== 1) say('there must be one main');
  if (all('h1').length !== 1) say(`h1 count: ${all('h1').length}`);
  let level = 0;
  for (const heading of all('h1, h2, h3, h4, h5, h6').filter(shown)) {
    const next = Number(heading.tagName[1]);
    if (next > level + 1) say(`heading level ${level} to ${next}`, heading);
    level = next;
  }
  for (const control of all('a[href], button, input, select, textarea, summary, [tabindex="0"], [role="img"]')) {
    if (shown(control) && !name(control)) say('no accessible name', control);
  }
  for (const box of all('[tabindex="0"]')) {
    if (!box.getAttribute('role')) say('focusable area without a role', box);
  }
  for (const nav of all('nav')) if (!nav.getAttribute('aria-label')) say('unnamed nav', nav);
  for (const table of all('table')) {
    if (!table.getAttribute('aria-label') && !table.querySelector('caption')) say('unnamed table', table);
    if (!table.querySelector('th')) say('table without headers', table);
    for (const cell of all('thead th', table)) if (cell.getAttribute('scope') !== 'col') say('column header without scope', cell);
    for (const cell of all('tbody th', table)) if (cell.getAttribute('scope') !== 'row') say('row header without scope', cell);
  }
  const ids = all('[id]').map((element) => element.id);
  for (const id of new Set(ids.filter((id, index) => ids.indexOf(id) !== index))) say(`repeated id ${id}`);
  for (const attribute of ['aria-labelledby', 'aria-describedby', 'aria-controls']) {
    for (const element of all(`[${attribute}]`)) {
      if (referenced(element, attribute).some((id) => !document.getElementById(id))) say(`broken ${attribute}`, element);
    }
  }
  // What scrolls has to be reachable with the keyboard: itself or something inside.
  for (const box of all('*').filter(shown)) {
    const style = getComputedStyle(box);
    const scrolls =
      (/auto|scroll/.test(style.overflowX) && box.scrollWidth > box.clientWidth + 1) ||
      (/auto|scroll/.test(style.overflowY) && box.scrollHeight > box.clientHeight + 1);
    if (scrolls && box.tabIndex !== 0 && !box.querySelector('a[href], button, input, select')) {
      say('scroll area out of keyboard reach', box);
    }
  }
  return found;
}

/**
 * WCAG 2.5.8: a target is 24 by 24 px, or has that much room around it. Links inside a
 * sentence are exempt.
 */
export function targets(): string[] {
  // The part of the box its scrolling ancestors let be seen; null when none of it.
  const seen = (element: Element) => {
    let { left, top, right, bottom } = element.getBoundingClientRect();
    for (let box = element.parentElement; box; box = box.parentElement) {
      if (getComputedStyle(box).overflow === 'visible') continue;
      const limit = box.getBoundingClientRect();
      [left, top] = [Math.max(left, limit.left), Math.max(top, limit.top)];
      [right, bottom] = [Math.min(right, limit.right), Math.min(bottom, limit.bottom)];
    }
    return right > left && bottom > top ? new DOMRect(left, top, right - left, bottom - top) : null;
  };
  const found = [...document.querySelectorAll<HTMLElement>('a[href], button, input, select, summary')]
    .filter((element) => !element.matches('.skip') && seen(element))
    .map((element) => ({ element, box: seen(element)! }));
  const inSentence = (element: Element) =>
    element.matches('a') &&
    getComputedStyle(element).display === 'inline' &&
    element.parentElement!.textContent!.trim() !== element.textContent!.trim();
  return found
    .filter(({ box }) => box.width < 24 || box.height < 24)
    .filter(({ element }) => !inSentence(element))
    .filter(({ element, box }) => {
      const x = box.x + box.width / 2;
      const y = box.y + box.height / 2;
      return found.some(({ element: other, box: near }) => {
        if (other === element || element.contains(other) || other.contains(element)) return false;
        const dx = Math.max(near.x - x, 0, x - near.right);
        const dy = Math.max(near.y - y, 0, y - near.bottom);
        return Math.hypot(dx, dy) < 12;
      });
    })
    .map(({ element, box }) => `${Math.round(box.width)}x${Math.round(box.height)} ${element.outerHTML.slice(0, 100)}`);
}

export type Contrast = { ratio: number; needed: number; what: string };

/** Contrast of the visible text and of the borders that delimit controls. */
export function contrast(): { text: Contrast[]; borders: Contrast[] } {
  type Color = [number, number, number, number];
  const parse = (value: string): Color => {
    const numbers = value.match(/[\d.]+/g)!.map(Number);
    // color-mix() computes to color(srgb r g b) with channels from 0 to 1.
    const scale = value.startsWith('color(') ? 255 : 1;
    const [r, g, b, alpha = 1] = numbers;
    return [r * scale, g * scale, b * scale, alpha];
  };
  /** What is seen when a colour, maybe translucent, is painted on an opaque one. */
  const over = ([r, g, b, alpha]: Color, below: Color): Color => {
    const mix = (top: number, bottom: number) => top * alpha + bottom * (1 - alpha);
    return [mix(r, below[0]), mix(g, below[1]), mix(b, below[2]), 1];
  };
  // Every layer down to the first opaque one; the browser paints on white below them all.
  const background = (element: Element | null): Color => {
    if (!element) return [255, 255, 255, 1];
    const color = parse(getComputedStyle(element).backgroundColor);
    return color[3] === 1 ? color : over(color, background(element.parentElement));
  };
  const luminance = ([r, g, b]: Color) => {
    const channel = (value: number) =>
      value / 255 <= 0.04045 ? value / 255 / 12.92 : ((value / 255 + 0.055) / 1.055) ** 2.4;
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b);
  };
  const ratio = (color: Color, below: Color) => {
    const [high, low] = [luminance(over(color, below)), luminance(below)].sort((x, y) => y - x);
    return Math.round(((high + 0.05) / (low + 0.05)) * 100) / 100;
  };
  const shown = (element: Element) =>
    element.getClientRects().length > 0 && !element.closest('.hidden, .skip, :disabled, [aria-hidden="true"]');
  const text: Contrast[] = [];
  for (const element of document.body.querySelectorAll('*')) {
    const own = [...element.childNodes].some((node) => node.nodeType === 3 && node.textContent!.trim());
    if (!own || !shown(element) || element.closest('option, svg')) continue;
    const style = getComputedStyle(element);
    const size = parseFloat(style.fontSize);
    const large = size >= 24 || (size >= 18.66 && Number(style.fontWeight) >= 700);
    text.push({
      ratio: ratio(parse(style.color), background(element)),
      needed: large ? 3 : 4.5,
      what: element.textContent!.trim().slice(0, 40),
    });
  }
  const borders = [...document.querySelectorAll('button, input, select')].filter(shown).map((element) => ({
    // Against what surrounds the control, which is what delimits it.
    ratio: ratio(parse(getComputedStyle(element).borderTopColor), background(element.parentElement)),
    needed: 3,
    what: element.outerHTML.slice(0, 80),
  }));
  return { text, borders };
}
