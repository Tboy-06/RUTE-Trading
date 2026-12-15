/* eslint-disable @typescript-eslint/no-explicit-any */
// The trade check: 24 checks against the live price before a paper trade opens.
// Blocking checks stop the trade; warnings need the box ticked.
// The stop and target can be dragged on the R ruler: the checks and the size then run again for them.
// Astryx's scrolling dialog: the middle scrolls, and the footer with the buttons stays on screen
// however tall the checks and the chart make the box.
import { useEffect, useRef, useState } from 'react';
import { Dialog, DialogHeader } from '@astryxdesign/core/Dialog';
import { Layout, LayoutContent, LayoutFooter } from '@astryxdesign/core/Layout';
import { VStack } from '@astryxdesign/core/VStack';
import { HStack } from '@astryxdesign/core/HStack';
import { Text } from '@astryxdesign/core/Text';
import { Button } from '@astryxdesign/core/Button';
import { Icon } from '@astryxdesign/core/Icon';
import { Banner } from '@astryxdesign/core/Banner';
import { CheckboxInput } from '@astryxdesign/core/CheckboxInput';
import { Collapsible } from '@astryxdesign/core/Collapsible';
import { List, ListItem } from '@astryxdesign/core/List';
import { MetadataList, MetadataListItem } from '@astryxdesign/core/MetadataList';
import { Spinner } from '@astryxdesign/core/Spinner';
import { CheckCircleIcon, ExclamationTriangleIcon, NoSymbolIcon } from '@heroicons/react/24/outline';
import { useRute } from '../app/rute';
import { api, ApiError, errorText, post } from '../lib/api';
import { fmtMoney, fmtPrice, fmtR } from '../lib/format';
import { reducedMotion, tweenNumber } from '../lib/motion';
import { StatusDot } from '@astryxdesign/core/StatusDot';
import { useMediaQuery } from '@astryxdesign/core/hooks';
import { RollingNumber, Side } from './bits';
import { RRuler } from './RRuler';
import type { Levels } from './RRuler';
import { MiniChart } from './MiniChart';
import { Verdict, verdictOf } from './Verdict';
import { setTradeVerdict } from '../lib/ambient';

const LEVEL: Record<string, { icon: typeof CheckCircleIcon; color: 'success' | 'warning' | 'error'; word: string }> = {
  BLOCK: { icon: NoSymbolIcon, color: 'error', word: 'Blocks the trade' },
  WARN: { icon: ExclamationTriangleIcon, color: 'warning', word: 'Warning' },
  PASS: { icon: CheckCircleIcon, color: 'success', word: 'Passed' },
};

function Checks({ items }: { items: any[] }) {
  return (
    <List density="compact" edge="flush">
      {items.map((c) => {
        const l = LEVEL[c.level] || LEVEL.WARN;
        return (
          <ListItem key={c.id} align="first-line"
            startContent={<Icon icon={l.icon} size="sm" color={l.color} label={l.word} />}
            label={<Text weight="medium">{c.title}</Text>}
            description={<Text type="supporting" color="secondary">{c.message}</Text>} />
        );
      })}
    </List>
  );
}

export function TradeDialog() {
  const { trade, closeTrade, notify, go, page } = useRute();
  const [result, setResult] = useState<any | null>(null);
  const [error, setError] = useState('');
  const [ack, setAck] = useState(false);
  const [placing, setPlacing] = useState(false);
  // Live while the box is open: the last few candles every 5 seconds.
  const [live, setLive] = useState<{ price: number; candles: any[] } | null>(null);
  // Your own stop and target, moved on the ruler; null means the strategy's.
  const [own, setOwn] = useState<Levels | null>(null);
  const [rechecking, setRechecking] = useState(false);
  // Phones: two price columns, so long prices are not broken across lines (768px is Astryx's md breakpoint).
  const isPhone = useMediaQuery('(max-width: 767px)');
  const touched = useRef(false);
  const stopReset = useRef<() => void>(() => undefined);

  useEffect(() => {
    if (!trade) return;
    setResult(null);
    setError('');
    setAck(false);
    setLive(null);
    setOwn(null);
    touched.current = false;
    post('/api/trade/check', trade).then(setResult).catch((e) => setError(errorText(e)));
  }, [trade]);

  // The light behind the glass takes the verdict's colour while the box is open.
  useEffect(() => {
    setTradeVerdict(trade && result?.summary ? verdictOf(result.summary, !!result.can_trade) : null);
  }, [trade, result]);
  useEffect(() => () => setTradeVerdict(null), []);

  // Run the checks again for your levels, once you stop moving them.
  useEffect(() => {
    if (!trade || !touched.current) return;
    let gone = false;
    setRechecking(true);
    const id = window.setTimeout(async () => {
      try {
        const r = await post('/api/trade/check', { ...trade, ...(own ? { sl: own.sl, tp1: own.tp1 } : {}) });
        if (!gone) { setResult(r); setAck(false); setError(''); }
      } catch (e) {
        if (!gone) setError(errorText(e));
      } finally {
        if (!gone) setRechecking(false);
      }
    }, 450);
    return () => { gone = true; window.clearTimeout(id); };
  }, [own, trade]);
  useEffect(() => () => stopReset.current(), []);

  const liveSymbol = result?.setup?.symbol || '';
  const liveInterval = result?.setup?.interval || trade?.interval || '1h';
  useEffect(() => {
    if (!trade || !liveSymbol) return;
    let gone = false;
    const pull = async () => {
      if (document.hidden) return;
      try {
        const d = await api(`/api/chart/${encodeURIComponent(liveSymbol)}/live?interval=${encodeURIComponent(liveInterval)}`);
        const candles = d.candles || [];
        if (!gone && candles.length) setLive({ price: candles[candles.length - 1].close, candles });
      } catch {
        /* the next pull tries again */
      }
    };
    const id = window.setInterval(pull, 5000);
    return () => { gone = true; window.clearInterval(id); };
  }, [trade, liveSymbol, liveInterval]);

  const place = async () => {
    if (!trade || !result) return;
    if (result.needs_ack && !ack) { notify('Tick the box to confirm you read the warnings'); return; }
    setPlacing(true);
    try {
      const res: any = await post('/api/trade/open', {
        ...trade, ...(own ? { sl: own.sl, tp1: own.tp1 } : {}), acknowledge_warnings: ack,
      });
      closeTrade();
      notify(`Paper trade opened: ${res.position.symbol} ${res.position.action === 'BUY' ? 'buy' : 'sell'}`);
      if (page !== 'paper') go('paper');
    } catch (e) {
      if (e instanceof ApiError && e.detail && typeof e.detail === 'object' && (e.detail as any).checks) {
        setResult({ ...(e.detail as any), setup: result.setup });
      }
      notify(errorText(e));
    } finally {
      setPlacing(false);
    }
  };

  const s = result?.setup || {};
  const checks: any[] = result?.checks || [];
  const problems = checks.filter((c) => c.level !== 'PASS').sort((a, b) => (a.level === 'BLOCK' ? 0 : 1) - (b.level === 'BLOCK' ? 0 : 1));
  const passed = checks.filter((c) => c.level === 'PASS');
  const sum = result?.summary;
  const sizing = result?.sizing || {};
  const price: number | null = live?.price ?? result?.live_price ?? null;
  // The strategy's levels set the ruler's scale; yours are drawn on it.
  const base: Levels = { sl: s.strategy_sl ?? s.sl, tp1: s.strategy_tp1 ?? s.tp1 };
  const lv: Levels = own ?? base;
  const risk = Math.abs((s.entry ?? 0) - (lv.sl ?? 0));
  const buy = s.action === 'BUY';
  const nowR = price !== null && risk > 0 ? ((price - s.entry) / risk) * (buy ? 1 : -1) : null;
  const pastStop = price !== null && lv.sl ? (buy ? price <= lv.sl : price >= lv.sl) : false;
  const pastTarget = price !== null && lv.tp1 ? (buy ? price >= lv.tp1 : price <= lv.tp1) : false;
  const unit = Math.abs((s.entry ?? 0) - (base.sl ?? 0));
  const same = (a: number, b: number) => Math.abs(a - b) <= unit * 0.001;

  const moveLevels = (next: Levels) => {
    stopReset.current();
    touched.current = true;
    setOwn(same(next.sl, base.sl) && same(next.tp1, base.tp1) ? null : next);
  };
  // Back to the strategy's levels: the handles glide home, then the checks run again.
  const resetLevels = () => {
    if (!own) return;
    const from = own;
    stopReset.current = tweenNumber(0, 1, (t) => {
      if (t >= 1) { stopReset.current = () => undefined; setOwn(null); return; }
      setOwn({ sl: from.sl + (base.sl - from.sl) * t, tp1: from.tp1 + (base.tp1 - from.tp1) * t });
    }, 400);
  };

  return (
    <Dialog isOpen={!!trade} onOpenChange={(o) => { if (!o) closeTrade(); }} width={560} purpose="form" maxHeight="90dvh">
      <Layout
        header={
          <DialogHeader onOpenChange={(o) => { if (!o) closeTrade(); }}
            title={result ? `${s.name || s.symbol}` : 'Checking the trade'}
            subtitle={result ? <HStack gap={1} vAlign="center"><Side action={s.action} /><Text color="secondary">{s.strategy}</Text></HStack> : undefined} />
        }
        content={
      <LayoutContent padding={4}>
      <VStack gap={4}>
        <Text type="supporting" color="secondary">
          A practice trade with paper money: RUTE checks it at the live price, and if nothing blocks it you can place it.
          No real money moves and no broker account is needed.
        </Text>
        {error ? <Banner status="error" title="The check did not run" description={error} /> : null}
        {!result && !error ? (
          <HStack gap={2} vAlign="center"><Spinner aria-label="Checking" /><Text color="secondary">Checking at the live price</Text></HStack>
        ) : null}
        {result ? (
          <VStack gap={4}>
            {sum ? <Verdict pass={sum.pass} warn={sum.warn} block={sum.block} canTrade={!!result.can_trade} isChecking={rechecking} /> : null}
            <MetadataList columns={isPhone ? 2 : 4}>
              <MetadataListItem label="Live"><RollingNumber plain value={price ?? 0} format={fmtPrice} /></MetadataListItem>
              <MetadataListItem label="Entry"><Text hasTabularNumbers>{fmtPrice(s.entry)}</Text></MetadataListItem>
              <MetadataListItem label={own ? 'Your stop' : 'Stop'}><Text hasTabularNumbers>{fmtPrice(lv.sl)}</Text></MetadataListItem>
              <MetadataListItem label={own ? 'Your target' : 'Target'}><Text hasTabularNumbers>{fmtPrice(lv.tp1)}</Text></MetadataListItem>
            </MetadataList>
            <RRuler action={s.action} entry={s.entry} sl={lv.sl} tp1={lv.tp1} price={price} size="lg"
              edit={{ base, onChange: moveLevels }} />
            {own ? (
              <HStack gap={2} vAlign="center" hAlign="between" wrap="wrap">
                <Text type="supporting" color="secondary">
                  {rechecking ? 'Checking your levels' : 'Checks and size are for your levels'}
                </Text>
                <Button label="Use the strategy's levels" size="sm" variant="ghost" onClick={resetLevels} />
              </HStack>
            ) : (
              <Text type="supporting" color="secondary">
                {rechecking ? 'Checking the strategy\'s levels' : 'Drag the stop or target to try your own levels'}
              </Text>
            )}
            {nowR !== null ? (
              <HStack gap={2} vAlign="center" wrap="wrap">
                <StatusDot variant="success" label="Live" isPulsing={!reducedMotion()} />
                <Text type="supporting" color="secondary">Price now</Text>
                <RollingNumber value={nowR} format={(v) => fmtR(v)} tone={nowR > 0.005 ? 'success' : nowR < -0.005 ? 'error' : 'neutral'} type="supporting" weight="semibold" />
                <Text type="supporting" color="secondary">{nowR >= 0 ? "in the trade's favour" : 'against the trade'}, updated every 5 seconds</Text>
              </HStack>
            ) : null}
            {pastStop ? <Banner status="error" title="Price has reached the stop" description="Placing the trade now would be blocked: it would lose straight away." /> : null}
            {!pastStop && pastTarget ? <Banner status="warning" title="Price has already reached the target" description="The move has happened. Placing the trade now would be blocked." /> : null}
            <MiniChart symbol={s.symbol || trade?.symbol || ''} interval={liveInterval}
              levels={{ entry: s.entry, sl: lv.sl, tp1: lv.tp1 }} live={live?.candles} />
            {sizing.qty ? (
              <Text type="supporting" color="secondary" hasTabularNumbers>
                Size {sizing.qty} units, worth {fmtMoney(sizing.notional)}, with {fmtMoney(sizing.risk_amount)} at risk
              </Text>
            ) : null}
            {problems.length ? <Checks items={problems} /> : null}
            {passed.length ? (
              <Collapsible defaultIsOpen={false} trigger={<Text weight="medium">{passed.length} checks passed</Text>}>
                <Checks items={passed} />
              </Collapsible>
            ) : null}
          </VStack>
        ) : null}
      </VStack>
      </LayoutContent>
        }
        footer={result ? (
          <LayoutFooter padding={4} hasDivider>
            <VStack gap={3}>
              {result.can_trade && result.needs_ack ? (
                <CheckboxInput label="I read the warnings and still want this trade" value={ack} onChange={setAck} />
              ) : null}
              <HStack gap={2} hAlign="between" vAlign="center" wrap="wrap">
                <Text type="supporting" color="secondary">Paper trading only. Not financial advice.</Text>
                <HStack gap={2}>
                  <Button label={result.can_trade ? 'Cancel' : 'Close'} variant="ghost" onClick={closeTrade} />
                  {result.can_trade ? <Button label={placing ? 'Placing' : 'Place paper trade'} variant="primary" isLoading={placing} isDisabled={rechecking} onClick={place} /> : null}
                </HStack>
              </HStack>
            </VStack>
          </LayoutFooter>
        ) : undefined}
      />
    </Dialog>
  );
}
