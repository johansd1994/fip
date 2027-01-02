import { useEffect, useRef } from 'react';
import { Link, useNavigationType } from 'react-router';
import { LineChart } from '../../components/chart/LineChart';
import { Empty, Loaded } from '../../components/states';
import type { Schemas } from '../../lib/api';
import { formatPercent, formatTime } from '../../lib/format';
import { CORRECTED, minuteLabel, periodLabel, reasonLabel, REGRESSED } from './labels';
import { MatchSummary } from './MatchSummary';
import { useHistory } from './queries';

type Match = Schemas['LiveMatch'];
type State = Schemas['LiveStateItem'];

const OUTCOMES = [
  ['home', 'Local'],
  ['draw', 'Empate'],
  ['away', 'Visita'],
] as const;

const pair = (found: Schemas['Pair'] | null) =>
  found ? `${found.home} – ${found.away}` : <span className="missing">Sin dato</span>;

function Evolution({ states }: { states: State[] }) {
  const predicted = states.some((state) => state.prediction);
  return (
    <>
      {predicted && (
        <LineChart
          label="Evolución de las probabilidades de local, empate y visita en cada observación; la tabla tiene los mismos datos."
          categories={states.map((state) => formatTime(state.observed_at))}
          lines={OUTCOMES.map(([key, name]) => ({
            name,
            values: states.map((state) => state.prediction?.probabilities[key] ?? null),
          }))}
          xName="Observado (hora de Bogotá)"
          yName="Probabilidad"
          percent
        />
      )}
      <p className="meta">
        Cada cambio observado, del más antiguo al más reciente. Expulsados: local – visita.
      </p>
      <div className="scroll tall" role="region" aria-label="Tabla de la evolución" tabIndex={0}>
        <table className="figures dense history" aria-label="Cada cambio observado">
          <thead>
            <tr>
              {['Visto', 'Momento', 'Marcador', 'Expulsados'].map((title) => (
                <th key={title} scope="col">
                  {title}
                </th>
              ))}
              {OUTCOMES.map(([key, name]) => (
                <th key={key} scope="col">
                  {name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {states.map((state) => (
              <tr key={state.revision_no}>
                <th scope="row">{formatTime(state.observed_at)}</th>
                <td>
                  {periodLabel(state.status)}, {minuteLabel(state.minute, state.added_time)}
                </td>
                <td>{pair(state.score)}</td>
                <td>{pair(state.red_cards)}</td>
                {state.prediction ? (
                  OUTCOMES.map(([key]) => (
                    <td key={key}>{formatPercent(state.prediction!.probabilities[key])}</td>
                  ))
                ) : (
                  <td colSpan={OUTCOMES.length} className="missing">
                    {reasonLabel(state.unavailable_reason)}
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

function Notices({ states }: { states: State[] }) {
  const found = states.flatMap((state) =>
    [state.corrected && CORRECTED, state.minute_regressed && REGRESSED]
      .filter((text) => typeof text === 'string')
      .map((text) => ({ key: `${state.revision_no}-${text}`, at: state.observed_at, text })),
  );
  if (!found.length) return null;
  return (
    <ul className="results" aria-label="Correcciones y avisos">
      {found.map((notice) => (
        <li key={notice.key}>
          {formatTime(notice.at)}: {notice.text}
        </li>
      ))}
    </ul>
  );
}

function History({ id }: { id: number }) {
  const history = useHistory(id);
  return (
    <Loaded query={history} name="la evolución del partido">
      {(states) =>
        states.length ? (
          <>
            <Notices states={states} />
            <Evolution states={states} />
          </>
        ) : (
          <Empty>Todavía no hay observaciones de este partido.</Empty>
        )
      }
    </Loaded>
  );
}

/** The match named in the address, so that a reload and Back keep their meaning. */
export function Chosen({ match }: { match: Match }) {
  const heading = useRef<HTMLHeadingElement>(null);
  // Only a link moves the reader: not opening the address, reloading it or Back.
  const asked = useNavigationType() !== 'POP';
  useEffect(() => {
    if (asked) heading.current?.focus();
  }, [match.id, asked]);
  return (
    <section className="chosen" aria-labelledby="elegido">
      <h2 id="elegido" ref={heading} tabIndex={-1}>
        Partido elegido: {match.home.name} contra {match.away.name}
      </h2>
      <p className="actions">
        <Link to={`/fixtures/${match.id}`}>Ver la página del partido</Link>
        <Link to="/live">Cerrar partido</Link>
      </p>
      <MatchSummary match={match} />
      <p className="meta">
        Límites: se actualiza cada varios minutos y no hay cronología de eventos. El contador de
        expulsados del proveedor no distingue a un suplente o alguien del banco, así que el cálculo
        puede descontar un jugador que no estaba en el campo.
      </p>
      <History id={match.id} />
    </section>
  );
}
