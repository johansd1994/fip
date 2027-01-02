// What the synthetic API answers. Typed with the generated API types, so that a change
// of contract breaks the type check.
import type { Schemas } from '../../src/lib/api';
import { dataReplies, job } from '../../src/test/data.ts';
import { detail, events, goalsPrediction, injuries, prediction, statistics } from '../../src/test/match.ts';
import { calibration, modelReplies } from '../../src/test/models.ts';
import { failure, type Reply } from '../../src/test/payloads.ts';
import { playerMetrics } from '../../src/test/players.ts';
import { series, teamMetrics } from '../../src/test/teams.ts';
import { CUP, LEAGUE, leagues, matches, META, teams } from './league.ts';
import { history, liveBoard } from './live.ts';
import { cardPerformanceReply, performanceReply, upcomingReply } from './upcoming.ts';

const ok = (body: unknown): Reply => ({ body });
const unknown = failure(404, 'not_found');
// The home side of the unit-test payloads, which are reused here with other teams.
const PAYLOAD_HOME = detail().home.id;

function paged<Item>(url: URL, items: Item[]) {
  const from = Number(url.searchParams.get('cursor') ?? 0);
  const to = from + Number(url.searchParams.get('limit') ?? 50);
  return { ...META, items: items.slice(from, to), next_cursor: to < items.length ? String(to) : null };
}

/** The matches that pass the filters of the address. */
function filtered(url: URL, leagueId = url.searchParams.get('league_id')) {
  const { searchParams: query } = url;
  const [season, from, to] = [query.get('season'), query.get('from'), query.get('to')];
  return matches.filter(
    (match) =>
      (!leagueId || match.league.id === Number(leagueId)) &&
      (!season || match.season === season) &&
      (!from || match.kickoff_at >= from) &&
      (!to || match.kickoff_at <= to),
  );
}

export function leagueMetrics(url: URL, id: number): Schemas['LeagueMetrics'] {
  const found = filtered(url, String(id));
  const n = found.length;
  const scores = found.map((match) => match.score!);
  const sum = (of: (score: Schemas['Score']) => number) => scores.reduce((all, one) => all + of(one), 0);
  const count = (test: (score: Schemas['Score']) => boolean) => (n ? sum((one) => Number(test(one))) : null);
  const mean = (total: number) => ({ value: n ? total / n : null, n });
  return {
    ...META,
    league: id === CUP.id ? CUP : LEAGUE,
    metric_version: 'team_match_metrics-1',
    kpis: {
      matches: n,
      home_wins: count((one) => one.home > one.away),
      draws: count((one) => one.home === one.away),
      away_wins: count((one) => one.home < one.away),
      goals: n ? sum((one) => one.home + one.away) : null,
      goals_avg: mean(sum((one) => one.home + one.away)),
      home_goals_avg: mean(sum((one) => one.home)),
      away_goals_avg: mean(sum((one) => one.away)),
      shots_avg: n ? { value: 23.5, n: Math.min(n, 3) } : { value: null, n: 0 },
      xg_avg: { value: null, n: 0 },
    },
    coverage: { fixtures: n, with_metrics: n, with_shots: Math.min(n, 3), with_xg: 0 },
  };
}

function team(url: URL, id: number): Reply {
  const found = teams.find((one) => one.id === id);
  if (!found) return unknown;
  const played = filtered(url).filter((match) => match.home.id === id || match.away.id === id);
  const rows = series(
    played.map((match) => {
      const atHome = match.home.id === id;
      const { home, away } = match.score!;
      return [atHome ? home : away, atHome ? away : home, match.league.id];
    }),
  ).map((row, index) => {
    const match = played[index];
    const atHome = match.home.id === id;
    return {
      ...row,
      fixture_id: match.id,
      kickoff_at: match.kickoff_at,
      is_home: atHome,
      opponent: atHome ? match.away : match.home,
    };
  });
  return ok({ ...teamMetrics(id, found.name, rows), ...META });
}

export const players: Schemas['Player'][] = ['Uno', 'Dos', 'Tres', 'Cuatro'].map((name, index) => ({
  id: index + 1,
  name: `Jugador Inventado ${name}`,
  current_team:
    index === 3 ? null : { ...teams[index], last_sheet_at: '2025-01-11T20:00:00Z' },
  previous_teams: index === 0 ? [{ ...teams[4], seasons: ['2024', '2023'] }] : [],
  statistics_matches: index === 3 ? 0 : 3,
}));

function squad(id: number): Reply {
  const found = teams.find((one) => one.id === id);
  if (!found) return unknown;
  const items = players.map((one, index) => ({
    player: { id: one.id, name: one.name },
    position: index === 3 ? null : (['goalkeeper', 'defender', 'midfielder'] as const)[index],
    shirt_number: index === 3 ? null : index + 1,
    last_sheet_at: '2025-01-11T20:00:00Z',
    statistics_matches: one.statistics_matches,
    minutes: index === 3 ? null : 270,
  }));
  return ok({ ...META, team: found, season: '2025', items });
}

/** A plausible grid: independent Poisson goals, with what falls outside it apart. */
function grid(home: number, away: number) {
  const poisson = (mean: number) => {
    const found = [Math.exp(-mean)];
    for (let goals = 1; goals < 7; goals += 1) found.push((found[goals - 1] * mean) / goals);
    return found;
  };
  const matrix = poisson(home).map((left) => poisson(away).map((right) => left * right));
  return { matrix, tail: 1 - matrix.flat().reduce((all, one) => all + one, 0) };
}

export function fixtureReply(id: number, part: string, url: URL): Reply {
  const found = matches.find((match) => match.id === id);
  if (!found) return unknown;
  const { home, away } = found;
  const side = (ref: Schemas['Ref']) => (ref.id === PAYLOAD_HOME ? home : away);
  const own = <Row extends { team: Schemas['Ref'] }>(rows: Row[] | null) =>
    rows?.map((row) => ({ ...row, team: side(row.team) })) ?? null;
  const base = { ...META, fixture_id: id };
  if (part === '') {
    return ok({
      ...detail({ kickoff_at: found.kickoff_at, round: found.round, score: found.score }),
      ...META,
      id,
      league: found.league,
      home,
      away,
    } satisfies Schemas['FixtureDetail']);
  }
  if (part === '/predictions') {
    const version = url.searchParams.get('model_version');
    const shown = version ? goalsPrediction(version) : { ...prediction, model_version: 'm1-x' };
    // Cut an hour before the invented kick-off: a later cutoff would read as leakage.
    const cutoff = new Date(Date.parse(found.kickoff_at) - 3_600_000).toISOString();
    Object.assign(shown, { cutoff_at: cutoff, kickoff_at: found.kickoff_at });
    if (version) shown.joint_distribution = { ...shown.joint_distribution!, ...grid(1.35, 0.92) };
    return ok({ fixture_id: id, prediction: shown, unavailable_reason: null });
  }
  if (part === '/injuries') return ok({ ...injuries, ...base, items: own(injuries.items) });
  if (part === '/events') return ok({ ...events, ...base, items: own(events.items) });
  if (part === '/statistics') return ok({ ...statistics, ...base, items: own(statistics.items) });
  return unknown;
}

const CURVE: [n: number, predicted: number, observed: number][] = [
  [40, 0.07, 0.05], [120, 0.16, 0.18], [210, 0.25, 0.22], [242, 0.35, 0.37], [180, 0.45, 0.43],
  [110, 0.55, 0.58], [60, 0.64, 0.6], [30, 0.74, 0.77], [8, 0.84, 0.88],
];

export function calibrationReply(url: URL, id: string): Reply {
  const split = url.searchParams.get('split') === 'test' ? 'test' : 'validation';
  const base = calibration(id, id.slice(0, 2), split);
  const shift = id === 'm1-x' ? 0 : 0.04;
  const outcomes = base.outcomes!.map(({ outcome, bins }) => ({
    outcome,
    bins: bins.map((bin, index) => {
      const point = CURVE[index];
      if (!point) return { ...bin, n: 0, mean_predicted: null, observed_frequency: null };
      return { ...bin, n: point[0], mean_predicted: point[1], observed_frequency: point[2] + shift };
    }),
  }));
  return ok({ ...base, ...META, outcomes });
}

// Jobs advance one state each time they are asked about; ids never repeat.
const jobs = new Map<string, { type: Schemas['JobType']; polls: number }>();
const STATES: Schemas['JobState'][] = ['queued', 'running', 'succeeded'];

function enqueue(body: string): Reply {
  const request = JSON.parse(body) as Schemas['JobRequest'];
  const id = `trabajo-sintetico-${jobs.size + 1}`;
  jobs.set(id, { type: request.type, polls: 0 });
  return { status: 202, body: { job_id: id, state: 'queued' } satisfies Schemas['JobAccepted'] };
}

function jobStatus(id: string): Reply {
  const found = jobs.get(id);
  if (!found) return unknown;
  const state = STATES[Math.min(found.polls++, STATES.length - 1)];
  return ok(job(state, { job_id: id, type: found.type }));
}

export function answer(url: URL, method: string, body: string): Reply {
  const path = url.pathname.replace('/api/v1', '');
  if (method === 'POST') return path === '/jobs' ? enqueue(body) : unknown;
  if (path === '/health') return ok({ status: 'ok' });
  if (path === '/live') return ok(liveBoard());
  const followed = /^\/fixtures\/(\d+)\/live$/.exec(path);
  if (followed) return ok(history(Number(followed[1])));
  if (path === '/leagues') return ok(leagues);
  if (path === '/fixtures') return ok(paged(url, filtered(url)));
  if (path === '/predictions/upcoming') return ok(upcomingReply(url));
  if (path === '/predictions/performance') return ok(performanceReply());
  if (path === '/predictions/cards/performance') return ok(cardPerformanceReply());
  if (path === '/teams') {
    const text = (url.searchParams.get('search') ?? '').toLowerCase();
    return ok(paged(url, teams.filter((one) => one.name.toLowerCase().includes(text))));
  }
  if (path === '/players') {
    const text = (url.searchParams.get('search') ?? '').toLowerCase();
    return ok(paged(url, players.filter((one) => one.name.toLowerCase().includes(text))));
  }
  const [, kind, id, part = ''] = /^\/(\w+)\/([^/]+)(\/\w+)?$/.exec(path) ?? [];
  if (kind === 'leagues' && part === '/metrics') return ok(leagueMetrics(url, Number(id)));
  if (kind === 'fixtures') return fixtureReply(Number(id), part, url);
  if (kind === 'teams' && part === '/metrics') return team(url, Number(id));
  if (kind === 'teams' && part === '/squad') return squad(Number(id));
  if (kind === 'players' && part === '/metrics') {
    const found = players.find((one) => one.id === Number(id));
    if (!found) return unknown;
    const { current_team, previous_teams } = found;
    const player = { id: found.id, name: found.name };
    return ok({ ...playerMetrics, ...META, player, current_team, previous_teams });
  }
  if (kind === 'models' && part === '/calibration') return calibrationReply(url, id);
  if (kind === 'jobs') return jobStatus(id);
  // Models, their metrics and the state of the data are the payloads of the unit tests.
  const reply = modelReplies(url) ?? dataReplies(url);
  if (!reply) return unknown;
  return ok({ ...(reply.body as object), ...('as_of' in (reply.body as object) ? META : {}) });
}
