import { useSearchParams } from 'react-router';
import { useTitle } from '../../app/useTitle';
import { LineChart } from '../../components/chart/LineChart';
import { SeasonNotice } from '../../components/SeasonNotice';
import { Loaded } from '../../components/states';
import { ApiError, type Schemas } from '../../lib/api';
import { seasonLabel } from '../../lib/format';
import { FilterBar } from '../dashboard/FilterBar';
import { readFilters, type League } from '../dashboard/filters';
import { useLeagues } from '../dashboard/queries';
import { useTeamMetrics } from './queries';
import { Squad } from './Squad';
import { rolling, WINDOW } from './summary';
import { TeamPicker } from './TeamPicker';
import { TeamMatches, TeamSummary, type Names } from './TeamReport';

type Metrics = Schemas['TeamMetrics'];
type Side = { data: Metrics; matches: Metrics['series'] };

function teamId(value: string | null): number | null {
  const id = Number(value);
  return /^[1-9]\d*$/.test(value ?? '') && Number.isSafeInteger(id) ? id : null;
}

/** What makes two sets of figures hard to compare. */
function differences(a: Side, b: Side, league: Names): string[] {
  const sides = [a, b];
  const empty = sides.filter((side) => side.matches.length === 0);
  if (empty.length) {
    return empty.map((side) => `${side.data.team.name} no tiene partidos con estos filtros.`);
  }
  const found: string[] = [];
  const listed = (of: (side: Side) => string[]) => {
    const [left, right] = sides.map((side) => of(side).sort());
    if (left.join() === right.join()) return null;
    return `${a.data.team.name} en ${left.join(', ')}; ${b.data.team.name} en ${right.join(', ')}.`;
  };
  const competitions = listed((side) =>
    [...new Set(side.matches.map((match) => match.league_id))].map(league),
  );
  if (competitions) found.push(`Competiciones distintas: ${competitions}`);
  const seasons = listed((side) =>
    [...new Set(side.matches.map((match) => match.season))].map(seasonLabel),
  );
  if (seasons) found.push(`Temporadas distintas: ${seasons}`);
  if (a.matches.length !== b.matches.length) {
    found.push(
      `Número de partidos distinto: ${a.data.team.name} ${a.matches.length}, ${b.data.team.name} ${b.matches.length}. Compara los promedios, no los totales.`,
    );
  }
  return found;
}

function Comparison({ sides, league }: { sides: Side[]; league: Names }) {
  const [a, b] = sides;
  const warnings = a && b ? differences(a, b, league) : [];
  if (!warnings.length) return null;
  return (
    <div className="notice" role="note" aria-label="Advertencias de la comparación">
      {warnings.map((warning) => (
        <p key={warning}>{warning}</p>
      ))}
    </div>
  );
}

function Evolution({ sides, league }: { sides: Side[]; league: Names }) {
  const played = sides.filter((side) => side.matches.length > 0);
  if (!played.length) return null;
  const length = Math.max(...played.map((side) => side.matches.length));
  const lines = played.map((side) => ({ name: side.data.team.name, values: rolling(side.matches) }));
  return (
    <section aria-labelledby="evolucion">
      <h2 id="evolucion">Evolución</h2>
      <p className="meta">
        Promedio de puntos en los últimos {WINDOW} partidos (a 90 minutos; de 0 a 3). Empieza en el
        quinto partido. El eje numera los partidos de cada equipo en orden de fecha dentro de los
        filtros. En las tablas, el marcador se lee a favor – en contra.
      </p>
      {length >= WINDOW ? (
        <LineChart
          label={`Promedio de puntos en los últimos ${WINDOW} partidos de ${lines.map((line) => line.name).join(' y ')}. Las mismas cifras están en las tablas siguientes.`}
          categories={Array.from({ length }, (_, index) => String(index + 1))}
          lines={lines}
          xName="Partido n.º"
          yName="Puntos por partido"
        />
      ) : (
        <p className="state">Hacen falta al menos {WINDOW} partidos para dibujar el promedio.</p>
      )}
      {played.map((side) => (
        <TeamMatches
          key={side.data.team.id}
          name={side.data.team.name}
          matches={side.matches}
          league={league}
        />
      ))}
    </section>
  );
}

export function TeamsPage() {
  useTitle('Equipos');
  const [search, setSearch] = useSearchParams();
  const leagues = useLeagues();
  const filters = readFilters(search, leagues.data ?? []);
  const asked = [teamId(search.get('team')), teamId(search.get('vs'))];
  const twice = asked[0] !== null && asked[0] === asked[1];
  const ids = twice ? [asked[0], null] : asked;
  // The default season is only known once the competitions are.
  const ready = leagues.data !== undefined && !filters.problem;
  const first = useTeamMetrics(ids[0], filters.query, ready);
  const second = useTeamMetrics(ids[1], filters.query, ready);
  const queries = [first, second];

  function change(changes: Record<string, string>) {
    const next = new URLSearchParams(search);
    for (const [name, value] of Object.entries(changes)) {
      if (value) next.set(name, value);
      else next.delete(name);
    }
    setSearch(next);
  }

  function content(found: League[]) {
    const league: Names = (id) =>
      found.find((item) => item.id === id)?.name ?? `Competición n.º ${id}`;
    const side = (data: Metrics): Side => ({
      data,
      matches: data.series.filter(
        (match) => filters.leagueId === null || match.league_id === filters.leagueId,
      ),
    });
    const sides = queries.flatMap((query, slot) =>
      ids[slot] !== null && query.data ? [side(query.data)] : [],
    );
    return (
      <>
        <FilterBar filters={filters} leagues={found} onChange={change} />
        {!filters.problem && (
          <SeasonNotice season={filters.season} leagueId={filters.leagueId} leagues={found} />
        )}
        <TeamPicker
          label="Equipo"
          searchLabel="Buscar equipo"
          none="Elige un equipo"
          value={ids[0]}
          chosen={first.data?.team}
          other={ids[1]}
          filters={filters}
          onChange={(value) => change({ team: value })}
        />
        <TeamPicker
          label="Comparar con (opcional)"
          searchLabel="Buscar equipo para comparar"
          none="Sin comparación"
          value={ids[1]}
          chosen={second.data?.team}
          other={ids[0]}
          filters={filters}
          onChange={(value) => change({ vs: value })}
        />
        {twice && (
          <p className="notice" role="note">
            La dirección pide el mismo equipo dos veces: se muestra una sola vez. Para comparar,
            elige otro equipo.
          </p>
        )}
        {filters.problem ? (
          <p className="state error" role="alert">
            {filters.problem}
          </p>
        ) : ids[0] === null && ids[1] === null ? (
          <p className="state">Elige un equipo para ver sus indicadores.</p>
        ) : (
          <>
            <Comparison sides={sides} league={league} />
            <div className="columns">
              {queries.map((query, slot) => {
                if (ids[slot] === null) return null;
                if (!query.data && query.error instanceof ApiError && query.error.status === 404) {
                  return (
                    <p key={slot} className="state">
                      No hay ningún equipo con esta dirección.
                    </p>
                  );
                }
                return (
                  <div key={slot}>
                    <Loaded query={query} name="indicadores del equipo">
                      {(data) => (
                        <TeamSummary
                          {...side(data)}
                          filtered={filters.leagueId !== null}
                          league={league}
                        />
                      )}
                    </Loaded>
                  </div>
                );
              })}
            </div>
            {ids.map((id) => id !== null && <Squad key={id} id={id} />)}
            <Evolution sides={sides} league={league} />
          </>
        )}
      </>
    );
  }

  return (
    <>
      <h1>Equipos</h1>
      <Loaded query={leagues} name="competiciones">
        {content}
      </Loaded>
    </>
  );
}
