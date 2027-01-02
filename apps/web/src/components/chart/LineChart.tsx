import { formatNumber, formatPercent } from '../../lib/format';
import { axisStyle, Chart, tooltipStyle, type Color } from './Chart';

export type Line = { name: string; values: (number | null)[] };

type Data = {
  categories: string[];
  lines: Line[];
  xName: string;
  yName: string;
  /** The values are shares of 1: the axis goes up to 100 %. */
  percent?: boolean;
};

// Never by colour alone: each line also has its own stroke and marker.
const STYLES = [
  { token: '--accent', type: 'solid', symbol: 'circle' },
  { token: '--series-2', type: 'dashed', symbol: 'diamond' },
  { token: '--series-3', type: 'dotted', symbol: 'triangle' },
];

function option({ categories, lines, xName, yName, percent }: Data, color: Color) {
  const axis = axisStyle(color);
  const value = (found: number) => (percent ? formatPercent(found) : formatNumber(found, 2));
  const tick = (found: number) => (percent ? formatPercent(found, 0) : formatNumber(found, 1));
  return {
    color: STYLES.map((style) => color(style.token)),
    grid: { left: 56, right: 12, top: 12, bottom: 96 },
    legend: { bottom: 0, textStyle: { color: color('--text') } },
    tooltip: {
      ...tooltipStyle(color),
      trigger: 'axis',
      valueFormatter: (found: unknown) =>
        typeof found === 'number' ? value(found) : 'Sin dato',
    },
    xAxis: { ...axis, type: 'category', data: categories, name: xName, nameGap: 30 },
    yAxis: {
      ...axis,
      type: 'value',
      min: 0,
      max: percent ? 1 : undefined,
      name: yName,
      nameGap: percent ? 42 : 36,
      axisLabel: { ...axis.axisLabel, formatter: tick },
    },
    series: lines.map((line, index) => ({
      type: 'line',
      name: line.name,
      data: line.values,
      symbol: STYLES[index].symbol,
      symbolSize: 7,
      lineStyle: { type: STYLES[index].type, width: 2 },
    })),
  };
}

export function LineChart({ label, ...data }: Data & { label: string }) {
  return <Chart label={label} data={data} build={option} />;
}
