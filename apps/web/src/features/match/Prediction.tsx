import { Loaded } from '../../components/states';
import type { Schemas } from '../../lib/api';
import { formatDateTime, formatPercent, isFinished, sourceLabel } from '../../lib/format';
import { Cards } from '../predictions/Cards';
import { Caveat, Forecast } from '../predictions/Forecast';
import { familyLabel, noPrediction, SPLITS, warningLabel } from './labels';
import { useModels, usePrediction } from './queries';
import { ScoreMatrix } from './ScoreMatrix';

type Fixture = Schemas['FixtureDetail'];
type Found = Schemas['Prediction'];
type Outcome = keyof Schemas['Outcomes'];

/** The 90-minute result of a finished match. */
function played(fixture: Fixture): Schemas['Score'] | null {
  const revision = fixture.revision;
  return revision && isFinished(revision.status) ? revision.score : null;
}

function outcomes(fixture: Fixture): [Outcome, string][] {
  return [
    ['home', `Gana ${fixture.home.name}`],
    ['draw', 'Empate'],
    ['away', `Gana ${fixture.away.name}`],
  ];
}

function Verdict({ fixture, found }: { fixture: Fixture; found: Found }) {
  const score = played(fixture);
  if (!score) return <p>Sin resultado a 90 minutos con el que comparar.</p>;
  const real: Outcome =
    score.home > score.away ? 'home' : score.home < score.away ? 'away' : 'draw';
  const highest = Math.max(...Object.values(found.probabilities));
  const top = outcomes(fixture).filter(([key]) => found.probabilities[key] === highest);
  return (
    <>
      <p>
        <b>
          Resultado real a los 90 minutos: {fixture.home.name} {score.home} – {score.away}{' '}
          {fixture.away.name}
        </b>
      </p>
      <p>
        {top.length > 1
          ? `${top.length > 2 ? 'Los tres' : 'Dos'} resultados comparten la probabilidad más alta (${formatPercent(highest)}).`
          : `La probabilidad más alta fue «${top[0][1]}» (${formatPercent(highest)}) y ${
              top[0][0] === real ? 'ocurrió' : 'no ocurrió'
            }.`}{' '}
        Un solo partido no permite juzgar el modelo.
      </p>
    </>
  );
}

function Metadata({ found, source }: { found: Found; source: string[] | undefined }) {
  const { provenance } = found;
  const rows: [string, string][] = [
    ['Versión del modelo', found.model_version],
    ['Fase', found.phase === 'pre_match' ? 'Antes del partido (pre_match)' : found.phase],
    ['Variables', found.feature_version],
    ['Inicio conocido al evaluar', `${formatDateTime(found.kickoff_at)} (hora de Bogotá)`],
    ['Bloque de evaluación', provenance.block],
    ['Hash de la evaluación', provenance.evaluation_sha256],
    ['Hash de los parámetros', provenance.params_sha256],
    [
      'Parámetros',
      provenance.from_registered_artifact
        ? 'Los del artefacto registrado de la versión'
        : 'De un reajuste mensual de la evaluación; no están en el artefacto registrado',
    ],
  ];
  return (
    <details>
      <summary>Procedencia y detalles técnicos</summary>
      <dl className="facts">
        {rows.map(([term, value]) => (
          <div key={term}>
            <dt>{term}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      {source && (
        <p className="meta">Datos de entrenamiento de los modelos: {sourceLabel(source)}</p>
      )}
    </details>
  );
}

function Probabilities({ fixture, found }: { fixture: Fixture; found: Found }) {
  const models = useModels();
  return (
    <>
      <p className="notice">
        Evaluación retrospectiva: probabilidades calculadas con lo disponible en la fecha de corte
        para medir el modelo y publicadas después; no se publicaron antes del partido.
      </p>
      <p>
        {familyLabel(found.family)}
        {found.is_champion && ' · Modelo campeón'} ·{' '}
        {SPLITS[found.evaluation_split] ?? found.evaluation_split}
      </p>
      <ul className="outcomes" aria-label="Probabilidades a 90 minutos">
        {outcomes(fixture).map(([key, label]) => (
          <li key={key}>
            <span>{label}</span>
            <b>{formatPercent(found.probabilities[key])}</b>
            <span className="bar" aria-hidden="true">
              <span style={{ width: `${found.probabilities[key] * 100}%` }} />
            </span>
          </li>
        ))}
      </ul>
      <p className="meta">
        A 90 minutos, sin calibrar. Pueden no sumar 100 % por el redondeo.
      </p>
      <Verdict fixture={fixture} found={found} />
      {found.warnings.map((warning) => (
        <p key={warning} className="warning">
          {warningLabel(warning)}
        </p>
      ))}
      <p className="meta">
        Fuente: evaluación del modelo {found.model_version} · Datos hasta el{' '}
        {formatDateTime(found.cutoff_at)} (corte) · Publicada el{' '}
        {formatDateTime(found.published_at)} (hora de Bogotá)
      </p>
      <Metadata found={found} source={models.data?.source} />
    </>
  );
}

export function Prediction({ fixture }: { fixture: Fixture }) {
  const prediction = usePrediction(fixture.id);
  const found = prediction.data?.prediction;
  return (
    <>
      <section aria-labelledby="prediccion">
        <h2 id="prediccion">Predicción</h2>
        <Loaded query={prediction} name="predicción">
          {(data) => (
            <>
              {data.prediction ? (
                <Probabilities fixture={fixture} found={data.prediction} />
              ) : data.upcoming ? (
                <>
                  <Forecast
                    home={fixture.home}
                    away={fixture.away}
                    kickoff={fixture.revision?.kickoff_at}
                    found={data.upcoming}
                  />
                  <Caveat />
                </>
              ) : (
                <p className="state">{noPrediction(data.unavailable_reason)}</p>
              )}
              {data.cards && (
                <Cards
                  home={fixture.home}
                  away={fixture.away}
                  cards={data.cards}
                  kickoff={fixture.revision?.kickoff_at}
                  level={3}
                  startSaid={Boolean(data.upcoming)}
                />
              )}
            </>
          )}
        </Loaded>
      </section>
      {found && <ScoreMatrix fixture={fixture} score={played(fixture)} shown={found} />}
    </>
  );
}
