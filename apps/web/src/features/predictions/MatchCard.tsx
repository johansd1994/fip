import { Link, useLocation } from 'react-router';
import type { Schemas } from '../../lib/api';
import { formatTime } from '../../lib/format';
import { Cards } from './Cards';
import { Forecast } from './Forecast';
import { unavailableLabel } from './labels';

export function MatchCard({ match }: { match: Schemas['UpcomingFixture'] }) {
  const { search } = useLocation(); // The match page links back with it.
  const { home, away, prediction, cards } = match;
  const title = `partido-${match.id}`;
  return (
    <article aria-labelledby={title}>
      <p className="meta">
        {formatTime(match.kickoff_at)} · {match.league.name}
      </p>
      <h3 id={title}>
        <Link to={`/fixtures/${match.id}`} state={{ list: search, from: 'predictions' }}>
          {home.name} contra {away.name}
        </Link>
      </h3>
      {prediction ? (
        <Forecast home={home} away={away} kickoff={match.kickoff_at} found={prediction} />
      ) : (
        <p className="missing">{unavailableLabel(match.unavailable_reason)}</p>
      )}
      {cards ? (
        <Cards
          home={home}
          away={away}
          cards={cards}
          kickoff={match.kickoff_at}
          level={4}
          folded
          startSaid={prediction !== null}
        />
      ) : (
        // With a prediction the competition has a model, so cards were expected too.
        prediction && <p className="missing">Tarjetas sin calcular para este partido.</p>
      )}
    </article>
  );
}
