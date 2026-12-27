import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import { expect, test } from 'vitest';
import { renderApp, stubApi } from '../test/api';

test('the root redirects to the dashboard and sets the page title', async () => {
  stubApi();
  const router = renderApp('/');
  expect(await screen.findByRole('heading', { level: 1, name: 'Inicio' })).toBeTruthy();
  expect(router.state.location.pathname).toBe('/dashboard');
  expect(document.title).toBe('Inicio · FIP');
});

test.each([
  ['/fixtures/5', 'Partido', 'Llega en una entrega posterior de este sprint'],
  ['/teams', 'Equipos', 'Llega en una entrega posterior de este sprint'],
  ['/players', 'Jugadores', 'Llega en una entrega posterior de este sprint'],
  ['/models', 'Modelos', 'Llega en una entrega posterior de este sprint'],
  ['/data', 'Datos', 'Llega en una entrega posterior de este sprint'],
  ['/live', 'En vivo', 'Disponible en el Sprint 09'],
  ['/graphs', 'Grafos', 'Disponible en el Sprint 10'],
])('%s says it is not there yet and asks nothing', async (path, title, message) => {
  const api = stubApi();
  renderApp(path);
  expect(await screen.findByRole('heading', { level: 1, name: title })).toBeTruthy();
  expect(screen.getByText(message)).toBeTruthy();
  expect(api.calls).toEqual([]);
});

test('an unknown path shows the not-found page', async () => {
  stubApi();
  renderApp('/nada');
  expect(await screen.findByRole('heading', { level: 1, name: 'Página no encontrada' })).toBeTruthy();
});

test('a render failure stays inside the layout', async () => {
  // A payload that breaks the contract makes the page throw while rendering.
  stubApi((url) => (url.pathname === '/api/v1/leagues' ? { body: { items: [{ id: 1, name: 'x', seasons: null }], next_cursor: null } } : undefined));
  renderApp();
  expect(await screen.findByRole('heading', { name: 'No se pudo mostrar la página' })).toBeTruthy();
  expect(screen.getByRole('navigation', { name: 'Principal' })).toBeTruthy();
});

test('navigation moves focus to the content and offers a skip link', async () => {
  stubApi();
  renderApp();
  await screen.findByRole('heading', { level: 1, name: 'Inicio' });
  const main = screen.getByRole('main');
  expect(screen.getByRole('link', { name: 'Saltar al contenido' }).getAttribute('href')).toBe('#contenido');
  expect(document.activeElement).not.toBe(main);
  const nav = screen.getByRole('navigation', { name: 'Principal' });
  fireEvent.click(within(nav).getByRole('link', { name: 'Equipos' }));
  await screen.findByRole('heading', { level: 1, name: 'Equipos' });
  await waitFor(() => expect(document.activeElement).toBe(main));
  expect(document.title).toBe('Equipos · FIP');
});

test('the theme button switches and remembers', async () => {
  stubApi();
  renderApp('/teams');
  fireEvent.click(await screen.findByRole('button', { name: 'Usar tema claro' }));
  expect(document.documentElement.dataset.theme).toBe('light');
  expect(localStorage.getItem('fip-theme')).toBe('light');
  expect(screen.getByRole('button', { name: 'Usar tema oscuro' })).toBeTruthy();
});

test('the menu opens, closes with Escape and after choosing', async () => {
  stubApi();
  renderApp('/teams');
  const menu = await screen.findByRole('button', { name: 'Menú' });
  expect(menu.getAttribute('aria-expanded')).toBe('false');
  fireEvent.click(menu);
  expect(menu.getAttribute('aria-expanded')).toBe('true');
  fireEvent.keyDown(document, { key: 'Escape' });
  expect(menu.getAttribute('aria-expanded')).toBe('false');
  fireEvent.click(menu);
  fireEvent.click(screen.getByRole('link', { name: 'Datos' }));
  await screen.findByRole('heading', { level: 1, name: 'Datos' });
  expect(menu.getAttribute('aria-expanded')).toBe('false');
});

test('the sidebar collapses and stays collapsed', async () => {
  stubApi();
  renderApp('/teams');
  const button = await screen.findByRole('button', { name: 'Contraer menú lateral' });
  fireEvent.click(button);
  expect(button.getAttribute('aria-pressed')).toBe('true');
  expect(localStorage.getItem('fip-sidebar')).toBe('collapsed');
});
