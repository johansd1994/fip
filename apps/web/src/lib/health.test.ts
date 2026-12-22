import { expect, test } from 'vitest';
import { parseHealth } from './health';

test('recognizes healthy status only', () => {
  expect(parseHealth({ status: 'ok' })).toBe('ok');
  expect(parseHealth({ status: 'error' })).toBe('unavailable');
  expect(parseHealth(null)).toBe('unavailable');
});
