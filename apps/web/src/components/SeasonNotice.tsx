import type { Schemas } from '../lib/api';
import { formatDateTime, seasonInProgress, seasonLabel } from '../lib/format';

type Props = {
  season: string;
  /** Null for every competition. */
  leagueId: number | null;
  leagues: Schemas['League'][];
  now?: Date;
};

/** Says that a season is not over, and how far its stored results reach. */
export function SeasonNotice({ season, leagueId, leagues, now }: Props) {
  if (!seasonInProgress(season, now)) return null;
  const chosen = leagues.filter((league) => leagueId === null || league.id === leagueId);
  const dates = chosen
    .map((league) => league.seasons.find((item) => item.season === season)?.last_result_at)
    .filter((date) => date != null)
    .sort((a, b) => Date.parse(a) - Date.parse(b));

  let text: string;
  if (!dates.length) {
    const what = leagueId === null ? 'de esta temporada' : 'de esta competición en esta temporada';
    text = `No hay resultados guardados ${what}. Puede que falten partidos.`;
  } else {
    // The oldest one: every competition with results reaches at least that far.
    const date = `${formatDateTime(dates[0])} (hora de Bogotá)`;
    text =
      leagueId === null
        ? `Cada competición con resultados guardados llega al menos hasta el ${date}.`
        : `Último resultado guardado: partido del ${date}.`;
    text += ' Puede que falten partidos posteriores.';
    if (dates.length < chosen.length) {
      text += ' Hay competiciones sin resultados guardados en esta temporada.';
    }
  }
  return (
    <p className="notice" role="note" aria-label="Temporada en curso">
      Temporada {seasonLabel(season)} en curso. {text}
    </p>
  );
}
