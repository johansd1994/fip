import type { CSSProperties, ReactNode } from 'react';
import { Loaded } from '../../components/states';
import type { Schemas } from '../../lib/api';
import { formatNumber, formatPercent } from '../../lib/format';
import { familyLabel, noPrediction } from './labels';
import { useModels, usePrediction } from './queries';

type Fixture = Schemas['FixtureDetail'];
type Found = Schemas['Prediction'];
type Score = Schemas['Score'] | null;

const GOAL_FAMILIES = new Set(['m2', 'm3']);

/** Chosen on validation only: test figures must not pick what is shown. */
function goalModel(models: Schemas['Model'][], shown: Found): string | undefined {
  const lossOn = (model: Schemas['Model'], split: string) =>
    model.log_loss.find((metric) => metric.split === split && metric.segment === 'all')?.value;
  return models
    .filter(
      (model) =>
        GOAL_FAMILIES.has(model.family) &&
        model.phase === shown.phase &&
        model.state !== 'retired' &&
        // A version without figures for this split has nothing published for it.
        lossOn(model, shown.evaluation_split) != null,
    )
    .sort(
      (a, b) =>
        (lossOn(a, 'validation') ?? Infinity) - (lossOn(b, 'validation') ?? Infinity) ||
        a.id.localeCompare(b.id),
    )[0]?.id;
}

function Grid(props: { fixture: Fixture; score: Score; shown: Found; source: Found }) {
  const { fixture, score, shown, source } = props;
  const distribution = source.joint_distribution;
  if (!distribution) {
    return <p className="state">Este modelo no publica una matriz para este partido.</p>;
  }
  const { matrix, tail } = distribution;
  const max = Math.max(...matrix.flat());
  const beyond = score && matrix[score.home]?.[score.away] === undefined;
  const goals = source.expected_goals;
  const title = `Probabilidad de cada marcador (%), modelo ${familyLabel(distribution.family)}`;
  return (
    <>
      <p>
        {shown.model_version === source.model_version
          ? `Modelo ${source.model_version}, el mismo de las probabilidades.`
          : `Sale de ${familyLabel(source.family)} (${source.model_version}), no del campeón ${familyLabel(shown.family)}, que no estima goles. Sus probabilidades de local, empate y visitante pueden diferir.`}
      </p>
      <p className="meta">
        Filas: goles de {fixture.home.name}. Columnas: goles de {fixture.away.name}.
        {score && !beyond && ' ★ marca el marcador real a los 90 minutos.'}
      </p>
      <div className="scroll" tabIndex={0} role="group" aria-label="Matriz desplazable">
        <table className="matrix" aria-label={title}>
          <thead>
            <tr>
              <th scope="col">
                <span className="hidden">
                  Goles de {fixture.home.name} \ goles de {fixture.away.name}
                </span>
              </th>
              {matrix[0].map((_, goals) => (
                <th key={goals} scope="col">
                  {goals}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {matrix.map((row, home) => (
              <tr key={home}>
                <th scope="row">{home}</th>
                {row.map((value, away) => {
                  const real = score?.home === home && score.away === away;
                  return (
                    <td
                      key={away}
                      className={real ? 'real' : undefined}
                      style={{ '--heat': `${max ? (value / max) * 40 : 0}%` } as CSSProperties}
                    >
                      {formatPercent(value).replace(' %', '')}
                      {real && (
                        <>
                          <span aria-hidden="true">★</span>
                          <span className="hidden"> marcador real</span>
                        </>
                      )}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {beyond && (
        <p>
          El marcador real {score.home} – {score.away} queda fuera de la cuadrícula.
        </p>
      )}
      <p>Fuera de la cuadrícula: {formatPercent(tail, 1)}</p>
      {goals && (
        <p>
          Goles esperados: {fixture.home.name} {formatNumber(goals.home, 2)} · {fixture.away.name}{' '}
          {formatNumber(goals.away, 2)}
        </p>
      )}
    </>
  );
}

function Section({ children }: { children: ReactNode }) {
  return (
    <section aria-labelledby="matriz">
      <h2 id="matriz">Matriz de marcadores</h2>
      {children}
    </section>
  );
}

function OtherModel(props: { fixture: Fixture; score: Score; shown: Found; version: string }) {
  const prediction = usePrediction(props.fixture.id, props.version);
  return (
    <Loaded query={prediction} name="matriz">
      {(data) =>
        data.prediction ? (
          <Grid {...props} source={data.prediction} />
        ) : (
          <p className="state">{noPrediction(data.unavailable_reason)}</p>
        )
      }
    </Loaded>
  );
}

function Chosen(props: { fixture: Fixture; score: Score; shown: Found }) {
  const models = useModels();
  return (
    <Loaded query={models} name="modelos">
      {(data) => {
        const version = goalModel(data.items, props.shown);
        return version ? (
          <OtherModel {...props} version={version} />
        ) : (
          <p className="state">No hay un modelo de goles publicado para este periodo.</p>
        );
      }}
    </Loaded>
  );
}

export function ScoreMatrix(props: { fixture: Fixture; score: Score; shown: Found }) {
  return (
    <Section>
      {props.shown.joint_distribution ? (
        <Grid {...props} source={props.shown} />
      ) : (
        <Chosen {...props} />
      )}
    </Section>
  );
}
