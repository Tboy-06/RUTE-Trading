/* eslint-disable @typescript-eslint/no-explicit-any */
import { useCallback, useEffect, useState } from 'react';
import { VStack } from '@astryxdesign/core/VStack';
import { HStack } from '@astryxdesign/core/HStack';
import { Grid } from '@astryxdesign/core/Grid';
import { Card } from '@astryxdesign/core/Card';
import { Text } from '@astryxdesign/core/Text';
import { Link } from '@astryxdesign/core/Link';
import { Button } from '@astryxdesign/core/Button';
import { Icon } from '@astryxdesign/core/Icon';
import { StatusDot } from '@astryxdesign/core/StatusDot';
import { Table, proportional } from '@astryxdesign/core/Table';
import type { TableColumn } from '@astryxdesign/core/Table';
import { EmptyState } from '@astryxdesign/core/EmptyState';
import { Banner } from '@astryxdesign/core/Banner';
import { ArrowPathIcon } from '@heroicons/react/24/outline';
import { useRute } from '../app/rute';
import { api, errorText } from '../lib/api';
import { fmtPct, fmtPrice, fmtR, sentence, toneOf } from '../lib/format';
import { PageHead, RValue, Side, Stat, Toned } from '../components/bits';

const STATUS: Record<string, [ 'success' | 'error' | 'neutral' | 'accent', string ]> = {
  ACTIVE: ['accent', 'Open'],
  HIT_TP1: ['success', 'Target hit'],
  HIT_TP2: ['success', 'Second target hit'],
  HIT_SL: ['error', 'Stopped out'],
  EXPIRED: ['neutral', 'Expired'],
};

export default function Journal() {
  const { openAnalysis } = useRute();
  const [d, setD] = useState<any | null>(null);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    try { setD(await api('/api/journal')); setError(''); } catch (e) { setError(errorText(e)); }
  }, []);
  useEffect(() => { void load(); }, [load]);

  const cols: TableColumn<any>[] = [
    { key: 'name', header: 'Market', width: proportional(2.2, { minWidth: 64 }), renderCell: (t) => (
      <VStack gap={0}>
        <Link onClick={() => openAnalysis(t.symbol)}>{t.name}</Link>
        <Text type="supporting" color="secondary">{t.datetime_str}</Text>
      </VStack>) },
    { key: 'action', header: 'Side', width: proportional(0.8, { minWidth: 64 }), renderCell: (t) => <Side action={t.action} /> },
    { key: 'strategy', header: 'Strategy', width: proportional(2, { minWidth: 64 }), renderCell: (t) => <Text color="secondary" maxLines={2}>{t.strategy}</Text> },
    { key: 'entry_price', header: 'Entry', width: proportional(1.2, { minWidth: 64 }), align: 'end', renderCell: (t) => <Text hasTabularNumbers>{fmtPrice(t.entry_price)}</Text> },
    { key: 'sl', header: 'Stop', width: proportional(1.2, { minWidth: 64 }), align: 'end', renderCell: (t) => <Text hasTabularNumbers>{fmtPrice(t.sl)}</Text> },
    { key: 'tp1', header: 'Target', width: proportional(1.2, { minWidth: 64 }), align: 'end', renderCell: (t) => <Text hasTabularNumbers>{fmtPrice(t.tp1)}</Text> },
    { key: 'current_price', header: 'Now', width: proportional(1.2, { minWidth: 64 }), align: 'end', renderCell: (t) => <Text hasTabularNumbers>{fmtPrice(t.current_price || t.entry_price)}</Text> },
    { key: 'pnl', header: 'Result', width: proportional(1.2, { minWidth: 64 }), align: 'end', renderCell: (t) => (
      <VStack gap={0} hAlign="end">
        <Toned tone={toneOf(t.current_pnl_pct)} tabular>{fmtPct(t.current_pnl_pct)}</Toned>
        {t.r_result !== null && t.r_result !== undefined ? <RValue r={t.r_result} type="supporting" /> : null}
      </VStack>) },
    { key: 'status', header: 'Status', width: proportional(1.4, { minWidth: 64 }), renderCell: (t) => {
      const [dot, label] = STATUS[t.status] || ['neutral', sentence(t.status)];
      return <HStack gap={2} vAlign="center"><StatusDot variant={dot} label={label} /><Text>{label}</Text></HStack>;
    } },
  ];

  return (
    <VStack gap={6}>
      <PageHead title="Journal" end={<Button label="Refresh" icon={<Icon icon={ArrowPathIcon} />} onClick={() => void load()} />}>
        Every listed setup is followed against live prices until it hits its stop or target. This is the forward test,
        kept apart from your paper trades.
      </PageHead>
      {error ? <Banner status="error" title="Could not load the journal" description={error} /> : null}
      <Grid columns={{ minWidth: 200, max: 4, repeat: 'fit' }} gap={4}>
        <Stat label="Setups logged" value={d?.total_logged ?? '--'} />
        <Stat label="Still open" value={d?.active_trades ?? '--'} />
        <Stat label="Reached target" value={d?.forward_wins ?? '--'} />
        <Stat label="Win rate" value={d ? `${d.forward_win_rate ?? 0}%` : '--'}
          note={d?.forward_avg_r === null || d?.forward_avg_r === undefined ? 'Closed setups only' : `Average ${fmtR(d.forward_avg_r)} per closed setup`} />
      </Grid>
      <Card padding={0}>
        <Table<any> data={d?.trades || []} columns={cols} idKey="id" dividers="rows" hasHover
          emptyState={<EmptyState isCompact title="Nothing logged yet" description="Setups are logged automatically when a scan lists them." />} />
      </Card>
    </VStack>
  );
}
