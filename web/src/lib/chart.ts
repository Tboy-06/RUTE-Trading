// TradingView Lightweight Charts 5.4.0 (Apache 2.0), shipped with RUTE in /vendor so charts work offline.
// The browser refuses the file if a byte differs from this hash.
export const LWC_URL = '/vendor/lightweight-charts-5.4.0.js';
export const LWC_SRI = 'sha384-oqMcaI4Wk8y8LxBb5ZeIshGgv++WObZxJFlX2Q4YR6G15wDLNptTLuNelkiGmQzX';

// eslint-disable-next-line @typescript-eslint/no-explicit-any
export type LWC = any;

let loading: Promise<LWC> | null = null;

export function loadChartLib(): Promise<LWC> {
  const w = window as unknown as { LightweightCharts?: LWC };
  if (w.LightweightCharts) return Promise.resolve(w.LightweightCharts);
  if (!loading) {
    loading = new Promise((resolve, reject) => {
      const s = document.createElement('script');
      s.src = LWC_URL;
      s.integrity = LWC_SRI;
      s.onload = () => resolve(w.LightweightCharts);
      s.onerror = () => {
        loading = null;
        reject(new Error('The chart library did not load. Refresh the page'));
      };
      document.head.appendChild(s);
    });
  }
  return loading;
}

export type ChartColors = { text: string; grid: string; border: string; up: string; down: string; entry: string; mine: string };

// Colours come from the theme (useTheme), because a canvas cannot read CSS variables.
export function chartColors(token: (name: string) => string): ChartColors {
  return {
    text: token('--color-text-secondary'),
    grid: token('--color-border'),
    border: token('--color-border'),
    up: token('--color-data-categorical-green'),
    down: token('--color-data-categorical-red'),
    entry: token('--color-text-secondary'),
    mine: token('--color-text-primary'),
  };
}

export function chartOptions(c: ChartColors, timeVisible: boolean) {
  return {
    autoSize: true,
    layout: { background: { type: 'solid', color: 'transparent' }, textColor: c.text, fontSize: 11 },
    grid: { vertLines: { color: c.grid }, horzLines: { color: c.grid } },
    rightPriceScale: { borderColor: c.border },
    // Times in your own time zone (the library works in UTC).
    localization: {
      timeFormatter: (t: number) =>
        new Date(t * 1000).toLocaleString(
          [],
          timeVisible
            ? { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }
            : { day: 'numeric', month: 'short', year: 'numeric' },
        ),
    },
    timeScale: {
      borderColor: c.border,
      timeVisible,
      tickMarkFormatter: (t: number, type: number) => {
        const d = new Date(t * 1000);
        if (type === 0) return String(d.getFullYear());
        if (type === 1) return d.toLocaleString([], { month: 'short' });
        if (type === 2) return String(d.getDate());
        return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
      },
    },
  };
}

export function pricePrecision(last: number): number {
  return last < 0.01 ? Math.min(12, Math.ceil(-Math.log10(Math.max(last, 1e-12))) + 4) : last < 10 ? 5 : last < 1000 ? 3 : 2;
}

// Drawn while hidden, a chart has no width and the visible range comes out squeezed: wait until it is on screen.
export function whenSized(el: HTMLElement, fn: () => void): void {
  if (el.clientWidth > 0) {
    fn();
    return;
  }
  const ro = new ResizeObserver(() => {
    if (el.clientWidth > 0) {
      ro.disconnect();
      requestAnimationFrame(fn);
    }
  });
  ro.observe(el);
}
