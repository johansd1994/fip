import type { Schemas } from '../../lib/api';

type Match = Schemas['MatchMetrics'];

export const WINDOW = 5;

/** Only over what is known: a missing value is not a zero. */
export function average(values: (number | null)[]): Schemas['Average'] {
  const known = values.filter((value): value is number => value !== null);
  const total = known.reduce((sum, value) => sum + value, 0);
  return { value: known.length ? total / known.length : null, n: known.length };
}

/** The same definitions as the API, so that any part of the series can be summarised. */
export function summarise(matches: Match[]) {
  const sum = (of: (match: Match) => number) =>
    matches.length ? matches.reduce((total, match) => total + of(match), 0) : null;
  return {
    matches: matches.length,
    wins: sum((match) => Number(match.points === 3)),
    draws: sum((match) => Number(match.points === 1)),
    losses: sum((match) => Number(match.points === 0)),
    points: sum((match) => match.points),
    goalsFor: sum((match) => match.goals_for),
    goalsAgainst: sum((match) => match.goals_against),
    pointsAvg: average(matches.map((match) => match.points)),
    goalsForAvg: average(matches.map((match) => match.goals_for)),
    goalsAgainstAvg: average(matches.map((match) => match.goals_against)),
    shotsAvg: average(matches.map((match) => match.shots)),
    xgAvg: average(matches.map((match) => match.xg)),
  };
}

export type Summary = ReturnType<typeof summarise>;

/** Mean points of the last matches up to each one; null until there are enough. */
export function rolling(matches: Match[]): (number | null)[] {
  return matches.map((_, index) =>
    index + 1 < WINDOW
      ? null
      : average(matches.slice(index + 1 - WINDOW, index + 1).map((match) => match.points)).value,
  );
}
