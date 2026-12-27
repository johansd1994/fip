import { seasonLabel } from '../../lib/format';
import { ALL_SEASONS, type Filters, type League } from './filters';

type Props = {
  filters: Filters;
  leagues: League[];
  onChange: (changes: Record<string, string>) => void;
  /** False where the API cannot filter by competition. */
  withLeague?: boolean;
};

export function FilterBar({ filters, leagues, onChange, withLeague = true }: Props) {
  const seasons = [...filters.seasons];
  // A season from a shared link may hold nothing; it still has to be shown.
  if (filters.season !== ALL_SEASONS && !seasons.includes(filters.season)) {
    seasons.push(filters.season);
  }
  return (
    <div className="filters">
      {withLeague && (
        <label>
          Competición
          <select
            value={filters.leagueId ?? ''}
            onChange={(event) => onChange({ league: event.target.value })}
          >
            <option value="">Todas las competiciones</option>
            {leagues.map((league) => (
              <option key={league.id} value={league.id}>
                {league.name}
              </option>
            ))}
          </select>
        </label>
      )}
      <label>
        Temporada
        <select value={filters.season} onChange={(event) => onChange({ season: event.target.value })}>
          {seasons.map((season) => (
            <option key={season} value={season}>
              {seasonLabel(season)}
            </option>
          ))}
          <option value={ALL_SEASONS}>Todas las temporadas</option>
        </select>
      </label>
      {/* Applied together: a date being typed is not a filter yet. */}
      <form
        key={`${filters.from}|${filters.to}`}
        onSubmit={(event) => {
          event.preventDefault();
          const data = new FormData(event.currentTarget);
          onChange({ from: String(data.get('from')), to: String(data.get('to')) });
        }}
      >
        <label>
          Desde
          <input type="date" name="from" defaultValue={filters.from} />
        </label>
        <label>
          Hasta
          <input type="date" name="to" defaultValue={filters.to} />
        </label>
        <button type="submit">Aplicar fechas</button>
        {(filters.from || filters.to) && (
          <button type="button" onClick={() => onChange({ from: '', to: '' })}>
            Quitar fechas
          </button>
        )}
      </form>
    </div>
  );
}
