import type { ReactNode } from 'react';
import { useSearchParams } from 'react-router';
import { useTitle } from '../../app/useTitle';
import { Empty, Loaded, Provenance } from '../../components/states';
import { formatDateTime, formatNumber } from '../../lib/format';
import { familyLabel } from '../match/labels';
import { useModels } from '../match/queries';
import { Calibration, OUTCOMES } from './Calibration';
import { Comparison } from './Comparison';
import {
  intervalText,
  METRICS,
  modelName,
  score,
  segmentName,
  SPLIT_NAMES,
  STATES,
  type Model,
} from './labels';
import { useModelMetrics } from './queries';

const lossOf = (model: Model, split: string) => model.log_loss.find((row) => row.split === split);

function Select(props: {
  label: string;
  value: string;
  options: [value: string, label: string][];
  onChange: (value: string) => void;
}) {
  return (
    <label>
      {props.label}
      <select value={props.value} onChange={(event) => props.onChange(event.target.value)}>
        {props.options.map(([value, label]) => (
          <option key={value} value={value}>
            {label}
          </option>
        ))}
      </select>
    </label>
  );
}

function LossCell({ model, split }: { model: Model; split: string }) {
  const found = lossOf(model, split);
  if (!found) return <td>Sin dato</td>;
  return (
    <td>
      {found.value === null ? (
        'Sin dato'
      ) : (
        <>
          {score(found.value)} <span className="nowrap">{intervalText(found)}</span>
        </>
      )}
      <span className="line meta">n = {formatNumber(found.n)}</span>
    </td>
  );
}

function Versions({ models, among }: { models: Model[]; among: Model[] }) {
  return (
    <div className="scroll" tabIndex={0} role="group" aria-label="Tabla desplazable: versiones">
      <table className="figures dense" aria-label="Versiones evaluadas">
        <thead>
          <tr>
            <th scope="col">Modelo</th>
            <th scope="col">Estado</th>
            <th scope="col">Elegido por la regla</th>
            <th scope="col">LogLoss en validación [IC 95 %]</th>
            <th scope="col">LogLoss en test [IC 95 %]</th>
          </tr>
        </thead>
        <tbody>
          {models.map((model) => (
            <tr key={model.id}>
              <th scope="row">{modelName(model, among)}</th>
              <td>{STATES[model.state] ?? model.state}</td>
              <td>{model.chosen_by_rule ? 'Sí' : 'No'}</td>
              <LossCell model={model} split="validation" />
              <LossCell model={model} split="test" />
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Others({ models }: { models: Model[] }) {
  if (!models.length) return null;
  return (
    <>
      <h3>Otras versiones registradas (sin evaluación de test)</h3>
      <div className="scroll" tabIndex={0} role="group" aria-label="Tabla desplazable: otras versiones">
        <table className="figures" aria-label="Otras versiones registradas">
          <thead>
            <tr>
              <th scope="col">Modelo</th>
              <th scope="col">Versión</th>
              <th scope="col">Estado</th>
              <th scope="col">LogLoss en validación [IC 95 %]</th>
            </tr>
          </thead>
          <tbody>
            {models.map((model) => (
              <tr key={model.id}>
                <th scope="row">{familyLabel(model.family)}</th>
                <td>{model.id}</td>
                <td>{STATES[model.state] ?? model.state}</td>
                <LossCell model={model} split="validation" />
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

function Details({ models }: { models: Model[] }) {
  return (
    <details>
      <summary>Detalle de cada versión</summary>
      {models.map((model) => (
        <section key={model.id} aria-label={`Versión ${model.id}`}>
          <h3>
            {familyLabel(model.family)}: {model.id}
          </h3>
          <dl className="facts">
            {(
              [
                ['Objetivo y fase', `${model.target}, ${model.phase}`],
                ['Versión de features', model.feature_version],
                ['Hash de la evaluación', model.evaluation_sha256],
                ['Revisión del código', model.code_revision],
                ['Registrada', `${formatDateTime(model.created_at)} (hora de Bogotá)`],
              ] as const
            ).map(([term, value]) => (
              <div key={term}>
                <dt>{term}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>
        </section>
      ))}
    </details>
  );
}

function Lab({ models, provenance }: { models: Model[]; provenance: ReactNode }) {
  const [search, setSearch] = useSearchParams();
  const byFamily = [...models].sort(
    (a, b) => a.family.localeCompare(b.family) || a.id.localeCompare(b.id),
  );
  // Compared are the versions the final evaluation measured; the rest are only listed.
  const tested = byFamily.filter((model) => lossOf(model, 'test'));
  const compared = tested.length ? tested : byFamily;
  const others = byFamily.filter((model) => !compared.includes(model));
  const results = useModelMetrics(compared.map((model) => model.id));

  const stored = results.flatMap((result) => result.data?.metrics ?? []);
  const offered = (name: string, value: string[], fallback: string) => {
    const asked = search.get(name);
    return asked !== null && value.includes(asked) ? asked : fallback;
  };
  const metrics = Object.keys(METRICS).filter((key) => stored.some((row) => row.metric === key));
  const leagues = [...new Set(stored.map((row) => row.segment))]
    .filter((segment) => segment !== 'all' && segment !== 'new_teams')
    .sort((a, b) => segmentName(a).localeCompare(segmentName(b)));
  const segments = [
    'all',
    ...leagues,
    ...(stored.some((row) => row.segment === 'new_teams') ? ['new_teams'] : []),
  ];
  const split = offered('split', ['validation', 'test'], 'validation') as 'validation' | 'test';
  const metric = offered('metric', metrics, 'log_loss');
  const segment = offered('segment', segments, 'all');
  const outcome = offered('outcome', Object.keys(OUTCOMES), 'home');
  const champion = models.find((model) => model.state === 'champion');
  const ids = byFamily.map((model) => model.id);
  const first = offered('a', ids, champion?.id ?? compared[0].id);
  const second = offered('b', ids.filter((id) => id !== first), '');

  function change(name: string, value: string, fallback: string) {
    const next = new URLSearchParams(search);
    if (value === fallback) next.delete(name);
    else next.set(name, value);
    setSearch(next);
  }
  const versions = byFamily.map((model): [string, string] => [model.id, modelName(model, compared)]);

  return (
    <>
      <p className="state">
        La elección se hizo con la validación (2023/24). El test (2024/25) se abrió una sola vez,
        con todo ya congelado: mide y no elige. Desde esta pantalla no se promueven modelos; eso se
        hace por comando (<code>python -m src.pipelines.models.cli promote</code>).
      </p>
      <h2>Versiones</h2>
      <Versions models={compared} among={compared} />
      <Others models={others} />
      <Details models={byFamily} />
      {provenance}

      <section aria-labelledby="comparacion">
        <h2 id="comparacion">Comparación</h2>
        <div className="filters">
          <Select
            label="Evaluación"
            value={split}
            options={Object.entries(SPLIT_NAMES)}
            onChange={(value) => change('split', value, 'validation')}
          />
          <Select
            label="Métrica"
            value={metric}
            options={metrics.map((key) => [key, METRICS[key].name])}
            onChange={(value) => change('metric', value, 'log_loss')}
          />
          <Select
            label="Segmento"
            value={segment}
            options={segments.map((key) => [key, segmentName(key)])}
            onChange={(value) => change('segment', value, 'all')}
          />
        </div>
        <p className="meta">
          El único periodo que publica la API es la temporada de cada evaluación; no hay métricas
          por mes.
        </p>
        <Comparison
          models={compared}
          results={results}
          split={split}
          metric={metric}
          segment={segment}
          crowned={champion !== undefined}
        />
      </section>

      <section aria-labelledby="calibracion">
        <h2 id="calibracion">Calibración</h2>
        <p>
          Cuando se publicó una probabilidad de cierto tramo, ¿con qué frecuencia ocurrió? Usa las
          predicciones publicadas, sin calibrar, de todas las ligas en {SPLIT_NAMES[split]}.
        </p>
        <div className="filters">
          <Select
            label="Versión"
            value={first}
            options={versions}
            onChange={(value) => change('a', value, champion?.id ?? compared[0].id)}
          />
          <Select
            label="Comparar con"
            value={second}
            options={[['', 'Sin comparación'], ...versions.filter(([id]) => id !== first)]}
            onChange={(value) => change('b', value, '')}
          />
          <Select
            label="Resultado"
            value={outcome}
            options={Object.entries(OUTCOMES)}
            onChange={(value) => change('outcome', value, 'home')}
          />
        </div>
        <Calibration
          models={byFamily}
          compared={compared}
          ids={second ? [first, second] : [first]}
          split={split}
          outcome={outcome}
        />
      </section>
    </>
  );
}

export function ModelsPage() {
  useTitle('Modelos');
  const models = useModels();
  return (
    <>
      <h1>Modelos</h1>
      <Loaded query={models} name="modelos">
        {(data) =>
          data.items.length ? (
            <Lab
              models={data.items}
              provenance={
                <Provenance source={data.source} asOf={data.as_of} freshness={data.freshness} />
              }
            />
          ) : (
            <Empty>No hay versiones de modelo registradas.</Empty>
          )
        }
      </Loaded>
    </>
  );
}
