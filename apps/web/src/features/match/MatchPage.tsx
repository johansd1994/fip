import { Link, useLocation, useParams } from 'react-router';
import { useTitle } from '../../app/useTitle';
import { Loaded, Provenance } from '../../components/states';
import { ApiError, type Schemas } from '../../lib/api';
import {
  formatDateTime,
  initials,
  isAwarded,
  isFinished,
  roundLabel,
  seasonName,
  statusLabel,
} from '../../lib/format';
import { Events, Injuries, Statistics } from './Details';
import { Prediction } from './Prediction';
import { useFixture } from './queries';

type Fixture = Schemas['FixtureDetail'];

function Back() {
  const { state } = useLocation();
  const list: unknown = state?.list;
  const query = typeof list === 'string' && list.startsWith('?') ? list : '';
  const predictions = state?.from === 'predictions';
  return (
    <p>
      <Link to={`${predictions ? '/predictions' : '/dashboard'}${query}`}>
        {predictions ? 'Volver a las predicciones' : 'Volver a los partidos'}
      </Link>
    </p>
  );
}

function NoMatch() {
  useTitle('Partido no encontrado');
  return (
    <>
      <h1>Partido no encontrado</h1>
      <p className="state">No hay ningún partido con esta dirección.</p>
      <Back />
    </>
  );
}

const pair = (score: Schemas['Score']) => `${score.home} – ${score.away}`;

function Scores({ revision }: { revision: Schemas['Revision'] }) {
  const { score, extra_time: extra, penalties } = revision;
  const finished = isFinished(revision.status);
  const main = finished
    ? 'A los 90 minutos'
    : isAwarded(revision.status)
      ? 'Resultado adjudicado, no jugado a 90 minutos'
      : 'Marcador provisional';
  const rows: [string, string][] = [[main, score ? pair(score) : 'Sin marcador']];
  if (extra) {
    rows.push(['Goles en la prórroga', pair(extra)]);
    if (score && finished) {
      const total = { home: score.home + extra.home, away: score.away + extra.away };
      rows.push(['Tras la prórroga', pair(total)]);
    }
  }
  if (penalties) rows.push(['Tanda de penales', pair(penalties)]);
  return (
    <dl className="scores">
      {rows.map(([term, value]) => (
        <div key={term}>
          <dt>{term}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}

function Team({ team, season }: { team: Schemas['Ref']; season: string }) {
  return (
    <span className="team">
      <span className="badge" aria-hidden="true">
        {initials(team.name)}
      </span>{' '}
      <Link to={`/teams?team=${team.id}&season=${encodeURIComponent(season)}`}>{team.name}</Link>
    </span>
  );
}

function Header({ fixture }: { fixture: Fixture }) {
  const { revision, home, away } = fixture;
  return (
    <section aria-label="Resultado" className="match">
      <h1>
        <Team team={home} season={fixture.season} /> <span className="versus">contra</span>{' '}
        <Team team={away} season={fixture.season} />
      </h1>
      <p>
        {fixture.league.name} · Temporada {seasonName(fixture.season)}
        {revision && <> · {roundLabel(revision.round)}</>}
      </p>
      {revision ? (
        <>
          <p>
            {formatDateTime(revision.kickoff_at)} (hora de Bogotá) · {statusLabel(revision.status)}
            {revision.venue && <> · {revision.venue.name}</>}
          </p>
          <Scores revision={revision} />
        </>
      ) : (
        <p className="state">No hay datos guardados del partido.</p>
      )}
      <Provenance
        source={fixture.source}
        asOf={fixture.freshness.observed_at}
        freshness={fixture.freshness}
      />
    </section>
  );
}

function Match({ id }: { id: number }) {
  const fixture = useFixture(id);
  const { data, error } = fixture;
  const title = data ? `${data.home.name} contra ${data.away.name}` : 'Partido';
  const unknown = !data && error instanceof ApiError && error.status === 404;
  // NoMatch names the page itself.
  useTitle(unknown ? 'Partido no encontrado' : title);
  if (unknown) return <NoMatch />;
  return (
    <>
      <Back />
      {!data && <h1>Partido</h1>}
      <Loaded query={fixture} name="partido">
        {(found) => (
          <>
            <Header fixture={found} />
            <Prediction fixture={found} />
            <Injuries id={id} fixture={found} />
            <Events id={id} fixture={found} />
            <Statistics id={id} fixture={found} />
          </>
        )}
      </Loaded>
    </>
  );
}

export function MatchPage() {
  const { id = '' } = useParams();
  const number = Number(id);
  if (!/^[1-9]\d*$/.test(id) || !Number.isSafeInteger(number)) return <NoMatch />;
  return <Match key={number} id={number} />;
}
