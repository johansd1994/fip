import { useSearchParams } from 'react-router';
import { useTitle } from '../../app/useTitle';
import { ErrorState, Loading } from '../../components/states';
import { FilterBar } from './FilterBar';
import { readFilters } from './filters';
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

  function content() {
    if (leagues.isPending) return <Loading label="Cargando competiciones…" />;
    if (leagues.isError) {
      return <ErrorState error={leagues.error} onRetry={() => void leagues.refetch()} />;
    }
    const filters = readFilters(search, leagues.data);
    return (
      <>
        <FilterBar filters={filters} leagues={leagues.data} onChange={change} />
        {filters.problem ? (
          <p className="state error" role="alert">
            {filters.problem}
          </p>
        ) : (
          <>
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
                completo.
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
      {content()}
    </>
  );
}
