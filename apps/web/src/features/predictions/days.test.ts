import { expect, test } from 'vitest';
import { upcomingMatch } from '../../test/upcoming';
import { groupByDay } from './days';

const at = (id: number, kickoff_at: string) => upcomingMatch(id, { kickoff_at });

test('a match after 19:00 in Bogota stays on its day although it is the next one in UTC', () => {
  const days = groupByDay([
    at(1, '2099-01-02T20:00:00Z'), // 15:00 of 2 January
    at(2, '2099-01-03T00:00:00Z'), // 19:00 of 2 January
    at(3, '2099-01-03T04:59:59Z'), // 23:59 of 2 January
    at(4, '2099-01-03T05:00:00Z'), // 00:00 of 3 January
  ]);
  expect(days.map((day) => [day.day, day.matches.map((match) => match.id)])).toEqual([
    ['2099-01-02', [1, 2, 3]],
    ['2099-01-03', [4]],
  ]);
  expect(days[0].label).toBe('Viernes, 2 de enero de 2099');
});

test('no matches, no days', () => {
  expect(groupByDay([])).toEqual([]);
});
