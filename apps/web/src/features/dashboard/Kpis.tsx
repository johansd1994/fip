import { useId, type ReactNode } from 'react';
import { Empty, ErrorState, Loading, NotCollected, Provenance } from '../../components/states';
import type { Schemas } from '../../lib/api';
import { formatNumber } from '../../lib/format';
import type { Filters } from './filters';
import { useLeagueMetrics } from './queries';

function Card({ title, children }: { title: string; children: ReactNode }) {
  const id = useId();
  return (
    <div className="card" role="group" aria-labelledby={id}>
      <h3 id={id}>{title}</h3>
      {children}
    </div>
  );
}

const value = (text: ReactNode) => <p className="value">{text}</p>;
const note = (text: ReactNode) => <p className="meta">{text}</p>;

/** A per-match average, always with the number of matches behind it. */
function Average(props: {
  title: string;
  average: Schemas['Average'];
  matches: number;
  children?: ReactNode;
}) {
  const { value: found, n } = props.average;
  return (
    <Card title={props.title}>
      {value(found === null ? <NotCollected /> : formatNumber(found, 2))}
      {note(`n = ${formatNumber(n)}`)}
      {n > 0 && n < props.matches && (
        <p className="warning">
          Sólo {formatNumber(n)} de {formatNumber(props.matches)} partidos {n === 1 ? 'tiene' : 'tienen'} el dato.
        </p>
      )}
      {props.children}
    </Card>
  );
}

function Cards({ data }: { data: Schemas['LeagueMetrics'] }) {
  const { kpis, coverage } = data;
  if (!kpis.matches) return <Empty>No hay partidos terminados con estos filtros.</Empty>;
  const total = (title: string, found: number | null, detail: string) => (
    <Card title={title}>
      {value(found === null ? <NotCollected /> : formatNumber(found))}
      {note(detail)}
    </Card>
  );
  const of = `de ${formatNumber(kpis.matches)} partidos`;
  const { home_goals_avg: home, away_goals_avg: away } = kpis;
  return (
    <div className="cards">
      {total('Partidos', kpis.matches, `de ${formatNumber(coverage.fixtures)} con estos filtros`)}
      {total('Victorias locales', kpis.home_wins, of)}
      {total('Empates', kpis.draws, of)}
      {total('Victorias visitantes', kpis.away_wins, of)}
      {total('Goles', kpis.goals, `en ${formatNumber(kpis.matches)} partidos`)}
      <Average title="Goles por partido" average={kpis.goals_avg} matches={kpis.matches}>
        {home.value !== null && away.value !== null && (
          <p className="meta">
            Local {formatNumber(home.value, 2)} · Visitante {formatNumber(away.value, 2)}
          </p>
        )}
      </Average>
      <Average title="Tiros por partido" average={kpis.shots_avg} matches={kpis.matches} />
      <Average title="xG por partido" average={kpis.xg_avg} matches={kpis.matches} />
    </div>
  );
}

export function Kpis({ leagueId, query }: { leagueId: number; query: Filters['query'] }) {
  const metrics = useLeagueMetrics(leagueId, query);
  if (metrics.isPending) return <Loading label="Cargando indicadores…" />;
  if (metrics.isError) {
    return <ErrorState error={metrics.error} onRetry={() => void metrics.refetch()} />;
  }
  const { data } = metrics;
  return (
    <>
      <Cards data={data} />
      <p className="meta">
        Partidos terminados, a 90 minutos. Tiros y xG suman ambos equipos.
      </p>
      <Provenance source={data.source} asOf={data.as_of} freshness={data.freshness} />
    </>
  );
}
