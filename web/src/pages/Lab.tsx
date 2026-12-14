/* eslint-disable @typescript-eslint/no-explicit-any */
import { useCallback, useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { VStack } from '@astryxdesign/core/VStack';
import { HStack } from '@astryxdesign/core/HStack';
import { Card } from '@astryxdesign/core/Card';
import { Text } from '@astryxdesign/core/Text';
import { Button } from '@astryxdesign/core/Button';
import { IconButton } from '@astryxdesign/core/IconButton';
import { Icon } from '@astryxdesign/core/Icon';
import { Banner } from '@astryxdesign/core/Banner';
import { TextInput } from '@astryxdesign/core/TextInput';
import { NumberInput } from '@astryxdesign/core/NumberInput';
import { Selector } from '@astryxdesign/core/Selector';
import { SegmentedControl, SegmentedControlItem } from '@astryxdesign/core/SegmentedControl';
import { Table, proportional } from '@astryxdesign/core/Table';
import type { TableColumn } from '@astryxdesign/core/Table';
import { List, ListItem } from '@astryxdesign/core/List';
import { AlertDialog } from '@astryxdesign/core/AlertDialog';
import { Spinner } from '@astryxdesign/core/Spinner';
import { PlusIcon } from '@heroicons/react/24/outline';
import { useRute } from '../app/rute';
import { api, del, errorText, post } from '../lib/api';
import { fmtR } from '../lib/format';
import { PageHead, Panel, RValue, Side } from '../components/bits';

const INTERVALS: [string, string][] = [['15m', '15 min'], ['1h', '1 hour'], ['4h', '4 hour'], ['1d', 'Daily']];
const COND_TEXT: Record<string, string> = {
  ema_cross_up: 'Fast EMA crosses above slow EMA', ema_cross_down: 'Fast EMA crosses below slow EMA',
  close_above_ema: 'Price closes above EMA', close_below_ema: 'Price closes below EMA',
  rsi_below: 'RSI below level', rsi_above: 'RSI above level',
  close_below_lower_bb: 'Price below lower Bollinger band', close_above_upper_bb: 'Price above upper Bollinger band',
  macd_cross_up: 'MACD crosses above signal', macd_cross_down: 'MACD crosses below signal',
  bullish_candle: 'Candle closes up', bearish_candle: 'Candle closes down',
};
const PARAM_TEXT: Record<string, string> = { fast: 'Fast EMA', slow: 'Slow EMA', period: 'Period', level: 'Level', std: 'Band width (std)' };
const ivLabel = (iv: string) => (INTERVALS.find(([v]) => v === iv) || [iv, iv])[1];

type Cond = Record<string, any> & { if: string };

function Tune({ lab, reload }: { lab: any; reload: () => void }) {
  const { notify, user } = useRute();
  const [symbol, setSymbol] = useState('EURUSD=X');
  const [strategy, setStrategy] = useState(lab.built_in[0]?.id || '');
  const [iv, setIv] = useState('1h');
  const [rep, setRep] = useState<any | null>(null);
  const [error, setError] = useState('');
  const [running, setRunning] = useState(false);
  const [applying, setApplying] = useState(false);

  const options = [
    ...lab.built_in.map((s: any) => ({ value: s.id, label: s.name })),
    ...lab.custom.map((s: any) => ({ value: s.id, label: `${s.name} (yours)` })),
  ];
  const run = async (e: FormEvent) => {
    e.preventDefault();
    if (!symbol.trim()) { notify('Type a market first, for example EURUSD=X'); return; }
    setRunning(true); setError(''); setRep(null);
    try { setRep(await post('/api/admin/tune', { symbol: symbol.trim(), strategy_id: strategy, interval: iv })); }
    catch (err) { setError(errorText(err)); } finally { setRunning(false); }
  };
  const apply = async () => {
    setApplying(true);
    try { await post('/api/admin/tune/apply', { symbol: rep.symbol, strategy_id: rep.strategy_id, interval: rep.interval }); notify('Tuned settings saved. Used from the next scan'); reload(); }
    catch (err) { notify(errorText(err)); } finally { setApplying(false); }
  };
  const clear = async (key: string) => {
    const [sym, sid] = key.split('|');
    try { await del(`/api/admin/tune/${encodeURIComponent(sym)}/${encodeURIComponent(sid)}`); reload(); } catch (err) { notify(errorText(err)); }
  };

  const overrides = Object.entries(lab.overrides || {}).map(([k, v]: [string, any]) => ({ key: k, ...v }));
  const ovCols: TableColumn<any>[] = [
    { key: 'key', header: 'Market and strategy', width: proportional(3, { minWidth: 64 }), renderCell: (o) => (
      <VStack gap={0}><Text weight="medium">{o.key.replace('|', ', ')}</Text>
        <Text type="supporting" color="secondary">{o.interval ? `${ivLabel(o.interval)} candles only` : 'every candle size'}</Text></VStack>) },
    { key: 'rr', header: 'Target', width: proportional(1, { minWidth: 64 }), align: 'end', renderCell: (o) => <Text hasTabularNumbers>{o.rr_ratio}R</Text> },
    { key: 'atr', header: 'Stop', width: proportional(1, { minWidth: 64 }), align: 'end', renderCell: (o) => <Text hasTabularNumbers>{o.atr_multiplier} ATR</Text> },
    { key: 'oos', header: 'Unseen-data result', width: proportional(1.5, { minWidth: 64 }), align: 'end', renderCell: (o) => (
      <HStack gap={1} hAlign="end"><RValue r={o.oos_avg_r} /><Text type="supporting" color="secondary">over {o.oos_trades}</Text></HStack>) },
    { key: 'act', header: '', width: proportional(1.3, { minWidth: 64 }), align: 'end', renderCell: (o) => user?.is_admin
      ? <Button size="sm" variant="ghost" label="Back to normal" onClick={() => void clear(o.key)} /> : null },
  ];
  const foldCols: TableColumn<any>[] = [
    { key: 'fold', header: 'Step', width: proportional(1.6, { minWidth: 64 }), renderCell: (f) => <VStack gap={0}><Text>{f.fold}</Text><Text type="supporting" color="secondary">to {f.test_until}</Text></VStack> },
    { key: 'chosen', header: 'Picked target and stop', width: proportional(1.6, { minWidth: 64 }), align: 'end', renderCell: (f) => <Text hasTabularNumbers>{f.chosen.rr_ratio}R target, {f.chosen.atr_multiplier} ATR stop</Text> },
    { key: 'in', header: 'On older data', width: proportional(1.3, { minWidth: 64 }), align: 'end', renderCell: (f) => <HStack gap={1} hAlign="end"><Text hasTabularNumbers>{fmtR(f.in_sample_avg_r)}</Text><Text type="supporting" color="secondary">{f.in_sample_trades}</Text></HStack> },
    { key: 'oos', header: 'On the next part', width: proportional(1.3, { minWidth: 64 }), align: 'end', renderCell: (f) => <HStack gap={1} hAlign="end"><RValue r={f.oos_avg_r} /><Text type="supporting" color="secondary">{f.oos_trades}</Text></HStack> },
    { key: 'def', header: 'Normal on the next part', width: proportional(1.5, { minWidth: 64 }), align: 'end', renderCell: (f) => <HStack gap={1} hAlign="end"><RValue r={f.default_oos_avg_r} /><Text type="supporting" color="secondary">{f.default_oos_trades}</Text></HStack> },
  ];
  const good = rep?.verdict === 'BETTER';

  return (
    <Panel title="Tune a strategy"
      intro="Tries 20 stop and target settings on older data, then checks the winner on newer data it has never seen. Tuned settings are only offered when they beat the normal ones on that unseen data by more than luck would explain.">
      {user?.is_admin ? (
        <form onSubmit={run} noValidate>
          <HStack gap={3} vAlign="end" wrap="wrap">
            <TextInput label="Market" value={symbol} onChange={setSymbol} autoCapitalize="characters" hasSpellCheck={false} width={180} />
            <Selector label="Strategy" options={options} value={strategy} onChange={(v) => v && setStrategy(v)} width={280} />
            <SegmentedControl label="Candles" value={iv} onChange={setIv}>
              {INTERVALS.map(([v, l]) => <SegmentedControlItem key={v} value={v} label={l} />)}
            </SegmentedControl>
            <Button type="submit" variant="primary" label="Run walk-forward test" isLoading={running} />
          </HStack>
        </form>
      ) : <Text type="supporting" color="secondary">Only the admin can tune strategies. Results below apply to everyone.</Text>}
      {running ? <HStack gap={2} vAlign="center"><Spinner aria-label="Testing" /><Text color="secondary">Testing 20 settings across 4 steps. This takes a little while</Text></HStack> : null}
      {error ? <Banner status="error" title="The test did not run" description={error} /> : null}
      {rep ? (
        <VStack gap={3}>
          <Banner status={good ? 'success' : 'info'} title={good ? 'Tuned settings did better on unseen data' : 'Keep the normal settings'}
            description={`${rep.explain} Unseen data: tuned ${fmtR(rep.tuned_oos_avg_r)} over ${rep.tuned_oos_trades} trades, normal ${fmtR(rep.default_oos_avg_r)} over ${rep.default_oos_trades}. Needed gain ${fmtR(rep.needed_gain_r)}. ${rep.symbol} ${rep.interval}, ${rep.bars} candles, ${rep.from} to ${rep.to}, costs ${rep.cost_pct}%.`} />
          <Table<any> data={rep.folds} columns={foldCols} idKey="fold" dividers="rows" density="compact" />
          {good && user?.is_admin ? (
            <HStack><Button variant="primary" isLoading={applying} onClick={() => void apply()}
              label={`Use target ${rep.recommended_params.rr_ratio}R and stop ${rep.recommended_params.atr_multiplier} ATR on ${rep.symbol}`} /></HStack>
          ) : null}
        </VStack>
      ) : null}
      {overrides.length
        ? <VStack gap={2}><Text weight="semibold">Markets using tuned settings</Text><Table<any> data={overrides} columns={ovCols} idKey="key" dividers="rows" /></VStack>
        : <Text type="supporting" color="secondary">No market uses tuned settings. Every strategy runs on its normal settings.</Text>}
    </Panel>
  );
}

function CondRows({ side, rows, setRows, conditions }: { side: 'long' | 'short'; rows: Cond[]; setRows: (r: Cond[]) => void; conditions: any }) {
  const { notify } = useRute();
  const opts = Object.keys(COND_TEXT).map((k) => ({ value: k, label: COND_TEXT[k] }));
  const withDefaults = (name: string): Cond => {
    const c: Cond = { if: name };
    Object.entries(conditions[name] || {}).forEach(([p, v]: [string, any]) => { c[p] = v[2]; });
    return c;
  };
  return (
    <VStack gap={2}>
      {rows.map((c, i) => (
        <HStack key={i} gap={2} vAlign="end" wrap="wrap">
          <Selector label="Condition" isLabelHidden={i > 0} options={opts} value={c.if} width={300}
            onChange={(v) => v && setRows(rows.map((r, j) => (j === i ? withDefaults(v) : r)))} />
          {Object.entries(conditions[c.if] || {}).map(([p, [lo, hi, def]]: [string, any]) => (
            <NumberInput key={p} label={PARAM_TEXT[p] || p} isLabelHidden={i > 0} value={c[p] ?? def} min={lo} max={hi}
              step={Number.isInteger(def) ? 1 : 0.1} isIntegerOnly={Number.isInteger(def)} width={130}
              onChange={(v) => setRows(rows.map((r, j) => (j === i ? { ...r, [p]: v } : r)))} />
          ))}
          <IconButton label="Remove this condition" icon={<Icon icon="close" />} variant="ghost"
            onClick={() => (rows.length <= 1 ? notify('Each side needs at least one condition') : setRows(rows.filter((_, j) => j !== i)))} />
        </HStack>
      ))}
      <HStack>
        <Button size="sm" variant="ghost" icon={<Icon icon={PlusIcon} />} label={`Add ${side === 'long' ? 'buy' : 'sell'} condition`}
          onClick={() => (rows.length >= 6 ? notify('Up to 6 conditions per side') : setRows([...rows, withDefaults(side === 'long' ? 'ema_cross_up' : 'ema_cross_down')]))} />
      </HStack>
    </VStack>
  );
}

function Custom({ lab, reload }: { lab: any; reload: () => void }) {
  const { notify, user } = useRute();
  const def = (name: string): Cond => {
    const c: Cond = { if: name };
    Object.entries(lab.conditions[name] || {}).forEach(([p, v]: [string, any]) => { c[p] = v[2]; });
    return c;
  };
  const [name, setName] = useState('');
  const [long, setLong] = useState<Cond[]>(() => [def('ema_cross_up')]);
  const [short, setShort] = useState<Cond[]>(() => [def('ema_cross_down')]);
  const [rr, setRr] = useState(2);
  const [atr, setAtr] = useState(1.5);
  const [symbol, setSymbol] = useState('EURUSD=X');
  const [result, setResult] = useState<any | null>(null);
  const [error, setError] = useState('');
  const [testing, setTesting] = useState(false);
  const [deleting, setDeleting] = useState<string | null>(null);

  const spec = () => ({ name: name.trim(), long, short, rr_ratio: rr, atr_multiplier: atr });
  const test = async () => {
    setTesting(true); setError(''); setResult(null);
    try { setResult(await post('/api/admin/custom-strategies/test', { spec: { ...spec(), name: name.trim() || 'Test' }, symbol: symbol.trim() || 'EURUSD=X' })); }
    catch (e) { setError(errorText(e)); } finally { setTesting(false); }
  };
  const save = async (e: FormEvent) => {
    e.preventDefault();
    if (!name.trim()) { notify('Give the strategy a name'); return; }
    try { const s: any = await post('/api/admin/custom-strategies', { spec: spec() }); notify(`Saved ${s.name}. It joins the next scan`); setName(''); reload(); }
    catch (err) { setError(errorText(err)); }
  };
  const remove = async () => {
    if (!deleting) return;
    try { await del(`/api/admin/custom-strategies/${encodeURIComponent(deleting)}`); setDeleting(null); reload(); } catch (e) { notify(errorText(e)); }
  };

  const b = result?.backtest || {};
  const verdict = b.proven ? (b.avg_r > 0 ? 'Proven with a positive edge' : 'Proven, but it lost money after costs') : `Not proven yet: ${b.total_trades} of 20 trades`;

  return (
    <Panel title="Your own strategies">
      {lab.custom.length ? (
        <List hasDividers edge="flush">
          {lab.custom.map((s: any) => (
            <ListItem key={s.id} align="start" label={<Text weight="medium">{s.name}</Text>}
              description={<VStack gap={0}><Text type="supporting" color="secondary">{s.description}</Text><Text type="supporting" color="secondary">Target {s.rr_ratio}R, stop {s.atr_multiplier} ATR</Text></VStack>}
              endContent={user?.is_admin ? <Button size="sm" variant="ghost" label="Delete" onClick={() => setDeleting(s.id)} /> : null} />
          ))}
        </List>
      ) : <Text type="supporting" color="secondary">No strategies of your own yet.</Text>}
      {user?.is_admin ? (
        <form onSubmit={save} noValidate>
          <VStack gap={4}>
            <TextInput label="Name, 1 to 40 characters" value={name} onChange={(v) => setName(v.slice(0, 40))} width={320} autoComplete="off" />
            <Card variant="muted"><VStack gap={2}><HStack gap={1}><Side action="BUY" /><Text>when all of these are true</Text></HStack>
              <CondRows side="long" rows={long} setRows={setLong} conditions={lab.conditions} /></VStack></Card>
            <Card variant="muted"><VStack gap={2}><HStack gap={1}><Side action="SELL" /><Text>when all of these are true</Text></HStack>
              <CondRows side="short" rows={short} setRows={setShort} conditions={lab.conditions} /></VStack></Card>
            <HStack gap={3} vAlign="end" wrap="wrap">
              <NumberInput label="Target, R (0.5 to 10)" value={rr} onChange={setRr} min={0.5} max={10} step={0.1} width={160} />
              <NumberInput label="Stop, ATR (0.5 to 5)" value={atr} onChange={setAtr} min={0.5} max={5} step={0.1} width={160} />
              <TextInput label="Test on market" value={symbol} onChange={setSymbol} autoCapitalize="characters" hasSpellCheck={false} width={160} />
              <Button label="Backtest it" isLoading={testing} onClick={() => void test()} />
              <Button type="submit" variant="primary" label="Save strategy" />
            </HStack>
            <Text type="supporting" color="secondary">A signal fires on the candle where all conditions first become true. Saved strategies join every scan and must prove themselves like the built-in ones: 20 or more past trades, positive after costs.</Text>
          </VStack>
        </form>
      ) : null}
      {error ? <Banner status="error" title="That did not work" description={error} /> : null}
      {result ? (
        <Banner status={b.proven ? (b.avg_r > 0 ? 'success' : 'error') : 'warning'} title={`${result.symbol} ${result.interval}: ${verdict}`}
          description={`${b.total_trades} trades, win rate ${b.win_rate}%, average ${fmtR(b.avg_r)}, total ${fmtR(b.total_r)}, worst run ${b.max_drawdown_r}R. Now: ${String(result.signal || 'neutral').toLowerCase()}. ${result.description}`} />
      ) : null}
      <AlertDialog isOpen={!!deleting} onOpenChange={(o) => { if (!o) setDeleting(null); }} title="Delete this strategy?"
        description="It stops appearing in scans." actionLabel="Delete" onAction={remove} />
    </Panel>
  );
}

export default function Lab() {
  const [lab, setLab] = useState<any | null>(null);
  const [error, setError] = useState('');
  const load = useCallback(() => api('/api/strategies').then((d) => { setLab(d); setError(''); }).catch((e) => setError(errorText(e))), []);
  useEffect(() => { void load(); }, [load]);
  return (
    <VStack gap={6}>
      <PageHead title="Strategy lab">
        Tune the built-in strategies on one market, or build your own from simple rules. Every change has to prove itself on data it has not seen.
      </PageHead>
      {error ? <Banner status="error" title="The lab did not load" description={error} /> : null}
      {lab ? <><Tune lab={lab} reload={() => void load()} /><Custom lab={lab} reload={() => void load()} /></> : (!error ? <Spinner aria-label="Loading" /> : null)}
    </VStack>
  );
}
