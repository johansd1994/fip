import { expect, type Page } from '@playwright/test';

const table = (page: Page, name: string | RegExp) => expect(page.getByRole('table', { name })).toBeVisible();
const chart = (page: Page) => expect(page.getByRole('img').locator('svg')).toBeVisible();

/** Every screen, with what has to be there before it can be looked at. */
export const SCREENS: { name: string; path: string; ready: (page: Page) => Promise<unknown> }[] = [
  {
    name: 'inicio',
    path: '/dashboard?league=1',
    ready: async (page) => {
      await table(page, 'Partidos');
      await expect(page.getByRole('group', { name: 'Goles', exact: true })).toBeVisible();
    },
  },
  {
    name: 'partido',
    path: '/fixtures/1',
    ready: async (page) => {
      await table(page, /^Probabilidad de cada marcador/);
      await table(page, 'Lesiones y dudas');
      await table(page, 'Eventos');
      await table(page, 'Estadísticas por equipo');
    },
  },
  {
    name: 'predicciones',
    path: '/predictions',
    ready: async (page) => {
      await expect(page.getByRole('article')).toHaveCount(4);
      await table(page, 'Aciertos y errores de las predicciones');
      await table(page, 'Errores de los pronósticos de tarjetas');
    },
  },
  {
    name: 'equipos',
    path: '/teams?team=10&vs=11',
    ready: async (page) => {
      await table(page, 'Indicadores de Atlético Inventado');
      await table(page, 'Partidos de Deportivo Ficticio');
      await table(page, 'Plantilla actual de Atlético Inventado');
      await chart(page);
    },
  },
  {
    name: 'jugadores',
    path: '/players?q=inventado&player=1',
    ready: async (page) => {
      await expect(page.getByRole('list', { name: 'Jugadores encontrados' })).toBeVisible();
      await table(page, 'Estadísticas del jugador');
    },
  },
  {
    name: 'modelos',
    path: '/models',
    ready: async (page) => {
      await table(page, /^Calibración de/);
      await expect(page.getByRole('img').locator('svg')).toHaveCount(2);
      await expect(page.getByText(/^Cargando/)).toHaveCount(0);
    },
  },
  {
    name: 'datos',
    path: '/data',
    ready: async (page) => {
      await table(page, 'Cuota del proveedor');
      await table(page, 'Cobertura');
      await table(page, 'Ingestas');
    },
  },
  {
    name: 'en vivo',
    path: '/live?match=1',
    ready: async (page) => {
      await expect(page.getByRole('article')).toHaveCount(4);
      await table(page, /^Cada cambio observado/);
      await chart(page);
    },
  },
  {
    name: 'no encontrada',
    path: '/nada',
    ready: (page) => expect(page.getByRole('heading', { name: 'Página no encontrada' })).toBeVisible(),
  },
];
