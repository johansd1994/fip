import { axisStyle, Chart, tooltipStyle, type Color } from '../../components/chart/Chart';
import { ErrorState, Loading } from '../../components/states';
import { formatNumber } from '../../lib/format';
import {
  intervalText,
  METRICS,
  metricName,
  modelName,
  overlap,
  score,
  segmentName,
  SPLIT_NAMES,
  type Metric,
  type Model,
} from './labels';
import type { useModelMetrics } from './queries';

type Point = { name: string; value: number; low: number | null; high: number | null; champion: boolean };

// A dot with its interval: position carries the value, so the axis need not start at zero.
function option({ points }: { points: Point[] }, color: Color) {
  const axis = axisStyle(color);
  return {
    grid: { left: 8, right: 24, top: 8, bottom: 48 },
    tooltip: {
      ...tooltipStyle(color),
      trigger: 'item',
      formatter: ({ name, value }: { name: string; value: [number, string] }) => {
        const label = value?.[1] ?? name;
        const found = points.find((point) => point.name === label);
        if (!found) return '';
        const range =
          found.low === null || found.high === null
            ? ''
            : `<br/>IC 95 %: ${score(found.low)} – ${score(found.high)}`;
        return `${label}<br/>${score(found.value)}${range}`;
      },
    },
    xAxis: {
      ...axis,
      type: 'value',
      scale: true,
      name: 'Valor e intervalo del 95 %',
      nameGap: 30,
      splitNumber: 4,
      axisLabel: { ...axis.axisLabel, hideOverlap: true, formatter: (value: number) => formatNumber(value, 3) },
    },
    yAxis: {
      ...axis,
      type: 'category',
      inverse: true,
      data: points.map((point) => point.name),
      axisLabel: { ...axis.axisLabel, width: 112, overflow: 'break', interval: 0 },
    },
    series: [
      ...points
        .filter((point) => point.low !== null && point.high !== null)
        .map((point) => ({
          type: 'line',
          data: [
            [point.low, point.name],
            [point.high, point.name],
          ],
          symbol: 'rect',
          symbolSize: [2, 12],
          lineStyle: { width: 2, color: color('--accent') },
          itemStyle: { color: color('--accent') },
        })),
      {
        type: 'scatter',
        z: 3,
        itemStyle: { color: color('--text') },
        data: points.map((point) => ({
          value: [point.value, point.name],
          symbol: point.champion ? 'diamond' : 'circle',
          symbolSize: point.champion ? 14 : 10,
        })),
      },
    ],
  };
}

export function Comparison(props: {
  models: Model[];
  results: ReturnType<typeof useModelMetrics>;
  split: string;
  metric: string;
  segment: string;
  /** Whether any registered version is the champion, compared here or not. */
  crowned: boolean;
}) {
  const { models, results, split, metric, segment, crowned } = props;
  if (results.some((result) => result.isPending)) return <Loading label="Cargando métricas…" />;
  const failed = results.filter((result) => result.error);
  const rows = models.map((model, index) => ({
    model,
    name: modelName(model, models),
    loaded: Boolean(results[index]?.data),
    found: results[index]?.data?.metrics.find(
      (row) => row.split === split && row.segment === segment && row.metric === metric,
    ),
  }));
  const champion = rows.find((row) => row.model.state === 'champion');
  const against = (row: (typeof rows)[number]) => {
    if (!champion) return crowned ? 'El campeón no está en esta comparación' : 'Sin campeón';
    if (row === champion) return 'Campeón (referencia)';
    const shared = overlap(row.found, champion.found);
    if (shared === null) return 'Sin intervalo';
    return shared ? 'Se solapan: no hay ganador' : 'No se solapan';
  };
  const value = (found: Metric | undefined, loaded: boolean) => {
    if (!loaded) return 'No cargada';
    if (!found) return 'No guardada';
    return found.value === null ? 'Sin dato' : score(found.value);
  };
  const points = rows.flatMap((row): Point[] =>
    row.found?.value == null
      ? []
      : [
          {
            name: row === champion ? `${row.name} (campeón)` : row.name,
            value: row.found.value,
            low: row.found.low,
            high: row.found.high,
            champion: row === champion,
          },
        ],
  );
  const title = `${metricName(metric)}, ${SPLIT_NAMES[split]}, ${segmentName(segment)}`;
  return (
    <>
      <p>{METRICS[metric]?.meaning}</p>
      {failed.length > 0 && (
        <ErrorState
          error={failed[0].error}
          onRetry={() => failed.forEach((result) => void result.refetch())}
        />
      )}
      {points.length > 0 ? (
        <Chart
          label={`${title}: valor e intervalo del 95 % por modelo. La tabla siguiente tiene las mismas cifras.`}
          data={{ points }}
          build={option}
          height={80 + 40 * points.length}
        />
      ) : (
        <p className="state">Ningún modelo tiene esta métrica en este segmento.</p>
      )}
      <div className="scroll" tabIndex={0} role="group" aria-label={`Tabla desplazable: ${title}`}>
        <table className="figures" aria-label={`Comparación: ${title}`}>
          <thead>
            <tr>
              <th scope="col">Modelo</th>
              <th scope="col">Valor</th>
              <th scope="col">IC 95 %</th>
              <th scope="col">n</th>
              <th scope="col">Frente al campeón</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.model.id}>
                <th scope="row">{row.name}</th>
                <td>{value(row.found, row.loaded)}</td>
                <td>{intervalText(row.found)}</td>
                <td>{row.found ? formatNumber(row.found.n) : 'Sin dato'}</td>
                <td>{against(row)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="meta">
        «Se solapan» significa que los intervalos comparten valores y no permiten decir cuál es
        mejor. Que no se solapen tampoco es una prueba. La API no publica diferencias pareadas
        partido a partido, así que aquí no se calculan ni se afirma significancia. Esas diferencias
        están en los informes de la evaluación (carpeta reports).
      </p>
    </>
  );
}
