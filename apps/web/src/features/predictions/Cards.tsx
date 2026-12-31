import { useId } from 'react';
import { Link } from 'react-router';
import type { Schemas } from '../../lib/api';
import { formatDate, formatDateTime, formatNumber, formatPercent } from '../../lib/format';
import { StartedNotice, useHasStarted } from './Forecast';
import { cardWarning } from './labels';

type Team = Schemas['CardsTeam'];

function TeamRisk({ name, team }: { name: string; team: Team }) {
  const label = useId();
  if (team.sheet_date === null || team.players_at_risk.length === 0) {
    return <p className="missing">{name}: sin titulares probables.</p>;
  }
  return (
    <>
      <p id={label}>
        {name} <span className="meta">· planilla del {formatDate(team.sheet_date)}</span>
      </p>
      <ul className="risks" aria-labelledby={label}>
        {team.players_at_risk.map(({ player, probability }) => (
          <li key={player.id}>
            <Link to={`/players?player=${player.id}`}>{player.name}</Link>{' '}
            <b>{formatPercent(probability)}</b>
          </li>
        ))}
      </ul>
    </>
  );
}

/** The card forecast of one match, the same in the list and on the match page. */
export function Cards(props: {
  home: Schemas['Ref'];
  away: Schemas['Ref'];
  cards: Schemas['Cards'];
  kickoff: string | undefined;
  /** h3 under the section of the match page, h4 under each match of the list. */
  level: 3 | 4;
  /** The list folds the players away: a week has dozens of matches. */
  folded?: boolean;
  /** The winner prediction above already says that the match started. */
  startSaid?: boolean;
}) {
  const { cards, level, folded } = props;
  const started = useHasStarted(props.kickoff);
  const Heading = level === 3 ? 'h3' : 'h4';
  const teams = [
    { name: props.home.name, team: cards.home },
    { name: props.away.name, team: cards.away },
  ];
  const starters = 'Titulares probables con más riesgo';
  const players = (
    <>
      <p className="meta">
        Probabilidad de recibir amarilla si el jugador es titular. Salen de la última planilla de
        liga de cada equipo, no de la alineación anunciada.
      </p>
      {teams.map(({ name, team }, side) => (
        <TeamRisk key={side} name={name} team={team} />
      ))}
    </>
  );
  return (
    <div className="booking">
      <Heading>Tarjetas</Heading>
      {started && !props.startSaid && <StartedNotice what="El cálculo de tarjetas se hizo" />}
      {cards.warnings.map((code) => (
        <p key={code} className="warning">
          {cardWarning(code)}
        </p>
      ))}
      <dl className="estimates">
        <div>
          <dt>Amarillas esperadas</dt>
          {teams.map(({ name, team }, side) => (
            <dd key={side}>
              {name}: <b>{formatNumber(team.expected_yellows, 2)}</b> (promedio de la liga:{' '}
              {formatNumber(team.league_mean, 2)})
            </dd>
          ))}
        </div>
        <div>
          <dt>Total del partido</dt>
          <dd>
            {formatNumber(cards.expected_total, 2)} · 5 o más: {formatPercent(cards.five_or_more)}
          </dd>
        </div>
        <div>
          <dt>Rojas: promedio de la liga, no un pronóstico de este partido</dt>
          <dd>Un equipo recibe roja en el {formatPercent(cards.league_red_rate)} de sus partidos.</dd>
        </div>
      </dl>
      {folded ? (
        <details>
          <summary>{starters}</summary>
          {players}
        </details>
      ) : (
        <>
          <p>
            <b>{starters}</b>
          </p>
          {players}
        </>
      )}
      <p className="meta">
        Cuentan jugadores amonestados: una segunda amarilla no se cuenta aparte. Calculadas antes
        del inicio, el {formatDateTime(cards.computed_at)} (hora de Bogotá).
      </p>
    </div>
  );
}
