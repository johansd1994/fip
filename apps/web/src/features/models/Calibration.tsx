import { axisStyle, Chart, tooltipStyle, type Color } from '../../components/chart/Chart';
import { Loaded, Provenance } from '../../components/states';
import type { Schemas } from '../../lib/api';
import { formatNumber, formatPercent } from '../../lib/format';
import { modelName, SPLIT_NAMES, type Model } from './labels';
import { useCalibration } from './queries';

export const OUTCOMES: Record<string, string> = { home: 'Local', draw: 'Empate', away: 'Visitante' };
/** Below this the report does not draw a point; here it is drawn hollow. */
const FEW = 10;

type Bin = Schemas['CalibrationBin'];
type Curve = { name: string; bins: Bin[] };

// Never by colour alone: each version also has its own stroke and marker.
const STYLES = [
  { token: '--accent', type: 'solid', symbol: 'circle', hollow: 'emptyCircle' },
  { token: '--series-2', type: 'dashed', symbol: 'diamond', hollow: 'emptyDiamond' },
];

function option({ curves }: { curves: Curve[] }, color: Color) {
  const axis = {
    ...axisStyle(color),
    type: 'value',
    min: 0,
    max: 1,
    interval: 0.2,
  };
  const percent = {
    ...axis.axisLabel,
    hideOverlap: true,
    formatter: (value: number) => formatPercent(value, 0),
  };
  const largest = Math.max(...curves.flatMap((curve) => curve.bins.map((bin) => bin.n)), 1);
  return {
    grid: { left: 64, right: 24, top: 16, bottom: 96 },
    legend: { bottom: 0, textStyle: { color: color('--text') } },
    tooltip: {
      ...tooltipStyle(color),
      trigger: 'item',
      formatter: ({ seriesName, value }: { seriesName: string; value: number[] }) =>
        value.length < 3
          ? seriesName
          : `${seriesName}<br/>Publicada: ${formatPercent(value[0])}<br/>Observada: ${formatPercent(value[1])}<br/>n = ${formatNumber(value[2])}`,
    },
    xAxis: { ...axis, axisLabel: percent, name: 'Probabilidad publicada', nameGap: 30 },
    yAxis: { ...axis, axisLabel: percent, name: 'Frecuencia observada', nameGap: 48 },
    series: [
      {
        type: 'line',
        name: 'Calibración perfecta',
        data: [
          [0, 0],
          [1, 1],
        ],
        symbol: 'none',
        lineStyle: { type: 'dotted', width: 1, color: color('--secondary') },
        itemStyle: { color: color('--secondary') },
      },
      ...curves.map((curve, index) => {
        const style = STYLES[index];
        return {
          type: 'line',
          name: curve.name,
          symbol: style.symbol, // what the legend shows
          lineStyle: { type: style.type, width: 2, color: color(style.token) },
          itemStyle: { color: color(style.token) },
          data: curve.bins
            .filter((bin) => bin.n > 0)
            .map((bin) => ({
              value: [bin.mean_predicted, bin.observed_frequency, bin.n],
              symbol: bin.n < FEW ? style.hollow : style.symbol,
              // The area grows with n.
              symbolSize: 8 + 16 * Math.sqrt(bin.n / largest),
            })),
        };
      }),
    ],
  };
}

const share = (value: number | null) => (value === null ? 'Sin dato' : formatPercent(value));
const flag = (n: number) => (n === 0 ? 'Sin partidos' : n < FEW ? 'Pocos partidos' : '');

function Bins({ name, outcome, bins }: { name: string; outcome: string; bins: Bin[] }) {
  return (
    <div
      className="scroll"
      tabIndex={0}
      role="group"
      aria-label={`Tabla desplazable: calibración de ${name}`}
    >
      <table className="figures" aria-label={`Calibración de ${name}: ${OUTCOMES[outcome]}`}>
        <caption>
          {name}: {OUTCOMES[outcome]}
        </caption>
        <thead>
          <tr>
            <th scope="col">Tramo</th>
            <th scope="col">n</th>
            <th scope="col">Probabilidad media</th>
            <th scope="col">Frecuencia observada</th>
            <th scope="col">Aviso</th>
          </tr>
        </thead>
        <tbody>
          {bins.map((bin) => (
            <tr key={bin.lower}>
              <th scope="row">
                <span className="nowrap">
                  {formatNumber(bin.lower * 100)} – {formatNumber(bin.upper * 100)} %
                </span>
              </th>
              <td>{formatNumber(bin.n)}</td>
              <td>{share(bin.mean_predicted)}</td>
              <td>{share(bin.observed_frequency)}</td>
              <td>{flag(bin.n)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Counts({ name, data }: { name: string; data: Schemas['ModelCalibration'] }) {
  const counts = data.predictions;
  return (
    <p className="meta">
      {name}: {data.calibrated ? 'probabilidades calibradas' : 'probabilidades sin calibrar'}. Entran{' '}
      {formatNumber(counts.scored)} de {formatNumber(counts.published)} predicciones publicadas en
      este split. Fuera: {formatNumber(counts.awarded)} con resultado adjudicado (no se jugaron 90
      minutos), {formatNumber(counts.not_finished)} sin terminar,{' '}
      {formatNumber(counts.without_result)} sin marcador a 90 minutos y{' '}
      {formatNumber(counts.superseded)} con un corte anterior del mismo partido.
    </p>
  );
}

const NOTHING: Record<string, string> = {
  not_published: 'no tiene predicciones publicadas en este split.',
  no_results: 'tiene predicciones, pero ninguna tiene todavía un resultado a 90 minutos.',
};

export function Calibration(props: {
  models: Model[];
  /** The versions named by their family alone. */
  compared: Model[];
  ids: string[];
  split: 'validation' | 'test';
  outcome: string;
}) {
  const { models, ids, split, outcome } = props;
  const first = useCalibration(ids[0], split);
  // Without a second version this repeats the first key: no extra request.
  const second = useCalibration(ids[1] ?? ids[0], split);
  const queries = [first, second].slice(0, ids.length);
  const names = ids.map((id) => {
    const model = models.find((found) => found.id === id)!;
    return modelName(model, props.compared);
  });
  const binsOf = (data: Schemas['ModelCalibration']) =>
    data.outcomes?.find((found) => found.outcome === outcome)?.bins;
  const curves = queries.flatMap((query, slot): Curve[] => {
    const bins = query.data && binsOf(query.data);
    return bins ? [{ name: names[slot], bins }] : [];
  });
  return (
    <>
      {curves.length > 0 && (
        <>
          <Chart
            label={`Calibración, ${OUTCOMES[outcome]}, ${SPLIT_NAMES[split]}: probabilidad publicada frente a frecuencia observada. Las tablas siguientes tienen las mismas cifras.`}
            data={{ curves }}
            build={option}
            height={400}
          />
          <p className="meta">
            Cuanto más cerca de la diagonal, más se cumplió lo publicado. El tamaño del punto crece
            con n; un punto hueco tiene menos de {FEW} partidos y dice poco.
          </p>
        </>
      )}
      <div className="columns">
        {queries.map((query, slot) => (
          <div key={ids[slot]}>
            <Loaded query={query} name={`calibración de ${names[slot]}`}>
              {(data) => {
                const bins = binsOf(data);
                return (
                  <>
                    {bins && data.availability === 'available' ? (
                      <Bins name={names[slot]} outcome={outcome} bins={bins} />
                    ) : (
                      <p className="state">
                        {names[slot]} {NOTHING[data.availability]}
                      </p>
                    )}
                    <Counts name={names[slot]} data={data} />
                    <Provenance source={data.source} asOf={data.as_of} freshness={data.freshness} />
                  </>
                );
              }}
            </Loaded>
          </div>
        ))}
      </div>
    </>
  );
}
