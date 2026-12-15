/* eslint-disable @typescript-eslint/no-explicit-any */
// The trade check: 24 checks against the live price before a paper trade opens.
// Blocking checks stop the trade; warnings need the box ticked.
import { useEffect, useState } from 'react';
import { Dialog, DialogHeader } from '@astryxdesign/core/Dialog';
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
import { reducedMotion } from '../lib/motion';
import { StatusDot } from '@astryxdesign/core/StatusDot';
import { RollingNumber, Side, Toned } from './bits';
import { RRuler } from './RRuler';
import { MiniChart } from './MiniChart';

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

  useEffect(() => {
    if (!trade) return;
    setResult(null);
    setError('');
    setAck(false);
    setLive(null);
    post('/api/trade/check', trade).then(setResult).catch((e) => setError(errorText(e)));
  }, [trade]);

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
      const res: any = await post('/api/trade/open', { ...trade, acknowledge_warnings: ack });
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
  const risk = Math.abs((s.entry ?? 0) - (s.sl ?? 0));
  const buy = s.action === 'BUY';
  const nowR = price !== null && risk > 0 ? ((price - s.entry) / risk) * (buy ? 1 : -1) : null;
  const pastStop = price !== null && s.sl ? (buy ? price <= s.sl : price >= s.sl) : false;
  const pastTarget = price !== null && s.tp1 ? (buy ? price >= s.tp1 : price <= s.tp1) : false;

  return (
    <Dialog isOpen={!!trade} onOpenChange={(o) => { if (!o) closeTrade(); }} width={560} purpose="form">
      <DialogHeader onOpenChange={(o) => { if (!o) closeTrade(); }}
        title={result ? `${s.name || s.symbol}` : 'Checking the trade'}
        subtitle={result ? <HStack gap={1} vAlign="center"><Side action={s.action} /><Text color="secondary">{s.strategy}</Text></HStack> : undefined} />
      <VStack gap={4} padding={4}>
        {error ? <Banner status="error" title="The check did not run" description={error} /> : null}
        {!result && !error ? (
          <HStack gap={2} vAlign="center"><Spinner aria-label="Checking" /><Text color="secondary">Running 24 checks against the live price</Text></HStack>
        ) : null}
        {result ? (
          <VStack gap={4}>
            <MetadataList columns={4}>
              <MetadataListItem label="Live"><RollingNumber plain value={price ?? 0} format={fmtPrice} /></MetadataListItem>
              <MetadataListItem label="Entry"><Text hasTabularNumbers>{fmtPrice(s.entry)}</Text></MetadataListItem>
              <MetadataListItem label="Stop"><Text hasTabularNumbers>{fmtPrice(s.sl)}</Text></MetadataListItem>
              <MetadataListItem label="Target"><Text hasTabularNumbers>{fmtPrice(s.tp1)}</Text></MetadataListItem>
            </MetadataList>
            <RRuler action={s.action} entry={s.entry} sl={s.sl} tp1={s.tp1} tp2={s.tp2} price={price} size="lg" />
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
              levels={{ entry: s.entry, sl: s.sl, tp1: s.tp1 }} live={live?.candles} />
            {sum ? (
              <HStack gap={1} wrap="wrap">
                <Toned tone={sum.block ? 'error' : 'neutral'}>{`${sum.block} blocking,`}</Toned>
                <Toned tone={sum.warn ? 'warning' : 'neutral'}>{`${sum.warn} warning${sum.warn === 1 ? '' : 's'},`}</Toned>
                <Toned tone={sum.pass ? 'success' : 'neutral'}>{`${sum.pass} passed`}</Toned>
              </HStack>
            ) : null}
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
            {!result.can_trade ? (
              <Banner status="error" title="Blocked" description="Fix the items marked in red, or pick another setup." />
            ) : null}
            {result.can_trade && result.needs_ack ? (
              <CheckboxInput label="I read the warnings and still want this trade" value={ack} onChange={setAck} />
            ) : null}
            <HStack gap={2} hAlign="end">
              <Button label={result.can_trade ? 'Cancel' : 'Close'} variant="ghost" onClick={closeTrade} />
              {result.can_trade ? <Button label="Place paper trade" variant="primary" isLoading={placing} onClick={place} /> : null}
            </HStack>
            <Text type="supporting" color="secondary">The checks run again at the live price when you place the trade. Paper trading only. Not financial advice.</Text>
          </VStack>
        ) : null}
      </VStack>
    </Dialog>
  );
}
