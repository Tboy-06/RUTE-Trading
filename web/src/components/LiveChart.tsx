/* eslint-disable @typescript-eslint/no-explicit-any */
// The candlestick chart: 1m to 1D like TradingView, the setup's and your trade's levels,
// and the last candle moving live every 5 seconds with a countdown to its close.
import { useEffect, useRef, useState } from 'react';
import { VStack } from '@astryxdesign/core/VStack';
import { HStack } from '@astryxdesign/core/HStack';
import { Text } from '@astryxdesign/core/Text';
import { StatusDot } from '@astryxdesign/core/StatusDot';
import { ToggleButtonGroup, ToggleButton } from '@astryxdesign/core/ToggleButton';
import { EmptyState } from '@astryxdesign/core/EmptyState';
import { Spinner } from '@astryxdesign/core/Spinner';
import { useTheme } from '@astryxdesign/core/theme';
import { api, errorText } from '../lib/api';
import { chartColors, chartOptions, loadChartLib, pricePrecision, whenSized } from '../lib/chart';
import { Toned } from './bits';

export const TF_SECONDS: Record<string, number> = { '1m': 60, '5m': 300, '15m': 900, '30m': 1800, '1h': 3600, '2h': 7200, '4h': 14400, '1d': 86400 };
const TF_WORDS: Record<string, string> = { '1m': '1 minute', '5m': '5 minute', '15m': '15 minute', '30m': '30 minute', '1h': '1 hour', '2h': '2 hour', '4h': '4 hour', '1d': 'daily' };
const TF_LABEL: Record<string, string> = { '1m': '1m', '5m': '5m', '15m': '15m', '30m': '30m', '1h': '1h', '2h': '2h', '4h': '4h', '1d': '1D' };

function mmss(sec: number): string {
  sec = Math.max(0, Math.floor(sec));
  const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
  return (h ? `${h}:${String(m).padStart(2, '0')}` : String(m)) + ':' + String(s).padStart(2, '0');
}

type Live = { series: any; symbol: string; tf: string; lastTime: number; lastClose: number };

export function LiveChart({ symbol, initialTf, onPrice }: { symbol: string; initialTf: string; onPrice?: (p: number) => void }) {
  const { token } = useTheme();
  const box = useRef<HTMLDivElement>(null);
  const chartRef = useRef<any>(null);
  const live = useRef<Live | null>(null);
  const [tf, setTf] = useState(() => (TF_SECONDS[localStorage.getItem('rute.chartTf') || ''] ? localStorage.getItem('rute.chartTf')! : initialTf));
  const [state, setState] = useState<'loading' | 'ready' | 'empty' | 'error'>('loading');
  const [error, setError] = useState('');
  const [status, setStatus] = useState<{ kind: 'live' | 'closed' | 'paused' | 'daily'; left?: number }>({ kind: 'live' });
  const [reload, setReload] = useState(0);
  const failures = useRef(0);
  const onPriceRef = useRef(onPrice);
  onPriceRef.current = onPrice;

  // Draw (again) when the market, the candle size or the theme changes.
  useEffect(() => {
    let gone = false;
    setState('loading');
    live.current = null;
    (async () => {
      try {
        const [data, L] = await Promise.all([api(`/api/chart/${encodeURIComponent(symbol)}?interval=${tf}`), loadChartLib()]);
        if (gone || !box.current) return;
        chartRef.current?.remove();
        chartRef.current = null;
        if (!data.candles.length) { setState('empty'); return; }
        const c = chartColors(token);
        const chart = L.createChart(box.current, chartOptions(c, tf !== '1d'));
        chartRef.current = chart;
        const n = data.candles.length;
        const last = data.candles[n - 1].close;
        const precision = pricePrecision(last);
        const series = chart.addSeries(L.CandlestickSeries, {
          upColor: c.up, downColor: c.down, borderVisible: false, wickUpColor: c.up, wickDownColor: c.down,
          priceFormat: { type: 'price', precision, minMove: 1 / 10 ** precision },
        });
        series.setData(data.candles);
        const line = (price: unknown, color: string, title: string, style = 2) => {
          if (price === null || price === undefined || isNaN(Number(price))) return;
          series.createPriceLine({ price: Number(price), color, lineWidth: 1, lineStyle: style, axisLabelVisible: true, title });
        };
        const s = data.setup;
        if (s) { line(s.entry, c.entry, 'Entry'); line(s.sl, c.down, 'Stop'); line(s.tp1, c.up, 'Target'); }
        (data.positions || []).forEach((p: any) => { line(p.entry, c.mine, 'Your entry', 0); line(p.sl, c.down, 'Your stop', 0); line(p.tp, c.up, 'Your target', 0); });
        if ((data.markers || []).length) L.createSeriesMarkers(series, data.markers);
        whenSized(box.current, () => {
          if (n > 120) chart.timeScale().setVisibleLogicalRange({ from: n - 120, to: n + 3 });
          else chart.timeScale().fitContent();
        });
        live.current = { series, symbol, tf, lastTime: data.candles[n - 1].time, lastClose: last };
        failures.current = 0;
        setState('ready');
      } catch (e) {
        if (!gone) { setError(errorText(e)); setState('error'); }
      }
    })();
    return () => { gone = true; };
  }, [symbol, tf, token, reload]);

  useEffect(() => () => { chartRef.current?.remove(); chartRef.current = null; }, []);

  // Every second: the countdown. Every 5 seconds: the last 3 candles, updated in place.
  useEffect(() => {
    let ticks = 0;
    let busy = false;
    const pull = async () => {
      const l = live.current;
      if (!l || busy || document.hidden) return;
      busy = true;
      try {
        const d = await api(`/api/chart/${encodeURIComponent(l.symbol)}/live?interval=${l.tf}`);
        if (live.current !== l) return;
        failures.current = 0;
        const step = TF_SECONDS[l.tf];
        for (const c of d.candles || []) {
          if (c.time < l.lastTime) continue;                                 // already drawn
          if (c.time > l.lastTime + step * 3) { setReload((r) => r + 1); return; }   // missed candles: redraw
          l.series.update(c);
          l.lastTime = c.time;
          l.lastClose = c.close;
        }
        onPriceRef.current?.(l.lastClose);
      } catch {
        failures.current += 1;
      } finally {
        busy = false;
      }
    };
    const id = window.setInterval(() => {
      const l = live.current;
      if (!l) return;
      ticks += 1;
      if (ticks % 5 === 0) void pull();
      if (failures.current >= 2) { setStatus({ kind: 'paused' }); return; }
      const step = TF_SECONDS[l.tf];
      const left = l.lastTime + step - Date.now() / 1000;
      if (left < -Math.max(step, 600)) setStatus({ kind: 'closed' });      // Yahoo can lag a few minutes; past that it is shut
      else if (l.tf === '1d') setStatus({ kind: 'daily' });
      else setStatus({ kind: 'live', left: Math.max(0, left) });
    }, 1000);
    const onVis = () => { if (!document.hidden) void pull(); };
    document.addEventListener('visibilitychange', onVis);
    return () => { window.clearInterval(id); document.removeEventListener('visibilitychange', onVis); };
  }, []);

  const pick = (v: string) => { if (TF_SECONDS[v]) { setTf(v); localStorage.setItem('rute.chartTf', v); } };

  let liveText;
  if (state === 'loading') liveText = <Text type="supporting" color="secondary">Loading candles</Text>;
  else if (status.kind === 'paused') liveText = <Toned tone="warning" type="supporting">Live updates paused: no answer from the price feed. Trying again</Toned>;
  else if (status.kind === 'closed') liveText = <Text type="supporting" color="secondary">No new candles: this market is closed right now. It moves again when it opens</Text>;
  else if (status.kind === 'daily') liveText = <HStack gap={2} vAlign="center"><StatusDot variant="success" label="Live" /><Text type="supporting" color="secondary">Live, updates every 5 seconds</Text></HStack>;
  else liveText = <HStack gap={2} vAlign="center"><StatusDot variant="success" label="Live" /><Text type="supporting" color="secondary" hasTabularNumbers>Live · this candle closes in {mmss(status.left || 0)}</Text></HStack>;

  return (
    <VStack gap={3}>
      <HStack gap={3} hAlign="between" vAlign="start" wrap="wrap">
        <VStack gap={1}>
          <Text weight="semibold">Price chart · {TF_WORDS[tf]} candles</Text>
          {liveText}
        </VStack>
        <ToggleButtonGroup label="Candle size" value={tf} onChange={(v: string | string[] | null) => typeof v === 'string' && pick(v)} size="sm">
          {Object.keys(TF_SECONDS).map((k) => <ToggleButton key={k} value={k} label={TF_LABEL[k]} tooltip={`${TF_WORDS[k]} candles`} />)}
        </ToggleButtonGroup>
      </HStack>
      {state === 'empty' ? <EmptyState isCompact title="No price history for this market" /> : null}
      {state === 'error' ? <EmptyState isCompact title="The chart did not load" description={error} /> : null}
      {state === 'loading' && !chartRef.current ? <Spinner size="lg" aria-label="Loading chart" /> : null}
      <VStack height={440} ref={box as any} aria-label={`${symbol} ${tf} candles`} role="img" />
      <Text type="supporting" color="secondary">Dashed lines: the listed setup. Solid lines: your open trade. Markers: your past entries and exits.</Text>
    </VStack>
  );
}
