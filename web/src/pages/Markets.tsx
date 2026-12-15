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
import { Table, proportional, useTableSortable, useTableSortableState } from '@astryxdesign/core/Table';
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
import { Sparkline } from '../components/Sparkline';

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

  // Click a column header to sort (the shadcn data-table idea); a third click returns to scan order.
  type SortKey = 'name' | 'current_price' | 'change_pct' | 'confluence' | 'avg_win_rate';
  const [sort, setSort] = useState<{ sortKey: SortKey; direction: 'ascending' | 'descending' }[]>([]);
  const num = (v: unknown) => (v === null || v === undefined || v === '' || !isFinite(Number(v)) ? -Infinity : Number(v));
  const { sortedData, sortConfig } = useTableSortableState<any, SortKey>({
    data: rows, sort, onSortChange: (next) => { setSort(next); setPage(1); },
    comparators: {
      name: (a, b) => String(a.name || a.symbol).localeCompare(String(b.name || b.symbol)),
      current_price: (a, b) => num(a.current_price) - num(b.current_price),
      change_pct: (a, b) => num(a.change_pct) - num(b.change_pct),
      // Bias sorts from strongest sell to strongest buy, so descending puts the best buys first.
      confluence: (a, b) => {
        const v = (r: any) => (r.confluence === 'BUY' ? 1 : r.confluence === 'SELL' ? -1 : 0) * num(r.confluence_score === undefined ? 0 : r.confluence_score);
        return v(a) - v(b);
      },
      avg_win_rate: (a, b) => num(a.avg_win_rate) - num(b.avg_win_rate),
    },
  });
  const sortable = useTableSortable<any, SortKey>(sortConfig);

  const pages = Math.max(1, Math.ceil(sortedData.length / pageSize));
  const current = Math.min(page, pages);
  const shown = sortedData.slice((current - 1) * pageSize, current * pageSize);

  const analyzeTicker = (e?: FormEvent) => {
    e?.preventDefault();
    const val = query.trim().toUpperCase();
    if (!val) { notify('Type a ticker first, for example AAPL or EURUSD=X'); return; }
    openAnalysis(val);
  };

  const columns: TableColumn<any>[] = [
    {
      key: 'name', header: 'Market', sortable: true, width: proportional(2.6, { minWidth: 64 }),
      renderCell: (r) => (
        <VStack gap={0}>
          <Text weight="medium" maxLines={1}>{r.name}</Text>
          <Text type="supporting" color="secondary">{r.symbol}</Text>
        </VStack>
      ),
    },
    { key: 'type', header: 'Type', width: proportional(1, { minWidth: 64 }), renderCell: (r) => <Text color="secondary">{r.type}</Text> },
    { key: 'current_price', header: 'Price', sortable: true, width: proportional(1.5, { minWidth: 64 }), align: 'end',
      renderCell: (r) => <Text hasTabularNumbers>{fmtPrice(r.current_price)}</Text> },
    { key: 'spark', header: 'Trend', width: proportional(1.2, { minWidth: 100 }),
      renderCell: (r) => <Sparkline values={r.spark} /> },
    { key: 'change_pct', header: 'Change', sortable: true, width: proportional(1.2, { minWidth: 100 }), align: 'end',
      renderCell: (r) => <Toned tone={toneOf(r.change_pct)} tabular>{fmtPct(r.change_pct)}</Toned> },
    {
      key: 'confluence', header: 'Bias', sortable: true, width: proportional(1.5, { minWidth: 64 }),
      renderCell: (r) => (
        <HStack gap={1} vAlign="center">
          {r.confluence === 'BUY' || r.confluence === 'SELL' ? <Side action={r.confluence} /> : <Text color="secondary">Neutral</Text>}
          <Text type="supporting" color="secondary" hasTabularNumbers>{r.confluence_score ?? 0}%</Text>
        </HStack>
      ),
    },
    { key: 'avg_win_rate', header: 'Win rate', sortable: true, width: proportional(1.2, { minWidth: 100 }), align: 'end',
      renderCell: (r) => r.avg_win_rate
        ? <Text hasTabularNumbers>{r.avg_win_rate}%</Text>
        : <Text color="secondary">--</Text> },
    { key: 'act', header: '', width: proportional(1.6, { minWidth: 64 }), align: 'end',
      renderCell: (r) => <Button label="Analyze" size="sm" variant="ghost" icon={<Icon icon={PresentationChartLineIcon} />}
        onClick={() => openAnalysis(r.symbol)} /> },
  ];

  return (
    <VStack gap={6}>
      <PageHead title="Markets">
        {(scan?.all_results || []).length} markets from the last scan, with the strategies' combined bias.
        {isPhone ? ' Tap a market to open its chart.' : ' Each trend line covers the last 24 candles. Win rate is the average of the proven strategies signalling now.'}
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
                    <HStack gap={3} vAlign="center">
                      <Sparkline values={r.spark} width={56} height={24} />
                      <VStack gap={0} hAlign="end">
                        <Text hasTabularNumbers>{fmtPrice(r.current_price)}</Text>
                        <Toned tone={toneOf(r.change_pct)} type="supporting" tabular>{fmtPct(r.change_pct)}</Toned>
                      </VStack>
                    </HStack>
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
        <Table<any> data={shown} columns={columns} idKey="symbol" hasHover dividers="rows" plugins={{ sortable }}
          emptyState={<EmptyState isCompact title={scan ? 'No markets match' : 'Scanning markets'}
            description={scan ? 'Press Analyze ticker to open an exact ticker such as AAPL or EURUSD=X.' : 'The first scan can take a minute.'} />} />
      </Card>
      )}
      <Pagination page={current} onChange={setPage} totalItems={rows.length} pageSize={pageSize}
        pageSizeOptions={[25, 50, 100]} onPageSizeChange={(n) => { setPageSize(n); setPage(1); }} />
    </VStack>
  );
}
