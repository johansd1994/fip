import { useState } from 'react';
import { ErrorState } from '../../components/states';
import type { Schemas } from '../../lib/api';
import { useDebounced } from '../../lib/useDebounced';
import type { Filters } from '../dashboard/filters';
import { useTeams } from './queries';

type Props = {
  label: string;
  searchLabel: string;
  none: string;
  value: number | null;
  /** Of the chosen team, which the list may not hold. */
  chosen: Schemas['Ref'] | undefined;
  /** Chosen in the other selector, so not offered here. */
  other: number | null;
  filters: Filters;
  onChange: (id: string) => void;
};

export function TeamPicker(props: Props) {
  const [text, setText] = useState('');
  const teams = useTeams(useDebounced(text.trim()), props.filters);
  const found = teams.data?.items ?? [];
  const items = found.filter((team) => team.id !== props.other);
  if (props.value !== null && !items.some((team) => team.id === props.value)) {
    items.unshift(props.chosen ?? { id: props.value, name: `Equipo n.º ${props.value}` });
  }
  const repeated = (name: string) => items.filter((team) => team.name === name).length > 1;
  return (
    <div className="picker">
      <label>
        {props.searchLabel}
        <input
          type="search"
          value={text}
          maxLength={100}
          onChange={(event) => setText(event.target.value)}
        />
      </label>
      <label>
        {props.label}
        <select value={props.value ?? ''} onChange={(event) => props.onChange(event.target.value)}>
          <option value="">{props.none}</option>
          {items.map((team) => (
            <option key={team.id} value={team.id}>
              {team.name}
              {repeated(team.name) && ` (n.º ${team.id})`}
            </option>
          ))}
        </select>
      </label>
      {teams.isPending && !teams.error && <span className="meta">Cargando equipos…</span>}
      {teams.data && found.length === 0 && (
        <span className="meta">Ningún equipo coincide con la búsqueda.</span>
      )}
      {teams.data?.next_cursor && (
        <span className="meta">Hay más equipos: escribe parte del nombre.</span>
      )}
      {Boolean(teams.error) && (
        <ErrorState error={teams.error} onRetry={() => void teams.refetch()} />
      )}
    </div>
  );
}
