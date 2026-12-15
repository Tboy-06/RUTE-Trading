/* eslint-disable @typescript-eslint/no-explicit-any */
import { useMemo, useState } from 'react';
import type { FormEvent } from 'react';
import { VStack } from '@astryxdesign/core/VStack';
import { HStack } from '@astryxdesign/core/HStack';
import { Card } from '@astryxdesign/core/Card';
import { Text } from '@astryxdesign/core/Text';
import { Button } from '@astryxdesign/core/Button';
import { Icon } from '@astryxdesign/core/Icon';
import { TextInput } from '@astryxdesign/core/TextInput';
import { Table, proportional } from '@astryxdesign/core/Table';
import type { TableColumn } from '@astryxdesign/core/Table';
import { Pagination } from '@astryxdesign/core/Pagination';
import { Selector } from '@astryxdesign/core/Selector';
import { EmptyState } from '@astryxdesign/core/EmptyState';
import { List, ListItem } from '@astryxdesign/core/List';
import { useMediaQuery } from '@astryxdesign/core/hooks';
import { PresentationChartLineIcon } from '@heroicons/react/24/outline';
import { useRute } from '../app/rute';
import { fmtPct, fmtPrice, toneOf } from '../lib/format';
import { PageHead, Side, Toned } from '../components/bits';

const CATEGORIES = [
  { value: 'all', label: 'All markets' },
  { value: 'crypto', label: 'Crypto' },
  { value: 'stock', label: 'Stocks' },
  { value: 'forex', label: 'Forex and commodities' },
];

export default function Markets() {
  const { scan, openAnalysis, notify } = useRute();
  const [category, setCategory] = useState('all');
  const [query, setQuery] = useState('');
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(25);
  // Phones get one row per market instead of a table that scrolls sideways (768px is Astryx's md breakpoint).
  const isPhone = useMediaQuery('(max-width: 767px)');

  const rows: any[] = useMemo(() => {
    let all: any[] = scan?.all_results || [];
    if (category === 'forex') all = all.filter((r) => r.type === 'forex' || r.type === 'commodity');
    else if (category !== 'all') all = all.filter((r) => String(r.type || '').toLowerCase().includes(category));
    const q = query.trim().toLowerCase();
    if (q) all = all.filter((r) => r.symbol.toLowerCase().includes(q) || String(r.name || '').toLowerCase().includes(q));
    return all;
  }, [scan, category, query]);

  const pages = Math.max(1, Math.ceil(rows.length / pageSize));
  const current = Math.min(page, pages);
  const shown = rows.slice((current - 1) * pageSize, current * pageSize);

  const analyzeTicker = (e?: FormEvent) => {
    e?.preventDefault();
    const val = query.trim().toUpperCase();
    if (!val) { notify('Type a ticker first, for example AAPL or EURUSD=X'); return; }
    openAnalysis(val);
  };

  const columns: TableColumn<any>[] = [
    {
      key: 'name', header: 'Market', width: proportional(3, { minWidth: 64 }),
      renderCell: (r) => (
        <VStack gap={0}>
          <Text weight="medium" maxLines={1}>{r.name}</Text>
          <Text type="supporting" color="secondary">{r.symbol}</Text>
        </VStack>
      ),
    },
    { key: 'type', header: 'Type', width: proportional(1, { minWidth: 64 }), renderCell: (r) => <Text color="secondary">{r.type}</Text> },
    { key: 'current_price', header: 'Price', width: proportional(1.5, { minWidth: 64 }), align: 'end',
      renderCell: (r) => <Text hasTabularNumbers>{fmtPrice(r.current_price)}</Text> },
    { key: 'change_pct', header: 'Change', width: proportional(1, { minWidth: 64 }), align: 'end',
      renderCell: (r) => <Toned tone={toneOf(r.change_pct)} tabular>{fmtPct(r.change_pct)}</Toned> },
    {
      key: 'confluence', header: 'Bias', width: proportional(1.5, { minWidth: 64 }),
      renderCell: (r) => (
        <HStack gap={1} vAlign="center">
          {r.confluence === 'BUY' || r.confluence === 'SELL' ? <Side action={r.confluence} /> : <Text color="secondary">Neutral</Text>}
          <Text type="supporting" color="secondary" hasTabularNumbers>{r.confluence_score ?? 0}%</Text>
        </HStack>
      ),
    },
    { key: 'avg_win_rate', header: 'Avg win rate', width: proportional(1, { minWidth: 64 }), align: 'end',
      renderCell: (r) => r.avg_win_rate
        ? <Text hasTabularNumbers>{r.avg_win_rate}%</Text>
        : <Text color="secondary">--</Text> },
    { key: 'act', header: '', width: proportional(1.2, { minWidth: 64 }), align: 'end',
      renderCell: (r) => <Button label="Analyze" size="sm" variant="ghost" icon={<Icon icon={PresentationChartLineIcon} />}
        onClick={() => openAnalysis(r.symbol)} /> },
  ];

  return (
    <VStack gap={6}>
      <PageHead title="Markets">
        {(scan?.all_results || []).length} markets from the last scan, with the strategies' combined bias.
        {isPhone ? ' Tap a market to open its chart.' : ' Avg win rate counts only proven strategies that are signalling now.'}
      </PageHead>
      <HStack gap={3} hAlign="between" vAlign="end" wrap="wrap">
        <Selector label="Market type" isLabelHidden options={CATEGORIES} value={category} width={240}
          onChange={(v) => { if (v) { setCategory(v); setPage(1); } }} />
        <form onSubmit={analyzeTicker} role="search">
          <HStack gap={2} vAlign="end" wrap="wrap">
            <TextInput label="Filter markets, or type an exact ticker to analyze" isLabelHidden startIcon="search"
              placeholder="Name or ticker" value={query} onChange={(v) => { setQuery(v); setPage(1); }}
              autoCapitalize="characters" hasSpellCheck={false} hasClear />
            <Button type="submit" label="Analyze ticker" tooltip="Open the exact ticker in Analysis" />
          </HStack>
        </form>
      </HStack>
      {isPhone ? (
        <Card padding={0}>
          {shown.length ? (
            <List hasDividers>
              {shown.map((r) => (
                <ListItem key={r.symbol} onClick={() => openAnalysis(r.symbol)}
                  label={<Text weight="medium" maxLines={1}>{r.name}</Text>}
                  description={
                    <HStack gap={2} vAlign="center" wrap="wrap">
                      <Text type="supporting" color="secondary">{r.symbol}</Text>
                      {r.confluence === 'BUY' || r.confluence === 'SELL'
                        ? <HStack gap={1} vAlign="center"><Side action={r.confluence} /><Text type="supporting" color="secondary" hasTabularNumbers>{r.confluence_score ?? 0}%</Text></HStack>
                        : <Text type="supporting" color="secondary">Neutral</Text>}
                    </HStack>
                  }
                  endContent={
                    <VStack gap={0} hAlign="end">
                      <Text hasTabularNumbers>{fmtPrice(r.current_price)}</Text>
                      <Toned tone={toneOf(r.change_pct)} type="supporting" tabular>{fmtPct(r.change_pct)}</Toned>
                    </VStack>
                  } />
              ))}
            </List>
          ) : (
            <EmptyState isCompact title={scan ? 'No markets match' : 'Scanning markets'}
              description={scan ? 'Press Analyze ticker to open an exact ticker such as AAPL or EURUSD=X.' : 'The first scan can take a minute.'} />
          )}
        </Card>
      ) : (
      <Card padding={0}>
        <Table<any> data={shown} columns={columns} idKey="symbol" hasHover dividers="rows"
          emptyState={<EmptyState isCompact title={scan ? 'No markets match' : 'Scanning markets'}
            description={scan ? 'Press Analyze ticker to open an exact ticker such as AAPL or EURUSD=X.' : 'The first scan can take a minute.'} />} />
      </Card>
      )}
      <Pagination page={current} onChange={setPage} totalItems={rows.length} pageSize={pageSize}
        pageSizeOptions={[25, 50, 100]} onPageSizeChange={(n) => { setPageSize(n); setPage(1); }} />
    </VStack>
  );
}
