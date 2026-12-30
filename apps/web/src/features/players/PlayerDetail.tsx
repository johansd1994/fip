import { useId, type ReactNode } from 'react';
import { Loaded, NotCollected, Provenance } from '../../components/states';
import { ApiError, type Schemas } from '../../lib/api';
import { formatNumber } from '../../lib/format';
import type { Filters } from '../dashboard/filters';
import { statisticLabel } from './labels';
import { PlayerTeams } from './PlayerTeams';
import { usePlayerMetrics } from './queries';

type Metrics = Schemas['PlayerMetrics'];
type Stat = Schemas['StatSummary'];

// Below this many matches the figures say more about them than about the player.
const SMALL_SAMPLE = 5;

const matches = (n: number) => `${formatNumber(n)} ${n === 1 ? 'partido' : 'partidos'}`;
const amount = (value: number) => formatNumber(value, Number.isInteger(value) ? 0 : 2);

function Figure({ value, detail }: { value: number | null; detail: string }) {
  return (
    <>
      {value === null ? <span className="missing">Sin dato</span> : formatNumber(value, 2)}
      <span className="line meta">{detail}</span>
    </>
  );
}

function total(stat: Stat): ReactNode {
  if (stat.total !== null) return amount(stat.total);
  const additive = stat.unit === 'count' || stat.unit === 'flag';
  return <span className="missing">{additive ? 'Sin dato' : 'No se suma'}</span>;
}

function per90(stat: Stat): ReactNode {
  const rate = stat.per90;
  if (!rate) return <span className="missing">No aplica</span>;
  const minutes = rate.minutes === null ? '' : ` · ${amount(rate.minutes)} min`;
  return <Figure value={rate.value} detail={`n = ${rate.n}${minutes}`} />;
}

function Statistics({ items }: { items: Stat[] }) {
  return (
    <div className="scroll">
      <table className="figures" aria-label="Estadísticas del jugador">
        <thead>
          <tr>
            {['Estadística', 'Total', 'Promedio por partido', 'Por 90 minutos'].map((head) => (
              <th key={head} scope="col">
                {head}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {items.map((stat) => (
            <tr key={stat.code}>
              <th scope="row">{statisticLabel(stat.code)}</th>
              <td>{total(stat)}</td>
              <td>
                {stat.unit === 'flag' ? (
                  <span className="missing">No aplica</span>
                ) : (
                  <Figure value={stat.average.value} detail={`n = ${stat.average.n}`} />
                )}
              </td>
              <td>{per90(stat)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Figures({ data }: { data: Metrics }) {
  const collected = data.coverage.fixtures_collected;
  if (data.availability !== 'available') {
    return (
      <p className="state">
        <NotCollected />:{' '}
        {data.availability === 'empty'
          ? `hay estadísticas de jugadores en ${matches(collected)} de estos filtros y este jugador no figura.`
          : 'ningún partido de estos filtros tiene estadísticas de jugadores.'}
      </p>
    );
  }
  const { minutes } = data;
  return (
    <>
      {data.matches < SMALL_SAMPLE && (
        <div className="notice" role="note" aria-label="Muestra pequeña">
          Muestra pequeña: estas cifras salen de {matches(data.matches)}; con estos filtros sólo hay
          estadísticas de jugadores en {matches(collected)}. No bastan para valorar al jugador.
        </div>
      )}
      <dl className="scores">
        <div>
          <dt>Partidos con datos</dt>
          <dd>{formatNumber(data.matches)}</dd>
        </div>
        <div>
          <dt>Minutos</dt>
          <dd>
            {minutes.total === null ? <NotCollected /> : formatNumber(minutes.total)}
            <span className="line meta">
              n = {minutes.n}
              {minutes.total !== null &&
                minutes.n > 0 &&
                ` · promedio ${amount(minutes.total / minutes.n)} por partido`}
            </span>
          </dd>
        </div>
      </dl>
      <p className="meta">
        El proveedor omite muchos valores, probablemente cuando son cero: los promedios pueden quedar
        altos. Cada cifra usa sólo los valores conocidos (n).
      </p>
      <Statistics items={data.statistics} />
    </>
  );
}

export function NoPlayer() {
  return <p className="state">No hay ningún jugador con esta dirección.</p>;
}

export function PlayerDetail({ id, query }: { id: number; query: Filters['query'] }) {
  const metrics = usePlayerMetrics(id, query);
  const heading = useId();
  const { data, error } = metrics;
  if (!data && error instanceof ApiError && error.status === 404) return <NoPlayer />;
  return (
    <Loaded query={metrics} name="indicadores del jugador">
      {(found) => (
        <section aria-labelledby={heading}>
          <h2 id={heading}>{found.player.name}</h2>
          <p className="meta">Jugador n.º {found.player.id}</p>
          <p>
            <PlayerTeams
              current={found.current_team}
              previous={found.previous_teams}
              className="line"
            />
          </p>
          <Figures data={found} />
          <Provenance source={found.source} asOf={found.as_of} freshness={found.freshness} />
        </section>
      )}
    </Loaded>
  );
}
