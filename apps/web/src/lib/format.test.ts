import { expect, test } from 'vitest';
import {
  dayEnd, dayStart, formatDateTime, formatNumber, initials, roundLabel, seasonInProgress, seasonLabel, seasonName,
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
  expect(sourceLabel(['api_football', 'eleven_footy'])).toBe('API-Football, 11footy');
  expect(sourceLabel(['open_matchday'])).toBe('Open Matchday');
  expect(sourceLabel([])).toBe('sin fuente');
});

test('a season is in progress from 1 July to 30 June in Bogota days, both included', () => {
  const at = (instant: string) => seasonInProgress('2026', new Date(instant));
  expect(at('2026-07-01T04:59:59.999Z')).toBe(false); // still 30 June in Bogota
  expect(at('2026-07-01T05:00:00.000Z')).toBe(true);
  expect(at('2027-07-01T04:59:59.999Z')).toBe(true); // still 30 June in Bogota
  expect(at('2027-07-01T05:00:00.000Z')).toBe(false);
  for (const label of ['clausura', '2026/27', '26', '']) {
    expect(seasonInProgress(label, new Date('2026-12-01T12:00:00Z'))).toBe(false);
  }
});

test('only the season in progress is named as such', () => {
  const now = new Date('2026-12-01T12:00:00Z');
  expect(seasonName('2026', now)).toBe('2026/27 · En curso');
  expect(seasonName('2025', now)).toBe('2025/26');
  expect(seasonName('clausura', now)).toBe('clausura');
});
