import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import { beforeEach, expect, test, vi } from 'vitest';
import { failure, renderApp, stubApi, type Handler } from '../../test/api';
import * as synthetic from '../../test/models';

const drawn = vi.hoisted(() => ({ options: [] as any[] }));
vi.mock('../../components/chart/echarts', () => ({
  init: () => ({
    setOption: (option: any) => drawn.options.push(option),
    resize: () => {},
    dispose: () => {},
  }),
}));

beforeEach(() => {
  drawn.options.length = 0;
});

const stub = (handler: Handler = () => undefined) =>
  stubApi((url) => handler(url) ?? synthetic.modelReplies(url));
const rowsOf = (table: HTMLElement) =>
  within(table).getAllByRole('row').map((row) => [...row.children].map((cell) => cell.textContent));
const table = (name: string | RegExp) => screen.findByRole('table', { name });
const select = (name: string) => screen.getByRole('combobox', { name }) as HTMLSelectElement;
const choose = (name: string, value: string) => fireEvent.change(select(name), { target: { value } });
const chartOf = (kind: 'comparison' | 'calibration') =>
  [...drawn.options]
    .reverse()
    .find((option) => (option.yAxis.type === 'category') === (kind === 'comparison'));

const M0 = 'M0 · frecuencias';
const M1 = 'M1 · Elo';
const M2 = 'M2 · Poisson';

test('the versions table shows state, rule and both LogLoss with their n', async () => {
  stub();
  renderApp('/models');
  expect(rowsOf(await table('Versiones evaluadas'))).toEqual([
    ['Modelo', 'Estado', 'Elegido por la regla', 'LogLoss en validación [IC 95 %]', 'LogLoss en test [IC 95 %]'],
    [M0, 'Candidato', 'No', '1,0700 [1,0600; 1,0800]n = 1.000', '1,0800 [1,0700; 1,0900]n = 1.000'],
    [M1, 'Campeón', 'Sí', '0,9800 [0,9600; 1,0000]n = 1.000', '0,9900 [0,9700; 1,0100]n = 1.000'],
    [M2, 'Candidato', 'No', '0,9810 [0,9610; 1,0010]n = 1.000', '0,9850 [0,9650; 1,0050]n = 1.000'],
  ]);
  expect(document.title).toBe('Modelos · FIP');
  // A version without a test evaluation is listed apart, never compared on test.
  expect(rowsOf(await table('Otras versiones registradas'))[1].slice(0, 2)).toEqual([M1, 'm1-old']);
});

test('validation is the default and test is never mixed with it', async () => {
  stub();
  renderApp('/models');
  const validation = await table('Comparación: LogLoss, Validación (2023/24), Todas las ligas');
  await waitFor(() => expect(rowsOf(validation)).toHaveLength(4));
  expect(rowsOf(validation)[1]).toEqual(
    [M0, '1,0700', '[1,0600; 1,0800]', '1.000', 'No se solapan'],
  );
  expect(rowsOf(validation).map((row) => row[1])).toEqual(['Valor', '1,0700', '0,9800', '0,9810']);
  expect(screen.getByText(/La elección se hizo con la validación/).textContent).toContain('una sola vez');
  choose('Evaluación', 'test');
  const test = await table('Comparación: LogLoss, Test (2024/25), Todas las ligas');
  expect(rowsOf(test).map((row) => row[1])).toEqual(['Valor', '1,0800', '0,9900', '0,9850']);
});

test('the chart draws what the comparison table says', async () => {
  stub();
  renderApp('/models?split=test');
  await table('Comparación: LogLoss, Test (2024/25), Todas las ligas');
  await waitFor(() => expect(chartOf('comparison')).toBeTruthy());
  const option = chartOf('comparison');
  expect(option.yAxis.data).toEqual([M0, `${M1} (campeón)`, M2]);
  const points = option.series.find((series: any) => series.type === 'scatter').data;
  expect(points.map((point: any) => point.value)).toEqual([
    [1.08, M0], [0.99, `${M1} (campeón)`], [0.985, M2],
  ]);
  const intervals = option.series.filter((series: any) => series.type === 'line');
  expect(intervals.map((series: any) => series.data)).toEqual([
    [[1.07, M0], [1.09, M0]],
    [[0.97, `${M1} (campeón)`], [1.01, `${M1} (campeón)`]],
    [[0.965, M2], [1.005, M2]],
  ]);
  // Position, not length, carries the value, so the axis need not start at zero.
  expect(option.xAxis.scale).toBe(true);
});

test('overlapping intervals name no winner and no significance is claimed', async () => {
  stub();
  renderApp('/models?split=test');
  const rows = rowsOf(await table('Comparación: LogLoss, Test (2024/25), Todas las ligas'));
  await waitFor(async () =>
    expect(rowsOf(await table(/^Comparación:/)).map((row) => row[4])).toEqual([
      'Frente al campeón', 'No se solapan', 'Campeón (referencia)', 'Se solapan: no hay ganador',
    ]),
  );
  expect(rows[0]).toEqual(['Modelo', 'Valor', 'IC 95 %', 'n', 'Frente al campeón']);
  const page = document.body.textContent!;
  expect(page).toContain('La API no publica diferencias pareadas');
  expect(page).not.toMatch(/mejor modelo|es el mejor|significativamente/i);
});

test.each([
  ['there is no champion', 'candidate', 'Sin campeón'],
  ['the champion is not part of this comparison', 'champion', 'El campeón no está en esta comparación'],
])('when %s the table says so', async (_, state, told) => {
  // The version without a test evaluation is listed apart and never compared.
  const items = [synthetic.baseline, synthetic.rival, { ...synthetic.unsealed, state }];
  stub((url) =>
    url.pathname === '/api/v1/models'
      ? { body: { items, next_cursor: null, as_of: null, source: [], freshness: { status: 'closed', observed_at: null } } }
      : undefined);
  renderApp('/models?split=test');
  const found = await table(/^Comparación:/);
  await waitFor(() => expect(rowsOf(found).slice(1).map((row) => row[4])).toEqual([told, told]));
});

test('metric and segment choose the rows; a missing value has n = 0 and no number', async () => {
  stub();
  const router = renderApp('/models?split=test');
  await table(/^Comparación:/);
  expect(screen.getByText(/penaliza/).textContent).toContain('Menor es mejor');
  choose('Segmento', '39');
  const league = await table('Comparación: LogLoss, Test (2024/25), Premier League');
  await waitFor(() =>
    expect(rowsOf(league)[3]).toEqual([M2, 'Sin dato', 'Sin intervalo', '0', 'Sin intervalo']),
  );
  await waitFor(() => expect(chartOf('comparison').yAxis.data).toEqual([M0, `${M1} (campeón)`]));
  choose('Segmento', 'all');
  choose('Métrica', 'brier');
  const brier = await table('Comparación: Brier, Test (2024/25), Todas las ligas');
  expect(rowsOf(brier)[1].slice(1, 4)).toEqual(['0,6535', '[0,6458; 0,6609]', '1.000']);
  // A metric a version does not have is absent, not zero.
  expect(rowsOf(brier)[3].slice(1, 4)).toEqual(['No guardada', 'Sin intervalo', 'Sin dato']);
  choose('Métrica', 'goals_mae');
  expect(screen.getByText(/dos por partido/)).toBeTruthy();
  expect(router.state.location.search).toBe('?split=test&metric=goals_mae');
});

test('calibration shows every bin with n, marks small and empty ones, and matches the chart', async () => {
  const api = stub();
  renderApp('/models?split=test');
  const rows = rowsOf(await table(`Calibración de ${M1}: Local`));
  expect(rows).toHaveLength(11);
  expect(rows[0]).toEqual(['Tramo', 'n', 'Probabilidad media', 'Frecuencia observada', 'Aviso']);
  expect(rows[1]).toEqual(['0 – 10 %', '0', 'Sin dato', 'Sin dato', 'Sin partidos']);
  expect(rows[3]).toEqual(['20 – 30 %', '991', '25,0 %', '30,0 %', '']);
  expect(rows[10]).toEqual(['90 – 100 %', '9', '95,0 %', '100,0 %', 'Pocos partidos']);
  expect(api.to('/models/m1-x/calibration')[0].searchParams.get('split')).toBe('test');
  const section = screen.getByRole('region', { name: 'Calibración' });
  expect(section.textContent).toContain('sin calibrar');
  expect(section.textContent).toContain('Entran 1.000 de 1.012 predicciones publicadas');
  expect(section.textContent).toContain('2 con resultado adjudicado');
  expect(section.textContent).toContain('3 sin terminar');
  expect(section.textContent).toContain('7 con un corte anterior');
  await waitFor(() => expect(chartOf('calibration')).toBeTruthy());
  const [diagonal, line] = chartOf('calibration').series;
  expect(diagonal.data).toEqual([[0, 0], [1, 1]]);
  expect(line.data.map((point: any) => point.value)).toEqual([[0.25, 0.3, 991], [0.95, 1, 9]]);
  expect(line.data[0].symbol).toBe('circle');
  expect(line.data[1].symbol).toBe('emptyCircle');
  expect(line.data[0].symbolSize).toBeGreaterThan(line.data[1].symbolSize);
});

test('the outcome selector and a second version', async () => {
  const api = stub();
  const router = renderApp('/models');
  await table(`Calibración de ${M1}: Local`);
  choose('Resultado', 'draw');
  const rows = rowsOf(await table(`Calibración de ${M1}: Empate`));
  expect(rows[4].slice(1, 4)).toEqual(['1.000', '31,0 %', '27,0 %']);
  choose('Comparar con', 'm2-x');
  await table(`Calibración de ${M2}: Empate`);
  await waitFor(() => expect(chartOf('calibration').series).toHaveLength(3));
  expect(router.state.location.search).toBe('?outcome=draw&b=m2-x');
  expect([...select('Comparar con').options].map((option) => option.value)).not.toContain('m1-x');
  expect(api.to('/models/m2-x/calibration').at(-1)!.searchParams.get('split')).toBe('validation');
});

test.each([
  ['not_published', 'no tiene predicciones publicadas'],
  ['no_results', 'ninguna tiene todavía un resultado a 90 minutos'],
])('a version that is %s says so and draws no points', async (availability, text) => {
  stub((url) =>
    url.pathname.endsWith('/calibration')
      ? { body: { ...synthetic.calibration('m1-x', 'm1', 'validation'), availability, outcomes: null } }
      : undefined);
  renderApp('/models');
  const section = await screen.findByRole('region', { name: 'Calibración' });
  await waitFor(() => expect(section.textContent).toContain(text));
  expect(screen.queryByRole('table', { name: /^Calibración de/ })).toBeNull();
  expect(chartOf('calibration')).toBeUndefined();
});

test('details carry hashes and dates, and promotion is only explained', async () => {
  stub();
  renderApp('/models');
  await table('Versiones evaluadas');
  const details = screen.getByText('Detalle de cada versión').closest('details')!;
  expect(details.textContent).toContain('e'.repeat(64));
  expect(details.textContent).toContain('c'.repeat(40));
  expect(details.textContent).toContain('pre_match-9');
  expect(details.textContent).toContain('10/01/2025, 07:00');
  expect(screen.getByText(/se hace por comando/)).toBeTruthy();
  expect(screen.queryByRole('button', { name: /promover/i })).toBeNull();
});

test('one failing version does not take the others away', async () => {
  stub((url) =>
    url.pathname === '/api/v1/models/m2-x/metrics' ? failure(500, 'internal_error') : undefined);
  renderApp('/models?split=test');
  const found = await table(/^Comparación:/);
  await waitFor(() => expect(rowsOf(found)[1][1]).toBe('1,0800'));
  await waitFor(() => expect(rowsOf(found)[3][1]).toBe('No cargada'));
  expect(screen.getByRole('button', { name: 'Reintentar' })).toBeTruthy();
});

test('no image and no external address reaches the page', async () => {
  stub();
  renderApp('/models');
  await table(`Calibración de ${M1}: Local`);
  expect(document.querySelectorAll('img, picture, image, iframe, [src], [srcset]')).toHaveLength(0);
  expect(document.body.innerHTML).not.toMatch(/https?:\/\/|url\(/);
});
