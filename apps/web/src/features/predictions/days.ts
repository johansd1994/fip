import type { Schemas } from '../../lib/api';
import { bogotaDay, formatDay } from '../../lib/format';

type Match = Schemas['UpcomingFixture'];
export type Day = { day: string; label: string; matches: Match[] };

/** The matches, already in order of kick-off, under their Bogota day. */
export function groupByDay(matches: Match[]): Day[] {
  const days: Day[] = [];
  for (const match of matches) {
    const day = bogotaDay(match.kickoff_at);
    const last = days.at(-1);
    if (last?.day === day) last.matches.push(match);
    else days.push({ day, label: formatDay(match.kickoff_at), matches: [match] });
  }
  return days;
}
