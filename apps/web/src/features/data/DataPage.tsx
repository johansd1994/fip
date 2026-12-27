import { useState } from 'react';
import { useTitle } from '../../app/useTitle';
import { Empty, ErrorState, Loaded, Loading, NotCollected, Provenance } from '../../components/states';
import type { Schemas } from '../../lib/api';
import { formatDateTime, formatNumber, seasonLabel } from '../../lib/format';
import { Jobs } from './Jobs';
import { useCoverage, useQuota, useRuns } from './queries';

const CAPABILITIES = [
  ['injuries', 'Lesiones'],
  ['events', 'Eventos'],
  ['statistics', 'Estadísticas'],
  ['lineups', 'Alineaciones'],
  ['players', 'Jugadores'],
] as const;

const RUN_STATES: Record<Schemas['RunState'], string> = {
  running: 'En curso',
  succeeded: 'Terminada',
  stopped: 'Detenida',
  failed: 'Fallida',
};

function Quota({ data }: { data: Schemas['Quota'] }) {
  const seen = data.observed;
  const balance = (value: number | null | undefined) =>
    value == null ? 'Sin dato' : `${formatNumber(value)} (al ${formatDateTime(seen!.at)})`;
  const rows: [string, string][] = [
    [
      'Usadas en las últimas 24 horas',
      `${formatNumber(data.attempted_last_24h)} de ${formatNumber(data.daily_limit)}`,
    ],
    ['Disponibles en las últimas 24 horas', formatNumber(data.remaining_last_24h)],
    [
      'Usadas en el último minuto',
      `${formatNumber(data.attempted_last_minute)} de ${formatNumber(data.per_minute_limit)}`,
    ],
    [`Intentos en el día UTC ${data.utc_day}`, formatNumber(data.attempted_utc_day)],
    [
      'Bloqueo del proveedor',
      data.blocked_until
        ? `Bloqueado hasta ${formatDateTime(data.blocked_until)}`
        : 'Sin bloqueo registrado',
    ],
    ['Saldo diario que informó el proveedor', balance(seen?.daily_remaining)],
    ['Saldo por minuto que informó el proveedor', balance(seen?.minute_remaining)],
  ];
  return (
    <>
      <p>
        El producto se limita a {formatNumber(data.daily_limit)} solicitudes en 24 horas, por debajo
        de lo que permite el plan gratuito del proveedor. Las cifras salen del registro local.
      </p>
      <div className="scroll">
        <table className="figures" aria-label="Cuota del proveedor">
          <tbody>
            {rows.map(([term, value]) => (
              <tr key={term}>
                <th scope="row">{term}</th>
                <td>{value}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Provenance source={data.source} asOf={data.as_of} freshness={data.freshness} />
    </>
  );
}

function Coverage({ data }: { data: Schemas['CoverageCollection'] }) {
  if (!data.items.length) return <Empty>No hay temporadas guardadas.</Empty>;
  return (
    <>
      <p>
        Partidos con datos de cada tipo. «Nunca recopilado» es que no se ha pedido; «0» es que se
        registró la cobertura y ningún partido tiene datos.
      </p>
      <div className="scroll" tabIndex={0} role="group" aria-label="Tabla desplazable: cobertura">
        <table className="figures" aria-label="Cobertura">
          <thead>
            <tr>
              {['Competición', 'Temporada', 'Partidos', ...CAPABILITIES.map(([, name]) => name)].map(
                (head) => (
                  <th key={head} scope="col">
                    {head}
                  </th>
                ),
              )}
            </tr>
          </thead>
          <tbody>
            {data.items.map((item) => (
              <tr key={`${item.league.id}-${item.season}`}>
                <th scope="row">{item.league.name}</th>
                <td>{seasonLabel(item.season)}</td>
                <td>{formatNumber(item.fixtures)}</td>
                {CAPABILITIES.map(([key]) => {
                  const found = item.coverage[key];
                  return (
                    <td key={key}>
                      {found ? (
                        `${formatNumber(found.covered)} de ${formatNumber(found.total)}`
                      ) : (
                        <NotCollected label="Nunca recopilado" />
                      )}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Provenance source={data.source} asOf={data.as_of} freshness={data.freshness} />
    </>
  );
}

function RunRows({ runs }: { runs: Schemas['Run'][] }) {
  return (
    <div className="scroll" tabIndex={0} role="group" aria-label="Tabla desplazable: ingestas">
      <table className="figures" aria-label="Ingestas">
        <thead>
          <tr>
            {['Inicio (Bogotá)', 'Fin', 'Comando', 'Estado', 'Solicitudes', 'Guardados', 'Error'].map(
              (head) => (
                <th key={head} scope="col">
                  {head}
                </th>
              ),
            )}
          </tr>
        </thead>
        <tbody>
          {runs.map((run) => (
            <tr key={run.run_id}>
              <td>{formatDateTime(run.started_at)}</td>
              <td>{run.finished_at ? formatDateTime(run.finished_at) : 'Sin terminar'}</td>
              <td>{run.command}</td>
              <td>{RUN_STATES[run.state]}</td>
              <td>{formatNumber(run.request_count)}</td>
              <td>{formatNumber(run.stored_count)}</td>
              <td>{run.error_code ?? '—'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Runs() {
  const [state, setState] = useState<Schemas['RunState'] | ''>('');
  const runs = useRuns(state || undefined);
  const { data, error } = runs;
  const rows = data?.pages.flatMap((page) => page.items) ?? [];
  const retry = () =>
    void (runs.isFetchNextPageError ? runs.fetchNextPage() : runs.refetch());
  return (
    <>
      <p>
        La ingesta se ejecuta por comando (<code>python -m src.pipelines.ingestion.cli</code>). El
        navegador nunca pide datos al proveedor.
      </p>
      <label className="search">
        Estado de la ingesta
        <select
          value={state}
          onChange={(event) => setState(event.target.value as Schemas['RunState'] | '')}
        >
          <option value="">Todas</option>
          {Object.entries(RUN_STATES).map(([value, name]) => (
            <option key={value} value={value}>
              {name}
            </option>
          ))}
        </select>
      </label>
      {!data && !error && <Loading label="Cargando ingestas…" />}
      {data && rows.length === 0 && <Empty>No hay ingestas con este estado.</Empty>}
      {rows.length > 0 && <RunRows runs={rows} />}
      {Boolean(error) && <ErrorState error={error} onRetry={retry} />}
      {!error && runs.hasNextPage && (
        <button
          type="button"
          disabled={runs.isFetchingNextPage}
          onClick={() => void runs.fetchNextPage()}
        >
          {runs.isFetchingNextPage ? 'Cargando…' : 'Cargar más ingestas'}
        </button>
      )}
      {data && (
        <Provenance
          source={data.pages[0].source}
          asOf={data.pages[0].as_of}
          freshness={data.pages[0].freshness}
        />
      )}
    </>
  );
}

export function DataPage() {
  useTitle('Datos');
  const quota = useQuota();
  const coverage = useCoverage();
  return (
    <>
      <h1>Datos</h1>
      <section aria-labelledby="cuota">
        <h2 id="cuota">Cuota del proveedor</h2>
        <Loaded query={quota} name="cuota">
          {(data) => <Quota data={data} />}
        </Loaded>
      </section>
      <section aria-labelledby="cobertura">
        <h2 id="cobertura">Cobertura</h2>
        <Loaded query={coverage} name="cobertura">
          {(data) => <Coverage data={data} />}
        </Loaded>
      </section>
      <section aria-labelledby="ingestas">
        <h2 id="ingestas">Ingestas</h2>
        <Runs />
      </section>
      <Jobs />
    </>
  );
}
