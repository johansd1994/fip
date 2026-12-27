import { useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { formatNumber } from '../../lib/format';

export type Line = { name: string; values: (number | null)[] };

type Props = {
  label: string;
  categories: string[];
  lines: Line[];
  xName: string;
  yName: string;
};

// Never by colour alone: each line also has its own stroke and marker.
const STYLES = [
  { token: '--accent', type: 'solid', symbol: 'circle' },
  { token: '--series-2', type: 'dashed', symbol: 'diamond' },
];

function watchTheme(changed: () => void) {
  const observer = new MutationObserver(changed);
  observer.observe(document.documentElement, { attributeFilter: ['data-theme'] });
  return () => observer.disconnect();
}

const currentTheme = () => document.documentElement.dataset.theme ?? '';

function option({ categories, lines, xName, yName }: Omit<Props, 'label'>) {
  const styles = getComputedStyle(document.documentElement);
  const color = (token: string) => styles.getPropertyValue(token).trim();
  const axis = {
    nameLocation: 'middle',
    nameTextStyle: { color: color('--secondary') },
    axisLabel: { color: color('--secondary') },
    axisLine: { lineStyle: { color: color('--border') } },
    splitLine: { lineStyle: { color: color('--border') } },
  };
  return {
    animation: !window.matchMedia('(prefers-reduced-motion: reduce)').matches,
    color: STYLES.map((style) => color(style.token)),
    grid: { left: 56, right: 12, top: 12, bottom: 96 },
    legend: { bottom: 0, textStyle: { color: color('--text') } },
    tooltip: {
      trigger: 'axis',
      confine: true,
      backgroundColor: color('--surface'),
      borderColor: color('--border'),
      textStyle: { color: color('--text') },
      valueFormatter: (value: unknown) =>
        typeof value === 'number' ? formatNumber(value, 2) : 'Sin dato',
    },
    xAxis: { ...axis, type: 'category', data: categories, name: xName, nameGap: 30 },
    yAxis: {
      ...axis,
      type: 'value',
      min: 0,
      name: yName,
      nameGap: 36,
      axisLabel: { ...axis.axisLabel, formatter: (value: number) => formatNumber(value, 1) },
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

/** A picture of figures that the page also gives as a table. */
export function LineChart({ label, ...data }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const [failed, setFailed] = useState(false);
  const theme = useSyncExternalStore(watchTheme, currentTheme);
  const content = JSON.stringify(data);

  useEffect(() => {
    let chart: { setOption: (option: any) => void; resize: () => void; dispose: () => void };
    let gone = false;
    const resize = () => chart?.resize();
    import('./echarts')
      .then(({ init }) => {
        if (gone || !box.current) return;
        chart = init(box.current, null, { renderer: 'svg' });
        chart.setOption(option(JSON.parse(content)));
        window.addEventListener('resize', resize);
        setFailed(false);
      })
      .catch((error: unknown) => {
        console.error(error);
        if (!gone) setFailed(true);
      });
    return () => {
      gone = true;
      window.removeEventListener('resize', resize);
      chart?.dispose();
    };
  }, [content, theme]);

  return (
    <>
      {failed && (
        <p className="notice" role="status">
          No se pudo dibujar el gráfico. La tabla tiene los mismos datos.
        </p>
      )}
      <div ref={box} className="chart" role="img" aria-label={label} hidden={failed} />
    </>
  );
}
