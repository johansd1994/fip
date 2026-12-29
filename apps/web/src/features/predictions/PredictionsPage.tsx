import { useSearchParams } from 'react-router';
import { useTitle } from '../../app/useTitle';
import { Empty, Loaded, Provenance } from '../../components/states';
import type { Schemas } from '../../lib/api';
import { useLeagues } from '../dashboard/queries';
import { groupByDay } from './days';
import { Caveat } from './Forecast';
import { MatchCard } from './MatchCard';
import { Performance } from './Performance';
import { useUpcoming } from './queries';

function Week({ leagueId }: { leagueId: number | null }) {
  const upcoming = useUpcoming(leagueId);
  return (
    <Loaded query={upcoming} name="predicciones">
      {(data) => {
        const uncomputed =
          data.items.every((match) => !match.prediction) &&
          data.items.some((match) => match.unavailable_reason === 'not_computed');
        return (
          <>
            {uncomputed && (
              <p className="notice">
                Todavía no se han calculado las predicciones de estos partidos. Se calculan a mano con{' '}
                <code>python -m src.pipelines.models.cli upcoming --write</code>.
              </p>
            )}
            {data.items.length === 0 && (
              <Empty>No hay partidos programados en los próximos 7 días con este filtro.</Empty>
            )}
            {groupByDay(data.items).map(({ day, label, matches }) => (
              <section key={day} aria-labelledby={`dia-${day}`}>
                <h2 id={`dia-${day}`}>{label}</h2>
                <ul className="upcoming">
                  {matches.map((match) => (
                    <li key={match.id}>
                      <MatchCard match={match} />
                    </li>
                  ))}
                </ul>
              </section>
            ))}
            <Provenance source={data.source} asOf={data.as_of} freshness={data.freshness} />
          </>
        );
      }}
    </Loaded>
  );
}

function Filtered({ leagues }: { leagues: Schemas['League'][] }) {
  const [search, setSearch] = useSearchParams();
  const id = Number(search.get('league'));
  // An id nothing answers to would filter while the selector shows every league.
  const leagueId = leagues.some((league) => league.id === id) ? id : null;

  function choose(value: string) {
    const next = new URLSearchParams(search);
    if (value) next.set('league', value);
    else next.delete('league');
    setSearch(next);
  }

  return (
    <>
      <div className="filters">
        <label>
          Competición
          <select value={leagueId ?? ''} onChange={(event) => choose(event.target.value)}>
            <option value="">Todas las competiciones</option>
            {leagues.map((league) => (
              <option key={league.id} value={league.id}>
                {league.name}
              </option>
            ))}
          </select>
        </label>
      </div>
      <Week leagueId={leagueId} />
    </>
  );
}

export function PredictionsPage() {
  useTitle('Predicciones');
  const leagues = useLeagues();
  return (
    <>
      <h1>Predicciones</h1>
      <p>
        Partidos de los próximos 7 días, en hora de Bogotá. La probabilidad de cada resultado a 90
        minutos sale del modelo campeón (M1 · Elo); los goles y marcadores, de otro (M3 ·
        Dixon-Coles).
      </p>
      <Caveat />
      <p>
        <a href="#como-va">Ver cómo va</a>
      </p>
      <Loaded query={leagues} name="competiciones">
        {(found) => <Filtered leagues={found} />}
      </Loaded>
      <Performance />
    </>
  );
}
