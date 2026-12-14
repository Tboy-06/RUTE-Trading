/* eslint-disable @typescript-eslint/no-explicit-any */
import { useEffect, useRef, useState } from 'react';
import { VStack } from '@astryxdesign/core/VStack';
import { HStack } from '@astryxdesign/core/HStack';
import { Grid } from '@astryxdesign/core/Grid';
import { Card } from '@astryxdesign/core/Card';
import { Heading } from '@astryxdesign/core/Heading';
import { Text } from '@astryxdesign/core/Text';
import { Token } from '@astryxdesign/core/Token';
import { StatusDot } from '@astryxdesign/core/StatusDot';
import { Table, proportional } from '@astryxdesign/core/Table';
import type { TableColumn } from '@astryxdesign/core/Table';
import { EmptyState } from '@astryxdesign/core/EmptyState';
import { Banner } from '@astryxdesign/core/Banner';
import { useRute } from '../app/rute';
import { api, errorText } from '../lib/api';
import { fmtPct, fmtPrice, labelInterval, sentence, timeOf, toneOf } from '../lib/format';
import { Panel, RValue, Side, Toned } from '../components/bits';
import { LiveChart } from '../components/LiveChart';

const TF_NAMES: Record<string, string> = { m15: '15 minutes', h1: '1 hour', macro: 'Daily' };
const trendDot = (t: string) => (String(t).includes('BULL') ? 'success' : String(t).includes('BEAR') ? 'error' : 'neutral') as 'success' | 'error' | 'neutral';

export default function Analysis() {
  const { asset, openAnalysis, interval, scan, scanVersion } = useRute();
  const [detail, setDetail] = useState<any | null>(null);
  const [error, setError] = useState('');
  const [updated, setUpdated] = useState<number | null>(null);
  const [price, setPrice] = useState<number | null>(null);
  const latest = useRef('');

  // The market's numbers: when the market or candle size changes, and again after every scan.
  useEffect(() => {
    const key = `${asset}|${interval}`;
    latest.current = key;
    api(`/api/asset/${encodeURIComponent(asset)}?interval=${interval}`)
      .then((d) => {
        if (latest.current !== key) return;
        setDetail(d);
        setPrice(null);
        setError('');
        setUpdated(Date.now() / 1000);
      })
      .catch((e) => { if (latest.current === key) setError(errorText(e)); });
  }, [asset, interval, scanVersion]);

  const d = detail && (detail.symbol || '').toUpperCase() === asset.toUpperCase() ? detail : null;
  const chips: any[] = (scan?.all_results || []).slice(0, 10);
  if (!chips.some((r) => r.symbol === asset)) chips.unshift({ symbol: asset, name: d?.name || asset });

  const columns: TableColumn<any>[] = [
    {
      key: 'name', header: 'Strategy', width: proportional(3, { minWidth: 64 }),
      renderCell: (st) => (
        <VStack gap={0}>
          <Text weight="medium">{st.name}</Text>
          <Text type="supporting" color="secondary" maxLines={2}>{st.description}</Text>
        </VStack>
      ),
    },
    { key: 'signal', header: 'Signal now', width: proportional(1, { minWidth: 64 }), renderCell: (st) => <Side action={st.signal} /> },
    { key: 'avg_r', header: 'Avg result', width: proportional(1, { minWidth: 64 }), align: 'end', renderCell: (st) => <RValue r={st.backtest?.avg_r} /> },
    { key: 'win', header: 'Win rate', width: proportional(1, { minWidth: 64 }), align: 'end', renderCell: (st) => <Text hasTabularNumbers>{st.backtest?.win_rate ?? '--'}%</Text> },
    { key: 'pf', header: 'Profit factor', width: proportional(1, { minWidth: 64 }), align: 'end', renderCell: (st) => <Text hasTabularNumbers>{st.backtest?.profit_factor ?? '--'}</Text> },
    {
      key: 'trades', header: 'Trades', width: proportional(1, { minWidth: 64 }), align: 'end',
      renderCell: (st) => (
        <VStack gap={0} hAlign="end">
          <Text hasTabularNumbers>{st.backtest?.total_trades ?? 0}</Text>
          {st.backtest?.proven ? null : <Text type="supporting" color="secondary">not proven</Text>}
        </VStack>
      ),
    },
    {
      key: 'last', header: 'Last 3 trades', width: proportional(1.6, { minWidth: 64 }), align: 'end',
      renderCell: (st) => {
        const last = (st.backtest?.trades || []).slice(-3);
        if (!last.length) return <Text color="secondary">none</Text>;
        return (
          <HStack gap={2} hAlign="end">
            {last.map((t: any, i: number) => <RValue key={i} r={t.r} type="supporting" />)}
          </HStack>
        );
      },
    },
  ];

  return (
    <VStack gap={6}>
      <HStack gap={4} hAlign="between" vAlign="end" wrap="wrap">
        <VStack gap={1}>
          <Heading level={1}>{d?.name || asset}</Heading>
          <Text color="secondary">{d?.symbol || asset}{d?.type ? ` · ${d.type}` : ''}</Text>
        </VStack>
        {d ? (
          <VStack gap={0} hAlign="end">
            <Text type="display-3" weight="semibold" hasTabularNumbers>{fmtPrice(price ?? d.current_price)}</Text>
            <HStack gap={2} vAlign="center">
              <Toned tone={toneOf(d.change_pct)} tabular>{fmtPct(d.change_pct)}</Toned>
              {d.confluence ? (
                <HStack gap={1} vAlign="center">
                  <Text type="supporting" color="secondary">Bias</Text>
                  {d.confluence === 'NEUTRAL' ? <Text type="supporting" color="secondary">neutral</Text> : <Side action={d.confluence} />}
                  <Text type="supporting" color="secondary">· {d.confluence_score || 0}% of strategies agree</Text>
                </HStack>
              ) : null}
            </HStack>
          </VStack>
        ) : null}
      </HStack>

      <HStack gap={1} wrap="wrap">
        {chips.map((r) => (
          <Token key={r.symbol} label={r.name || r.symbol} color={r.symbol === asset ? 'blue' : 'default'}
            onClick={() => openAnalysis(r.symbol)} description={r.symbol === asset ? 'Showing now' : `Show ${r.symbol}`} />
        ))}
      </HStack>

      {error ? <Banner status="error" title="This market did not load" description={error} /> : null}

      <Card><LiveChart symbol={asset} initialTf={interval} onPrice={setPrice} /></Card>

      {d?.mtf ? (
        <Panel title="Timeframes" end={<Text type="supporting" color="secondary">{sentence(d.mtf.confluence_grade)} · {d.mtf.confluence_score}%</Text>}>
          <Grid columns={{ minWidth: 180, max: 3, repeat: 'fit' }} gap={3}>
            {['m15', 'h1', 'macro'].map((k) => {
              const t = d.mtf[k] || {};
              return (
                <Card key={k} variant="muted">
                  <VStack gap={1}>
                    <Text type="supporting" color="secondary">{TF_NAMES[k]}</Text>
                    <HStack gap={2} vAlign="center">
                      <StatusDot variant={trendDot(t.trend)} label={sentence(t.desc || t.trend)} />
                      <Text weight="medium">{sentence(t.desc || t.trend)}</Text>
                    </HStack>
                    <Text type="supporting" color="secondary" hasTabularNumbers>RSI {t.rsi ?? '--'}</Text>
                  </VStack>
                </Card>
              );
            })}
          </Grid>
        </Panel>
      ) : null}

      <Panel title="Strategies on this market"
        intro={`Backtest after costs on ${labelInterval(interval)} candles, checked again after every scan. Signal now is what each strategy says on the latest finished candle.${updated ? ` Updated ${timeOf(updated)}` : ''}`}>
        <Table<any> data={d?.strategies || []} columns={columns} idKey="strategy_id" dividers="rows" verticalAlign="top"
          emptyState={<EmptyState isCompact title={d ? 'No strategy results for this market' : 'Loading'} />} />
      </Panel>
    </VStack>
  );
}
