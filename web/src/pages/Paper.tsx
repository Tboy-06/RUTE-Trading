/* eslint-disable @typescript-eslint/no-explicit-any */
import { useCallback, useEffect, useRef, useState } from 'react';
import { VStack } from '@astryxdesign/core/VStack';
import { HStack } from '@astryxdesign/core/HStack';
import { Grid } from '@astryxdesign/core/Grid';
import { Text } from '@astryxdesign/core/Text';
import { Button } from '@astryxdesign/core/Button';
import { Icon } from '@astryxdesign/core/Icon';
import { Table, proportional } from '@astryxdesign/core/Table';
import type { TableColumn } from '@astryxdesign/core/Table';
import { EmptyState } from '@astryxdesign/core/EmptyState';
import { Banner } from '@astryxdesign/core/Banner';
import { AlertDialog } from '@astryxdesign/core/AlertDialog';
import { SegmentedControl, SegmentedControlItem } from '@astryxdesign/core/SegmentedControl';
import { useTheme } from '@astryxdesign/core/theme';
import { ArrowDownTrayIcon, ArrowPathIcon } from '@heroicons/react/24/outline';
import { useRute } from '../app/rute';
import { api, errorText, post } from '../lib/api';
import { fmtMoney, fmtPrice, toneOf } from '../lib/format';
import { chartColors, chartOptions, loadChartLib, whenSized } from '../lib/chart';
import { PageHead, Panel, RValue, Side, Stat, Toned } from '../components/bits';

const EXIT: Record<string, string> = {
  TAKE_PROFIT: 'Target', STOP_LOSS: 'Stop', BREAKEVEN_STOP: 'Stop at entry', TRAILING_STOP: 'Trailing stop',
  MANUAL: 'Closed by you', KILL_SWITCH: 'Kill switch',
};
const exitText = (r: string) => EXIT[r] || (String(r || '').replace(/_/g, ' ').toLowerCase().replace(/^./, (c) => c.toUpperCase()) || '--');

function Curve({ points, mult }: { points: any[]; mult: number }) {
  const { token } = useTheme();
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    let chart: any = null;
    let gone = false;
    loadChartLib().then((L) => {
      if (gone || !box.current) return;
      const c = chartColors(token);
      const opts: any = chartOptions(c, true);
      opts.grid.vertLines = { visible: false };
      chart = L.createChart(box.current, opts);
      // Profit and loss colouring (the Bklit "profit-loss line" idea): green above the starting balance, red below.
      const start = points[0].equity * mult;
      const fill = (hex: string, alpha: number) => {
        const h = hex.replace('#', '').slice(0, 6);
        const n = parseInt(h, 16);
        return isNaN(n) || h.length < 6 ? 'transparent' : `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${alpha})`;
      };
      const curve = chart.addSeries(L.BaselineSeries, {
        baseValue: { type: 'price', price: start },
        topLineColor: c.up, topFillColor1: fill(c.up, 0.22), topFillColor2: fill(c.up, 0.02),
        bottomLineColor: c.down, bottomFillColor1: fill(c.down, 0.02), bottomFillColor2: fill(c.down, 0.22),
        lineWidth: 2,
        priceFormat: { type: 'price', precision: mult > 1 ? 0 : 2, minMove: mult > 1 ? 1 : 0.01 },
      });
      curve.setData(points.map((p) => ({ time: p.time, value: p.equity * mult })));
      curve.createPriceLine({ price: start, color: c.text, lineWidth: 1, lineStyle: 2, axisLabelVisible: true, title: 'Start' });
      whenSized(box.current, () => chart.timeScale().fitContent());
    }).catch(() => undefined);
    return () => { gone = true; chart?.remove(); };
  }, [points, mult, token]);
  return <VStack height={280} ref={box as any} role="img" aria-label="Balance after each closed trade: green above the starting balance, red below it" />;
}

function GroupTable({ title, rows, money }: { title: string; rows: any[]; money: (v: unknown) => string }) {
  if (!rows.length) return null;
  const cols: TableColumn<any>[] = [
    { key: 'name', header: title, width: proportional(2, { minWidth: 64 }), renderCell: (g) => <Text>{g.name}</Text> },
    { key: 'trades', header: 'Trades', width: proportional(1, { minWidth: 64 }), align: 'end', renderCell: (g) => <Text hasTabularNumbers>{g.trades}</Text> },
    { key: 'win_rate', header: 'Win rate', width: proportional(1, { minWidth: 64 }), align: 'end', renderCell: (g) => <Text hasTabularNumbers>{g.win_rate}%</Text> },
    { key: 'avg_r', header: 'Avg', width: proportional(1, { minWidth: 64 }), align: 'end', renderCell: (g) => <RValue r={g.avg_r} /> },
    { key: 'pnl', header: 'Result', width: proportional(1.4, { minWidth: 64 }), align: 'end', renderCell: (g) => <Toned tone={toneOf(g.pnl)} tabular>{money(g.pnl)}</Toned> },
  ];
  return <Table<any> data={rows} columns={cols} idKey="name" dividers="rows" density="compact" />;
}

export default function Paper() {
  const { notify } = useRute();
  const [acct, setAcct] = useState<any | null>(null);
  const [hist, setHist] = useState<any[]>([]);
  const [perf, setPerf] = useState<any | null>(null);
  const [error, setError] = useState('');
  const [currency, setCurrency] = useState<'USD' | 'NGN'>(() => (localStorage.getItem('rute.perfCurrency') === 'NGN' ? 'NGN' : 'USD'));
  const [closing, setClosing] = useState<any | null>(null);
  const [resetting, setResetting] = useState(false);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const [a, h, p] = await Promise.all([api('/api/paper/account'), api('/api/paper/history?limit=50'), api('/api/performance')]);
      setAcct(a);
      setHist(h.trades || []);
      setPerf(p);
      setError('');
    } catch (e) {
      setError(errorText(e));
    }
  }, []);

  useEffect(() => {
    void load();
    const id = window.setInterval(() => { if (!document.hidden) void load(); }, 15000);
    return () => window.clearInterval(id);
  }, [load]);

  const rate = perf?.ngn_rate || null;
  const ccy = currency === 'NGN' && rate ? 'NGN' : 'USD';
  const money = (v: unknown) => fmtMoney(v, ccy, rate || 1);
  const usd = (v: unknown) => fmtMoney(v);

  const doClose = async () => {
    if (!closing) return;
    setBusy(true);
    try {
      await post(`/api/paper/positions/${closing.id}/close`);
      notify('Trade closed');
      setClosing(null);
      await load();
    } catch (e) {
      notify(errorText(e));
    } finally {
      setBusy(false);
    }
  };
  const doReset = async () => {
    setBusy(true);
    try {
      await post('/api/paper/reset');
      notify('Paper account reset');
      setResetting(false);
      await load();
    } catch (e) {
      notify(errorText(e));
    } finally {
      setBusy(false);
    }
  };

  const open: any[] = acct?.open_positions || [];
  const openCols: TableColumn<any>[] = [
    { key: 'name', header: 'Market', width: proportional(2.5, { minWidth: 64 }), renderCell: (p) => (
      <VStack gap={0}>
        <Text weight="medium">{p.name || p.symbol}</Text>
        <Text type="supporting" color="secondary">{p.strategy || ''}{p.broker ? `, ${String(p.broker).replace(/_/g, ' ')}` : ''}</Text>
      </VStack>) },
    { key: 'action', header: 'Side', width: proportional(0.8, { minWidth: 64 }), renderCell: (p) => <Side action={p.action} /> },
    { key: 'entry_price', header: 'Entry', width: proportional(1.2, { minWidth: 64 }), align: 'end', renderCell: (p) => <Text hasTabularNumbers>{fmtPrice(p.entry_price)}</Text> },
    { key: 'sl', header: 'Stop', width: proportional(1.2, { minWidth: 64 }), align: 'end', renderCell: (p) => <Text hasTabularNumbers>{fmtPrice(p.sl)}</Text> },
    { key: 'tp', header: 'Target', width: proportional(1.2, { minWidth: 64 }), align: 'end', renderCell: (p) => <Text hasTabularNumbers>{fmtPrice(p.tp)}</Text> },
    { key: 'last_price', header: 'Now', width: proportional(1.2, { minWidth: 64 }), align: 'end', renderCell: (p) => <Text hasTabularNumbers>{p.last_price ? fmtPrice(p.last_price) : '--'}</Text> },
    { key: 'pnl', header: 'Result', width: proportional(1.3, { minWidth: 64 }), align: 'end', renderCell: (p) => (
      <VStack gap={0} hAlign="end">
        <Toned tone={toneOf(p.unrealized_pnl)} tabular>{usd(p.unrealized_pnl)}</Toned>
        <RValue r={p.unrealized_r} type="supporting" />
      </VStack>) },
    { key: 'act', header: '', width: proportional(1, { minWidth: 64 }), align: 'end', renderCell: (p) => <Button size="sm" label="Close" onClick={() => setClosing(p)} /> },
  ];
  const histCols: TableColumn<any>[] = [
    { key: 'name', header: 'Market', width: proportional(2.5, { minWidth: 64 }), renderCell: (t) => (
      <VStack gap={0}>
        <Text weight="medium">{t.name || t.symbol}</Text>
        <Text type="supporting" color="secondary">{new Date(t.closed_at * 1000).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })}</Text>
      </VStack>) },
    { key: 'action', header: 'Side', width: proportional(0.8, { minWidth: 64 }), renderCell: (t) => <Side action={t.action} /> },
    { key: 'entry_price', header: 'Entry', width: proportional(1.2, { minWidth: 64 }), align: 'end', renderCell: (t) => <Text hasTabularNumbers>{fmtPrice(t.entry_price)}</Text> },
    { key: 'exit_price', header: 'Exit', width: proportional(1.2, { minWidth: 64 }), align: 'end', renderCell: (t) => <Text hasTabularNumbers>{fmtPrice(t.exit_price)}</Text> },
    { key: 'exit_reason', header: 'Closed by', width: proportional(1.3, { minWidth: 64 }), renderCell: (t) => <Text color="secondary">{exitText(t.exit_reason)}</Text> },
    { key: 'pnl', header: 'Result', width: proportional(1.2, { minWidth: 64 }), align: 'end', renderCell: (t) => <Toned tone={toneOf(t.pnl)} tabular>{usd(t.pnl)}</Toned> },
    { key: 'r_result', header: 'R', width: proportional(1, { minWidth: 64 }), align: 'end', renderCell: (t) => <RValue r={t.r_result} /> },
  ];

  const tot = perf?.totals;
  return (
    <VStack gap={6}>
      <PageHead title="Paper trading" end={<Button label="Reset account" variant="ghost" onClick={() => setResetting(true)} />}>
        Practice money only. Every trade goes through the trade checker first.
      </PageHead>
      {error ? <Banner status="error" title="Paper account did not load" description={error} /> : null}

      <Grid columns={{ minWidth: 220, max: 3, repeat: 'fit' }} gap={4}>
        <Stat label="Balance" value={acct ? usd(acct.balance) : '--'} />
        <Stat label="Equity" value={acct ? usd(acct.equity) : '--'} note="Balance plus open trades" />
        <Stat label="Today" value={acct ? usd(acct.today_pnl) : '--'} tone={acct ? toneOf(acct.today_pnl) : 'neutral'}
          note={acct ? `${acct.closed_trades ?? 0} closed trade${acct.closed_trades === 1 ? '' : 's'} in all` : undefined} />
      </Grid>

      <Panel title={`Open trades (${open.length})`}>
        <Table<any> data={open} columns={openCols} idKey="id" dividers="rows"
          emptyState={<EmptyState isCompact title="No open trades" description="Press Practice trade on any setup to start one." />} />
      </Panel>

      <Panel title="Performance"
        end={
          <HStack gap={2} vAlign="center" wrap="wrap">
            <SegmentedControl label="Show amounts in" size="sm" value={ccy}
              onChange={(v) => { setCurrency(v as 'USD' | 'NGN'); localStorage.setItem('rute.perfCurrency', v); }}>
              <SegmentedControlItem value="USD" label="Dollars" />
              <SegmentedControlItem value="NGN" label="Naira" isDisabled={!rate} />
            </SegmentedControl>
            <Button size="sm" variant="ghost" label="Refresh" icon={<Icon icon={ArrowPathIcon} />} onClick={() => void load()} />
            <Button size="sm" label="Download CSV" icon={<Icon icon={ArrowDownTrayIcon} />} href="/api/performance/export.csv" />
          </HStack>
        }>
        {tot?.trades ? (
          <VStack gap={4}>
            <Grid columns={{ minWidth: 150, max: 6, repeat: 'fit' }} gap={3}>
              <Stat label="Closed trades" value={tot.trades} />
              <Stat label="Win rate" value={`${tot.win_rate}%`} />
              <Stat label="Average" value={<RValue r={tot.avg_r} type="display-3" />} />
              <Stat label="Result" value={money(tot.total_pnl)} tone={toneOf(tot.total_pnl)} />
              <Stat label="Profit factor" value={tot.profit_factor ?? '--'} />
              <Stat label="Worst drop" value={`${tot.max_drawdown_pct}%`} tone={tot.max_drawdown_pct > 0 ? 'error' : 'neutral'} />
            </Grid>
            <Curve points={perf.equity_curve} mult={ccy === 'NGN' ? rate : 1} />
            <Grid columns={{ minWidth: 320, max: 2, repeat: 'fit' }} gap={4}>
              <GroupTable title="By strategy" rows={perf.by_strategy || []} money={money} />
              <GroupTable title="By market type" rows={perf.by_market || []} money={money} />
            </Grid>
          </VStack>
        ) : (
          <Text type="supporting" color="secondary">No closed paper trades yet. Results show here after your first trade closes.</Text>
        )}
        <Text type="supporting" color="secondary">
          {rate ? `Naira amounts use today's rate, ₦${Number(rate).toLocaleString('en-US')} per $1, for every trade, not the rate on the day of each trade.` : 'The Naira rate is not available right now.'} Paper money only.
        </Text>
      </Panel>

      <Panel title="History" intro="Last 50 closed trades">
        <Table<any> data={hist} columns={histCols} idKey="id" dividers="rows"
          emptyState={<EmptyState isCompact title="No closed trades yet" />} />
      </Panel>

      <AlertDialog isOpen={!!closing} onOpenChange={(o) => { if (!o) setClosing(null); }}
        title="Close this trade?" description={closing ? `${closing.name || closing.symbol} closes at the current price.` : ''}
        actionLabel="Close trade" actionVariant="primary" onAction={doClose} isActionLoading={busy} />
      <AlertDialog isOpen={resetting} onOpenChange={setResetting}
        title="Reset the paper account?" description="The balance goes back to $10,000. All paper trades and history are deleted. This cannot be undone."
        actionLabel="Reset account" onAction={doReset} isActionLoading={busy} />
    </VStack>
  );
}
