import { useEffect, useRef, useState, useSyncExternalStore } from 'react';

/** The value of a CSS custom property in the current theme. */
export type Color = (token: string) => string;
export type Build<Data> = (data: Data, color: Color) => object;

type Instance = { setOption: (option: any) => void; resize: () => void; dispose: () => void };

function watchTheme(changed: () => void) {
  const observer = new MutationObserver(changed);
  observer.observe(document.documentElement, { attributeFilter: ['data-theme'] });
  return () => observer.disconnect();
}

const currentTheme = () => document.documentElement.dataset.theme ?? '';

export const axisStyle = (color: Color) => ({
  nameLocation: 'middle',
  nameTextStyle: { color: color('--secondary') },
  axisLabel: { color: color('--secondary') },
  axisLine: { lineStyle: { color: color('--border') } },
  splitLine: { lineStyle: { color: color('--border') } },
});

export const tooltipStyle = (color: Color) => ({
  confine: true,
  backgroundColor: color('--surface'),
  borderColor: color('--border'),
  textStyle: { color: color('--text') },
});

/** A picture of figures that the page also gives as a table. */
export function Chart<Data>(props: {
  label: string;
  data: Data;
  /** Declared outside the component, so that it is not a reason to draw again. */
  build: Build<Data>;
  height?: number;
}) {
  const box = useRef<HTMLDivElement>(null);
  const [failed, setFailed] = useState(false);
  const theme = useSyncExternalStore(watchTheme, currentTheme);
  const content = JSON.stringify(props.data);
  const { build } = props;

  useEffect(() => {
    let chart: Instance | undefined;
    let gone = false;
    // The box also changes without the window: the sidebar collapses.
    const observer = new ResizeObserver(() => chart?.resize());
    import('./echarts')
      .then(({ init }) => {
        if (gone || !box.current) return;
        chart = init(box.current, null, { renderer: 'svg' }) as Instance;
        const styles = getComputedStyle(document.documentElement);
        const color: Color = (token) => styles.getPropertyValue(token).trim();
        chart.setOption({
          animation: !window.matchMedia('(prefers-reduced-motion: reduce)').matches,
          ...build(JSON.parse(content), color),
        });
        observer.observe(box.current);
        setFailed(false);
      })
      .catch((error: unknown) => {
        console.error(error);
        if (!gone) setFailed(true);
      });
    return () => {
      gone = true;
      observer.disconnect();
      chart?.dispose();
    };
  }, [content, theme, build]);

  return (
    <>
      {failed && (
        <p className="notice" role="status">
          No se pudo dibujar el gráfico. La tabla tiene los mismos datos.
        </p>
      )}
      <div
        ref={box}
        className="chart"
        style={props.height ? { height: props.height } : undefined}
        role="img"
        aria-label={props.label}
        hidden={failed}
      />
    </>
  );
}
