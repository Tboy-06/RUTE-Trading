// Ctrl+K quick find (the shadcn "command" idea, built with Astryx CommandPalette): jump to any
// page, open any market's analysis, or run a common action without leaving the keyboard.
import { useEffect, useMemo, useState } from 'react';
import { CommandPalette } from '@astryxdesign/core/CommandPalette';
import type { SearchableItem, SearchSource } from '@astryxdesign/core/Typeahead';
import { HStack } from '@astryxdesign/core/HStack';
import { Text } from '@astryxdesign/core/Text';
import { Icon } from '@astryxdesign/core/Icon';
import { IconButton } from '@astryxdesign/core/IconButton';
import { ArrowPathIcon, MagnifyingGlassIcon, ClockIcon } from '@heroicons/react/24/outline';
import { useRute } from '../app/rute';
import type { Page } from '../app/rute';
import { fmtPct, fmtPrice, labelInterval, toneOf } from '../lib/format';
import { Toned } from './bits';

export type NavPage = { page: Page; label: string; icon: typeof ArrowPathIcon };
type Aux = { group: string; icon?: typeof ArrowPathIcon; hint?: string; change?: number; run: () => void; words: string };
type Item = SearchableItem<Aux>;

const INTERVALS = ['15m', '1h', '4h', '1d'];

export function QuickFind({ pages }: { pages: NavPage[] }) {
  const [isOpen, setOpen] = useState(false);
  const { scan, go, openAnalysis, triggerScan, interval, changeInterval } = useRute();

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && !e.altKey && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setOpen((o) => !o);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  const items = useMemo<Item[]>(() => {
    const out: Item[] = pages.map((p) => ({
      id: `page:${p.page}`, label: p.label,
      auxiliaryData: { group: 'Pages', icon: p.icon, run: () => go(p.page), words: `${p.label} ${p.page}`.toLowerCase() },
    }));
    out.push({
      id: 'act:scan', label: 'Scan now',
      auxiliaryData: { group: 'Actions', icon: ArrowPathIcon, run: () => void triggerScan(true), words: 'scan now refresh' },
    });
    for (const iv of INTERVALS) {
      if (iv === interval) continue;
      const name = labelInterval(iv);
      out.push({
        id: `iv:${iv}`, label: `Switch to ${name} candles`,
        auxiliaryData: { group: 'Actions', icon: ClockIcon, run: () => changeInterval(iv), words: `switch candles interval timeframe ${iv} ${name}`.toLowerCase() },
      });
    }
    for (const r of (scan?.all_results || []) as any[]) {
      if (!r?.symbol) continue;
      out.push({
        id: `mkt:${r.symbol}`, label: r.name ? `${r.name}, ${r.symbol}` : r.symbol,
        auxiliaryData: {
          group: 'Markets', hint: fmtPrice(r.current_price), change: Number(r.change_pct),
          run: () => openAnalysis(r.symbol), words: `${r.symbol} ${r.name || ''} ${r.type || ''}`.toLowerCase(),
        },
      });
    }
    return out;
  }, [pages, scan, interval, go, openAnalysis, triggerScan, changeInterval]);

  const source = useMemo<SearchSource<Item>>(() => ({
    bootstrap: () => items.filter((i) => i.auxiliaryData?.group !== 'Markets'),
    search: (query) => {
      const terms = query.toLowerCase().split(/\s+/).filter(Boolean);
      if (!terms.length) return items.filter((i) => i.auxiliaryData?.group !== 'Markets');
      return items.filter((i) => terms.every((t) => i.auxiliaryData!.words.includes(t) || i.label.toLowerCase().includes(t))).slice(0, 40);
    },
  }), [items]);

  const run = (id: string) => {
    const hit = items.find((i) => i.id === id);
    setOpen(false);
    hit?.auxiliaryData?.run();
  };

  return (
    <>
      <IconButton label="Find a market or page (Ctrl K)" tooltip="Find a market or page (Ctrl K)" variant="ghost" size="sm"
        icon={<Icon icon={MagnifyingGlassIcon} />} onClick={() => setOpen(true)} />
      <CommandPalette<Item> isOpen={isOpen} onOpenChange={setOpen} searchSource={source} label="Find a market or page"
        emptySearchText="No market or page matches that" onValueChange={run}
        renderItem={(item) => {
          const a = item.auxiliaryData!;
          return (
            <HStack gap={3} vAlign="center" hAlign="between" width="100%">
              <HStack gap={2} vAlign="center">
                {a.icon ? <Icon icon={a.icon} size="sm" color="secondary" /> : null}
                <Text maxLines={1}>{item.label}</Text>
              </HStack>
              {a.hint ? (
                <HStack gap={2} vAlign="center">
                  <Text type="supporting" color="secondary" hasTabularNumbers>{a.hint}</Text>
                  <Toned tone={toneOf(a.change)} type="supporting" tabular>{fmtPct(a.change)}</Toned>
                </HStack>
              ) : null}
            </HStack>
          );
        }} />
    </>
  );
}
