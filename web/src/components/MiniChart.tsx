/* eslint-disable @typescript-eslint/no-explicit-any */
// A small price chart for the trade check: the setup's candle size, the last 60 candles,
// and its entry, stop and target lines. Static: the dialog is open for seconds, not minutes.
import { useEffect, useRef, useState } from 'react';
import { VStack } from '@astryxdesign/core/VStack';
import { Text } from '@astryxdesign/core/Text';
import { useTheme } from '@astryxdesign/core/theme';
import { api, errorText } from '../lib/api';
import { chartColors, chartOptions, loadChartLib, pricePrecision, whenSized } from '../lib/chart';

const SHOWN = 60;

type Levels = { entry?: number; sl?: number; tp1?: number };

export function MiniChart({ symbol, interval, levels, live }: { symbol: string; interval: string; levels: Levels; live?: any[] }) {
  const { token } = useTheme();
  const box = useRef<HTMLDivElement>(null);
  const seriesRef = useRef<{ series: any; lastTime: number } | null>(null);
  const [problem, setProblem] = useState('');

  useEffect(() => {
    let chart: any = null;
    let gone = false;
    setProblem('');
    (async () => {
      try {
        const [data, L] = await Promise.all([
          api(`/api/chart/${encodeURIComponent(symbol)}?interval=${encodeURIComponent(interval)}`),
          loadChartLib(),
        ]);
        if (gone || !box.current) return;
        if (!data.candles.length) { setProblem('No price history for this market'); return; }
        const c = chartColors(token);
        const opts: any = chartOptions(c, interval !== '1d');
        opts.handleScroll = false;
        opts.handleScale = false;
        chart = L.createChart(box.current, opts);
        const last = data.candles[data.candles.length - 1].close;
        const precision = pricePrecision(last);
        const series = chart.addSeries(L.CandlestickSeries, {
          upColor: c.up, downColor: c.down, borderVisible: false, wickUpColor: c.up, wickDownColor: c.down,
          priceFormat: { type: 'price', precision, minMove: 1 / 10 ** precision },
        });
        series.setData(data.candles);
        seriesRef.current = { series, lastTime: data.candles[data.candles.length - 1].time };
        const line = (price: unknown, color: string, title: string) => {
          if (price === null || price === undefined || isNaN(Number(price))) return;
          series.createPriceLine({ price: Number(price), color, lineWidth: 1, lineStyle: 2, axisLabelVisible: true, title });
        };
        line(levels.entry, c.entry, 'Entry');
        line(levels.sl, c.down, 'Stop');
        line(levels.tp1, c.up, 'Target');
        const n = data.candles.length;
        whenSized(box.current, () => {
          if (n > SHOWN) chart.timeScale().setVisibleLogicalRange({ from: n - SHOWN, to: n + 2 });
          else chart.timeScale().fitContent();
        });
      } catch (e) {
        if (!gone) setProblem(errorText(e));
      }
    })();
    return () => { gone = true; seriesRef.current = null; chart?.remove(); };
  }, [symbol, interval, levels.entry, levels.sl, levels.tp1, token]);

  // New prices while the dialog is open: move the last candle, or add one when a candle closes.
  useEffect(() => {
    const cur = seriesRef.current;
    if (!cur || !live?.length) return;
    for (const c of live) {
      if (c.time < cur.lastTime) continue;
      try { cur.series.update(c); cur.lastTime = c.time; } catch { /* a gap: the next open redraws */ }
    }
  }, [live]);

  if (problem) return <Text type="supporting" color="secondary">{problem}</Text>;
  return (
    <VStack height={200} ref={box as any} role="img"
      aria-label={`${symbol}, last ${SHOWN} candles, with the setup's entry, stop and target lines`} />
  );
}
