import { useSearchParams } from 'react-router';
import { useTitle } from '../../app/useTitle';
import { SeasonNotice } from '../../components/SeasonNotice';
import { Loaded } from '../../components/states';
import { FilterBar } from './FilterBar';
import { readFilters, type League } from './filters';
import { Kpis } from './Kpis';
import { MatchList } from './MatchList';
import { useLeagues } from './queries';

export function DashboardPage() {
  useTitle('Inicio');
  const [search, setSearch] = useSearchParams();
  const leagues = useLeagues();

  function change(changes: Record<string, string>) {
    const next = new URLSearchParams(search);
    for (const [name, value] of Object.entries(changes)) {
      if (value) next.set(name, value);
      else next.delete(name);
    }
    setSearch(next);
  }

  function content(found: League[]) {
    const filters = readFilters(search, found);
    return (
      <>
        <FilterBar filters={filters} leagues={found} onChange={change} />
        {filters.problem ? (
          <p className="state error" role="alert">
            {filters.problem}
          </p>
        ) : (
          <>
            <SeasonNotice season={filters.season} leagueId={filters.leagueId} leagues={found} />
            <section aria-labelledby="indicadores">
              <h2 id="indicadores">Indicadores</h2>
              {filters.leagueId === null ? (
                <p className="state">
                  Elige una competición para ver sus indicadores. No se suman competiciones
                  distintas.
                </p>
              ) : (
                <Kpis leagueId={filters.leagueId} query={filters.query} />
              )}
            </section>
            <section aria-labelledby="partidos">
              <h2 id="partidos">Partidos</h2>
              <p className="meta">
                En orden cronológico. Horas de Bogotá; las fechas del filtro incluyen el día
                completo. El marcador de un partido terminado es el de los 90 minutos.
              </p>
              <MatchList leagueId={filters.leagueId} query={filters.query} />
            </section>
          </>
        )}
      </>
    );
  }

  return (
    <>
      <h1>Inicio</h1>
      <Loaded query={leagues} name="competiciones">
        {content}
      </Loaded>
    </>
  );
}
