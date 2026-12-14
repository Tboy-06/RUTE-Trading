/* eslint-disable @typescript-eslint/no-explicit-any */
import { useCallback, useEffect, useState } from 'react';
import { VStack } from '@astryxdesign/core/VStack';
import { HStack } from '@astryxdesign/core/HStack';
import { Grid, GridSpan } from '@astryxdesign/core/Grid';
import { Card } from '@astryxdesign/core/Card';
import { Heading } from '@astryxdesign/core/Heading';
import { Text } from '@astryxdesign/core/Text';
import { Link } from '@astryxdesign/core/Link';
import { Button } from '@astryxdesign/core/Button';
import { IconButton } from '@astryxdesign/core/IconButton';
import { Icon } from '@astryxdesign/core/Icon';
import { StatusDot } from '@astryxdesign/core/StatusDot';
import { List, ListItem } from '@astryxdesign/core/List';
import { EmptyState } from '@astryxdesign/core/EmptyState';
import { Collapsible } from '@astryxdesign/core/Collapsible';
import { MetadataList, MetadataListItem } from '@astryxdesign/core/MetadataList';
import { Token } from '@astryxdesign/core/Token';
import {
  CheckCircleIcon, ExclamationTriangleIcon, EyeSlashIcon, PresentationChartLineIcon, StarIcon,
} from '@heroicons/react/24/outline';
import { StarIcon as StarSolid } from '@heroicons/react/24/solid';
import { useRute } from '../app/rute';
import { api, errorText, post } from '../lib/api';
import { fmtPrice, labelInterval } from '../lib/format';
import { GRADE, gradeOf, PageHead, Panel, RValue, Side, Stat } from '../components/bits';

type Lists = { watchlist: string[]; blacklist: string[] };

function copyText(s: any): string {
  return [
    `RUTE setup: ${s.name} (${s.symbol}) ${s.action === 'BUY' ? 'buy' : 'sell'}`,
    `Strategy: ${s.strategy}`,
    `Candles: ${labelInterval(s.interval || '1h')}`,
    `Entry ${fmtPrice(s.entry)}`,
    `Stop ${fmtPrice(s.sl)}`,
    `Target ${fmtPrice(s.tp1)}${s.tp2 ? `, second target ${fmtPrice(s.tp2)}` : ''}`,
    `Reward to risk 1:${s.rr}`,
    `RUTE grade: ${GRADE[gradeOf(s)].label}`,
    ...((s.grade && s.grade.why) || []).map((t: string) => `+ ${t}`),
    ...((s.grade && s.grade.risks) || []).map((t: string) => `- ${t}`),
    'Practice idea, not financial advice',
  ].join('\n');
}

function Reasons({ s }: { s: any }) {
  const why: string[] = s.grade?.why || [];
  const risks: string[] = s.grade?.risks || [];
  if (!why.length && !risks.length) return null;
  return (
    <List density="compact" edge="flush">
      {why.map((t) => (
        <ListItem key={`w-${t}`} align="first-line" label={<Text type="supporting">{t}</Text>}
          startContent={<Icon icon={CheckCircleIcon} size="sm" color="success" label="Why it could work" />} />
      ))}
      {risks.map((t) => (
        <ListItem key={`r-${t}`} align="first-line" label={<Text type="supporting">{t}</Text>}
          startContent={<Icon icon={ExclamationTriangleIcon} size="sm" color="warning" label="Risk" />} />
      ))}
    </List>
  );
}

function SetupCard({ s, onList }: { s: any; onList: (list: 'watchlist' | 'blacklist', sym: string, on: boolean) => void }) {
  const { openAnalysis, openTrade, notify, interval } = useRute();
  const lvl = gradeOf(s);
  const tags = [s.type, labelInterval(s.interval || interval) + ' candles', s.tuned ? 'tuned settings' : ''].filter(Boolean).join(' · ');
  const copy = () => navigator.clipboard.writeText(copyText(s)).then(
    () => notify(`Copied the ${s.name} setup`),
    () => notify('Copy failed. Your browser blocked the clipboard'));
  return (
    <Card>
      <VStack gap={3}>
        <HStack gap={2} hAlign="between" vAlign="start">
          <VStack gap={1}>
            <HStack gap={2} vAlign="center">
              <StatusDot variant={GRADE[lvl].dot} label={GRADE[lvl].label} />
              <Text type="supporting" weight="medium">{GRADE[lvl].label}</Text>
            </HStack>
            <Heading level={3} accessibilityLevel={3} maxLines={1}>{s.name}</Heading>
            <Text type="supporting" color="secondary">{s.symbol} · {tags}</Text>
          </VStack>
          <HStack gap={1}>
            <IconButton size="sm" variant="ghost" label={s.starred ? `Unstar ${s.name}` : `Star ${s.name}`}
              tooltip={s.starred ? 'Starred: shown first' : 'Star: show first'}
              icon={<Icon icon={s.starred ? StarSolid : StarIcon} color={s.starred ? 'warning' : undefined} />}
              onClick={() => onList('watchlist', s.symbol, !s.starred)} />
            <IconButton size="sm" variant="ghost" label={`Hide ${s.name}`} tooltip="Hide this market"
              icon={<Icon icon={EyeSlashIcon} />} onClick={() => onList('blacklist', s.symbol, true)} />
          </HStack>
        </HStack>
        <HStack gap={2} hAlign="between" vAlign="center">
          <HStack gap={1} vAlign="center">
            <Side action={s.action} />
            <Text color="secondary" maxLines={1}>· {s.strategy}</Text>
          </HStack>
          <Text type="supporting" color="secondary" hasTabularNumbers>now {fmtPrice(s.price)}</Text>
        </HStack>
        <MetadataList columns={3}>
          <MetadataListItem label="Entry"><Text hasTabularNumbers>{fmtPrice(s.entry)}</Text></MetadataListItem>
          <MetadataListItem label="Stop"><Text hasTabularNumbers>{fmtPrice(s.sl)}</Text></MetadataListItem>
          <MetadataListItem label="Target"><Text hasTabularNumbers>{fmtPrice(s.tp1)}</Text></MetadataListItem>
          <MetadataListItem label="Win rate"><Text hasTabularNumbers>{s.win_rate}%</Text></MetadataListItem>
          <MetadataListItem label="Profit factor"><Text hasTabularNumbers>{s.profit_factor}</Text></MetadataListItem>
          <MetadataListItem label="Avg result"><RValue r={s.avg_r} /></MetadataListItem>
        </MetadataList>
        <Reasons s={s} />
        <HStack gap={2} wrap="wrap">
          <Button label="Practice trade" variant={lvl === 'avoid' ? 'secondary' : 'primary'}
            onClick={() => openTrade({ symbol: s.symbol, strategy_id: s.strategy_id || '', action: s.action, interval: s.interval || interval })} />
          <Button label="Chart" icon={<Icon icon={PresentationChartLineIcon} />} onClick={() => openAnalysis(s.symbol)} />
          <IconButton label={`Copy the ${s.name} setup`} tooltip="Copy the setup as text" icon={<Icon icon="copy" />} onClick={copy} />
        </HStack>
      </VStack>
    </Card>
  );
}

function GroupHead({ title, count, text }: { title: string; count: number; text: string }) {
  return (
    <VStack gap={1}>
      <Heading level={2}>{title} <Text color="secondary" hasTabularNumbers>{count}</Text></Heading>
      <Text type="supporting" color="secondary">{text}</Text>
    </VStack>
  );
}

const CARD_GRID = { minWidth: 320, repeat: 'fill' as const };

export default function Setups() {
  const { scan, regime, headlines, go, notify, reloadScanLists } = useRute();
  const [lists, setLists] = useState<Lists>({ watchlist: [], blacklist: [] });

  useEffect(() => { api('/api/lists').then(setLists).catch(() => undefined); }, []);

  const changeList = useCallback(async (list: 'watchlist' | 'blacklist', symbol: string, on: boolean) => {
    try {
      setLists(await post<Lists>('/api/lists', { list, symbol, on }));
      notify(list === 'blacklist' ? (on ? `${symbol} hidden` : `${symbol} shown again`) : (on ? `${symbol} starred` : `${symbol} unstarred`));
      await reloadScanLists();
    } catch (e) {
      notify(errorText(e));
    }
  }, [notify, reloadScanLists]);

  const setups: any[] = scan?.top_setups || [];
  const groups = { best: [] as any[], riskier: [] as any[], avoid: [] as any[] };
  setups.forEach((s) => groups[gradeOf(s)].push(s));
  const scanned = scan?.total_assets_scanned || 0;
  const total = scan?.total_catalog_size || scanned;
  const vix = regime?.vix;

  let body;
  if (!scan) {
    body = <Card><EmptyState title="Scanning markets" description="The first scan of the day can take a minute." /></Card>;
  } else if (scan.pending) {
    body = <Card><EmptyState title={`Scanning ${labelInterval(scan.interval)} candles`}
      description="Another scan is still running. This one starts as soon as it ends, usually within a minute or two. The page updates by itself." /></Card>;
  } else if (!setups.length) {
    body = <Card><EmptyState title="No setups right now"
      description="A setup is listed when a strategy signals on a market where it has a backtest record. Closed markets and hidden markets are left out. The next scan runs automatically." /></Card>;
  } else {
    body = (
      <VStack gap={6}>
        <VStack gap={3}>
          <GroupHead title="Best picks" count={groups.best.length}
            text="Made money after costs over enough past trades, with the bigger trends behind them. Practise these first." />
          {groups.best.length
            ? <Grid columns={CARD_GRID} gap={4}>{groups.best.map((s) => <SetupCard key={`${s.symbol}-${s.strategy_id}`} s={s} onList={changeList} />)}</Grid>
            : <Card><EmptyState isCompact title="No best pick right now"
                description="None of the current setups passes every check. That is common: most strategies lose money after costs. Wait for the next scan, or practise a riskier option at a small risk to learn how it behaves." /></Card>}
        </VStack>
        {groups.riskier.length ? (
          <VStack gap={3}>
            <GroupHead title="Riskier options" count={groups.riskier.length}
              text="Made money in the backtest but miss one check. Read the risks on each card first." />
            <Grid columns={CARD_GRID} gap={4}>{groups.riskier.map((s) => <SetupCard key={`${s.symbol}-${s.strategy_id}`} s={s} onList={changeList} />)}</Grid>
          </VStack>
        ) : null}
        {groups.avoid.length ? (
          <Collapsible defaultIsOpen={false} trigger={
            <GroupHead title="Not recommended" count={groups.avoid.length}
              text="Too few past trades, or they lost money after costs. Open to study them." />}>
            <Grid columns={CARD_GRID} gap={4}>{groups.avoid.map((s) => <SetupCard key={`${s.symbol}-${s.strategy_id}`} s={s} onList={changeList} />)}</Grid>
          </Collapsible>
        ) : null}
      </VStack>
    );
  }

  const chip = (sym: string, list: 'watchlist' | 'blacklist') => (
    <Token key={`${list}-${sym}`} label={sym} onRemove={() => changeList(list, sym, false)}
      description={`${list === "blacklist" ? "Hidden" : "Starred"}: remove to ${list === "blacklist" ? "show it again" : "unstar it"}`} />
  );

  return (
    <VStack gap={6}>
      <PageHead title="Setups">
        Best picks first, then riskier options. Each card says why, and what can go wrong. A strategy counts as proven
        after {scan?.min_backtest_trades || 20} backtest trades; closed markets are left out.{' '}
        <Link href="#guide" onClick={(e) => { e.preventDefault(); go('guide'); }}>How to practise a trade</Link>
      </PageHead>

      <Grid columns={{ minWidth: 220, max: 3, repeat: 'fit' }} gap={4}>
        <Stat label="Best picks now" value={scan && !scan.pending ? groups.best.length : '--'}
          note={scan && !scan.pending ? `${groups.riskier.length} riskier, ${groups.avoid.length} not recommended${scan.hidden_count ? `, ${scan.hidden_count} hidden` : ''}` : 'First scan running'} />
        <Stat label="Markets scanned" value={scan ? scanned : '--'}
          note={total > scanned ? `of ${total} in the catalog` : 'Forex, crypto and stocks'} />
        <Stat label="VIX" value={vix === null || vix === undefined ? '--' : Number(vix).toFixed(2)}
          note={regime?.volatility_index ? `${String(regime.volatility_index).toLowerCase()} volatility` : 'Stock market volatility'} />
      </Grid>

      <Grid columns={{ minWidth: 240, max: 4 }} gap={6}>
        <GridSpan columns={3}>{body}</GridSpan>
        <GridSpan columns={1}>
          <VStack gap={4}>
            <Panel title="Your lists">
              {!lists.watchlist.length && !lists.blacklist.length ? (
                <Text type="supporting" color="secondary">Star a setup to keep it at the top. Hide a market to stop seeing and trading it.</Text>
              ) : (
                <VStack gap={3}>
                  {lists.watchlist.length ? (
                    <VStack gap={2}>
                      <Text type="supporting" color="secondary">Starred, shown first</Text>
                      <HStack gap={1} wrap="wrap">{lists.watchlist.map((s) => chip(s, 'watchlist'))}</HStack>
                    </VStack>
                  ) : null}
                  {lists.blacklist.length ? (
                    <VStack gap={2}>
                      <Text type="supporting" color="secondary">Hidden, not shown or traded</Text>
                      <HStack gap={1} wrap="wrap">{lists.blacklist.map((s) => chip(s, 'blacklist'))}</HStack>
                    </VStack>
                  ) : null}
                </VStack>
              )}
            </Panel>
            <Panel title="Headlines">
              {headlines.length ? (
                <List density="compact" edge="flush" hasDividers>
                  {headlines.map((h) => (
                    <ListItem key={h.link} label={<Link href={/^https?:\/\//i.test(h.link) ? h.link : undefined} isExternalLink>{h.title}</Link>}
                      description={h.time || undefined} />
                  ))}
                </List>
              ) : <Text type="supporting" color="secondary">No headlines right now</Text>}
            </Panel>
          </VStack>
        </GridSpan>
      </Grid>
    </VStack>
  );
}
