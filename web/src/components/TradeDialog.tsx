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
import { ApiError, errorText, post } from '../lib/api';
import { fmtMoney, fmtPrice } from '../lib/format';
import { Side, Toned } from './bits';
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

  useEffect(() => {
    if (!trade) return;
    setResult(null);
    setError('');
    setAck(false);
    post('/api/trade/check', trade).then(setResult).catch((e) => setError(errorText(e)));
  }, [trade]);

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
              <MetadataListItem label="Live"><Text hasTabularNumbers>{fmtPrice(result.live_price)}</Text></MetadataListItem>
              <MetadataListItem label="Entry"><Text hasTabularNumbers>{fmtPrice(s.entry)}</Text></MetadataListItem>
              <MetadataListItem label="Stop"><Text hasTabularNumbers>{fmtPrice(s.sl)}</Text></MetadataListItem>
              <MetadataListItem label="Target"><Text hasTabularNumbers>{fmtPrice(s.tp1)}</Text></MetadataListItem>
            </MetadataList>
            <RRuler action={s.action} entry={s.entry} sl={s.sl} tp1={s.tp1} tp2={s.tp2} price={result.live_price} size="lg" />
            <MiniChart symbol={s.symbol || trade?.symbol || ''} interval={s.interval || trade?.interval || '1h'}
              levels={{ entry: s.entry, sl: s.sl, tp1: s.tp1 }} />
            {sum ? (
              <HStack gap={2} wrap="wrap">
                <Toned tone={sum.block ? 'error' : 'neutral'}>{sum.block} blocking</Toned>
                <Text color="secondary">,</Text>
                <Toned tone={sum.warn ? 'warning' : 'neutral'}>{sum.warn} warning{sum.warn === 1 ? '' : 's'}</Toned>
                <Text color="secondary">,</Text>
                <Toned tone={sum.pass ? 'success' : 'neutral'}>{sum.pass} passed</Toned>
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
            <Text type="supporting" color="secondary">Paper trading only. Not financial advice.</Text>
          </VStack>
        ) : null}
      </VStack>
    </Dialog>
  );
}
