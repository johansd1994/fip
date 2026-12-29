import { Empty, Loaded, Provenance } from '../../components/states';
import type { Schemas } from '../../lib/api';
import { formatNumber, formatPercent } from '../../lib/format';
import { familyLabel } from '../match/labels';
import { usePerformance } from './queries';

type Found = Schemas['Performance'];
type Scores = Schemas['Scores'];

const loss = (value: number | null) => (value === null ? 'Sin dato' : formatNumber(value, 3));

function references(found: Found): [string, Scores][] {
  const rows: [string, Scores][] = [];
  const { champion, goals_model: goals } = found;
  if (champion) rows.push([`${familyLabel(champion.family)} (ganador)`, champion]);
  if (goals) rows.push([`${familyLabel(goals.family)} (goles)`, goals]);
  rows.push(['Frecuencias de la liga (sin modelo)', found.league_frequencies]);
  return rows;
}

function Figures({ found }: { found: Found }) {
  const { matches } = found;
  const hits = (value: number | null) =>
    value === null
      ? 'Sin dato'
      : `${formatNumber(value)} de ${formatNumber(matches)} (${formatPercent(value / matches)})`;
  return (
    <div className="scroll" role="region" aria-label="Tabla de aciertos" tabIndex={0}>
      <table className="figures dense" aria-label="Aciertos y errores de las predicciones">
        <thead>
          <tr>
            {['Referencia', 'Aciertos del favorito', 'LogLoss', 'Brier'].map((head) => (
              <th key={head} scope="col">
                {head}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {references(found).map(([name, scores]) => (
            <tr key={name}>
              <th scope="row">{name}</th>
              <td>{hits(scores.hits)}</td>
              <td>{loss(scores.log_loss)}</td>
              <td>{loss(scores.brier)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Measured({ found }: { found: Found }) {
  if (found.matches === 0) {
    return (
      <Empty>
        Todavía no hay partidos medidos: ninguno con predicción previa tiene resultado guardado.
      </Empty>
    );
  }
  return (
    <>
      <p>Partidos medidos: {formatNumber(found.matches)}</p>
      {!found.enough_sample && <p className="notice">Todavía son pocos partidos para concluir</p>}
      {!found.champion && <p className="state">No hay un modelo campeón registrado.</p>}
      <Figures found={found} />
      <p className="meta">
        Acierto: ocurrió el resultado al que se daba más probabilidad. LogLoss y Brier miden lo
        lejos que quedaron las probabilidades de lo que pasó: cuanto más bajo, mejor. Las
        frecuencias de la liga son la referencia sin modelo (cuántas veces gana el local, hay
        empate o gana el visitante): un modelo aporta algo si queda por debajo.
      </p>
      <Provenance source={found.source} asOf={found.as_of} freshness={found.freshness} />
    </>
  );
}

export function Performance() {
  const performance = usePerformance();
  return (
    <section aria-labelledby="como-va">
      <h2 id="como-va">Cómo va</h2>
      <p className="meta">
        Predicciones guardadas antes del inicio, de todas las competiciones con modelo. El filtro
        de competición no cambia estas cifras.
      </p>
      <Loaded query={performance} name="rendimiento">
        {(found) => <Measured found={found} />}
      </Loaded>
    </section>
  );
}
