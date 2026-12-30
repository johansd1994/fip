import type { Schemas } from '../../lib/api';
import { formatDate, seasonLabel } from '../../lib/format';

export const NO_CURRENT_TEAM = 'Sin partidos esta temporada en las competiciones cargadas';

export const CURRENT_TEAM_LIMITS =
  'El equipo actual es el de la última planilla de la temporada en curso: un fichaje aparece con su primera planilla y quien no ha sido convocado no aparece.';

type Props = {
  current: Schemas['Player']['current_team'];
  previous: Schemas['PreviousTeam'][];
  /** Of each line, inside a list item or on the detail. */
  className?: string;
};

export function PlayerTeams({ current, previous, className = 'line meta' }: Props) {
  const history = previous
    .map((team) => `${team.name} (${team.seasons.map(seasonLabel).join(', ')})`)
    .join(' · ');
  return (
    <>
      <span className={className}>
        {current
          ? `Equipo actual: ${current.name} (última planilla: ${formatDate(current.last_sheet_at)})`
          : NO_CURRENT_TEAM}
      </span>
      {history && <span className={className}>Historial: {history}</span>}
    </>
  );
}
