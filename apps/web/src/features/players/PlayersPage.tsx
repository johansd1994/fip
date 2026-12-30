import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router';
import { useTitle } from '../../app/useTitle';
import { Loaded } from '../../components/states';
import { DEBOUNCE_MS } from '../../lib/useDebounced';
import { FilterBar } from '../dashboard/FilterBar';
import { readFilters } from '../dashboard/filters';
import { useLeagues } from '../dashboard/queries';
import { NoPlayer, PlayerDetail } from './PlayerDetail';
import { PlayerResults } from './PlayerSearch';
import { CURRENT_TEAM_LIMITS } from './PlayerTeams';
import { MIN_SEARCH } from './queries';

/** The text box, written to the URL once the typing stops. */
function useSearchText() {
  const [search, setSearch] = useSearchParams();
  const q = search.get('q') ?? '';
  const [box, setBox] = useState({ q, sent: q, text: q });
  // Back and forward rewrite the box; our own writing does not.
  if (box.q !== q) setBox({ q, sent: q, text: q === box.sent ? box.text : q });

  useEffect(() => {
    if (box.text === q) return;
    const timer = setTimeout(() => {
      const next = new URLSearchParams(search);
      if (box.text) next.set('q', box.text);
      else next.delete('q');
      setBox((current) => ({ ...current, sent: box.text }));
      setSearch(next, { replace: true });
    }, DEBOUNCE_MS);
    return () => clearTimeout(timer);
  }, [box.text, q, search, setSearch]);

  const type = (text: string) => setBox((current) => ({ ...current, text }));
  return [box.text, type, q.trim()] as const;
}

export function PlayersPage() {
  useTitle('Jugadores');
  const [search, setSearch] = useSearchParams();
  const [text, type, asked] = useSearchText();
  const leagues = useLeagues();
  // All seasons unless one is chosen: statistics exist for very few matches.
  const filters = readFilters(search, leagues.data ?? [], true);
  const player = search.get('player');
  const id = Number(player);
  const valid = /^[1-9]\d*$/.test(player ?? '') && Number.isSafeInteger(id);

  function change(changes: Record<string, string>) {
    const next = new URLSearchParams(search);
    for (const [name, value] of Object.entries(changes)) {
      if (value && value !== 'all') next.set(name, value);
      else next.delete(name);
    }
    setSearch(next);
  }

  return (
    <>
      <h1>Jugadores</h1>
      <label className="search">
        Buscar jugador
        <input
          type="search"
          value={text}
          maxLength={100}
          aria-describedby="ayuda-busqueda"
          onChange={(event) => type(event.target.value)}
        />
      </label>
      <p className="meta" id="ayuda-busqueda">
        Escribe al menos {MIN_SEARCH} caracteres del nombre; no importan las tildes ni las
        mayúsculas. {CURRENT_TEAM_LIMITS}
      </p>
      <PlayerResults search={asked} />
      {player !== null && (
        <>
          <Loaded query={leagues} name="temporadas">
            {(found) => (
              <FilterBar filters={filters} leagues={found} onChange={change} withLeague={false} />
            )}
          </Loaded>
          {!valid ? (
            <NoPlayer />
          ) : filters.problem ? (
            <p className="state error" role="alert">
              {filters.problem}
            </p>
          ) : (
            <PlayerDetail id={id} query={filters.query} />
          )}
        </>
      )}
    </>
  );
}
