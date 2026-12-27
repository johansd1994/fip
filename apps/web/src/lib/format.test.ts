import { expect, test } from 'vitest';
import {
  dayEnd, dayStart, formatDateTime, formatNumber, initials, roundLabel, seasonLabel,
  sourceLabel, statusLabel,
} from './format';

test('a Bogota day starts and ends five hours later in UTC', () => {
  expect(dayStart('2024-08-17')).toBe('2024-08-17T05:00:00.000Z');
  expect(dayEnd('2024-08-17')).toBe('2024-08-18T04:59:59.999Z');
  expect(dayEnd('2024-12-31')).toBe('2025-01-01T04:59:59.999Z');
  expect(dayStart('2024-02-29')).toBe('2024-02-29T05:00:00.000Z');
});

test('rejects what is not a calendar day', () => {
  for (const day of ['', '2024-02-30', '2023-02-29', '17/08/2024', '0002-01-01', '2024-13-01']) {
    expect(dayStart(day)).toBeNull();
    expect(dayEnd(day)).toBeNull();
  }
});

test('shows instants in Bogota time', () => {
  // 01:30 UTC is still the evening before in Bogota.
  expect(formatDateTime('2024-08-18T01:30:00Z')).toBe('17/08/2024, 20:30');
});

test('formats numbers and labels', () => {
  expect(formatNumber(1234)).toBe('1.234');
  expect(formatNumber(2.8006, 2)).toBe('2,80');
  expect(formatNumber(0, 2)).toBe('0,00');
  expect(seasonLabel('2024')).toBe('2024/25');
  expect(seasonLabel('2099')).toBe('2099/00');
  expect(seasonLabel('clausura')).toBe('clausura');
  expect(statusLabel('AET')).toBe('Finalizado tras prórroga');
  expect(statusLabel('PEN')).toBe('Definido por penales');
  expect(statusLabel('XYZ')).toBe('XYZ');
  expect(roundLabel('Regular Season - 12')).toBe('Jornada 12');
  expect(roundLabel('Quarter-finals')).toBe('Quarter-finals');
  expect(initials('Club Atlético Sintético')).toBe('CAS');
  expect(initials('Sintético')).toBe('SI');
  expect(sourceLabel(['api_football'])).toBe('API-Football');
  expect(sourceLabel([])).toBe('sin fuente');
});
