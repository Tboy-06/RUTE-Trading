import { lazy, Suspense } from 'react';
import type React from 'react';
import { AppShell } from '@astryxdesign/core/AppShell';
import { SideNav, SideNavHeading, SideNavItem, SideNavSection } from '@astryxdesign/core/SideNav';
import { TopNav } from '@astryxdesign/core/TopNav';
import { HStack } from '@astryxdesign/core/HStack';
import { VStack } from '@astryxdesign/core/VStack';
import { Text } from '@astryxdesign/core/Text';
import { Button } from '@astryxdesign/core/Button';
import { IconButton } from '@astryxdesign/core/IconButton';
import { Icon } from '@astryxdesign/core/Icon';
import { Selector } from '@astryxdesign/core/Selector';
import { StatusDot } from '@astryxdesign/core/StatusDot';
import { Spinner } from '@astryxdesign/core/Spinner';
import { useMediaQuery } from '@astryxdesign/core/hooks';
import {
  ArrowPathIcon, ArrowRightStartOnRectangleIcon, BanknotesIcon, BeakerIcon, BookOpenIcon, ChartBarSquareIcon,
  Cog6ToothIcon, PresentationChartLineIcon, QuestionMarkCircleIcon, QueueListIcon, SpeakerWaveIcon,
  SpeakerXMarkIcon,
} from '@heroicons/react/24/outline';
import { useRute } from './app/rute';
import type { Page } from './app/rute';
import { labelInterval, sentence, timeOf } from './lib/format';
import { post } from './lib/api';
import { TradeDialog } from './components/TradeDialog';
import { Toned } from './components/bits';
import { QuickFind } from './components/QuickFind';

// After an update the old page files are gone: a page left open reloads once to get the new ones.
// eslint-disable-next-line @typescript-eslint/no-explicit-any
function page<T extends React.ComponentType<any>>(load: () => Promise<{ default: T }>) {
  return lazy(() => load().catch((e) => {
    if (sessionStorage.getItem('rute.reloadedForUpdate') !== '1') {
      sessionStorage.setItem('rute.reloadedForUpdate', '1');
      location.reload();
      return new Promise<{ default: T }>(() => undefined);
    }
    throw e;
  }).then((m) => { sessionStorage.removeItem('rute.reloadedForUpdate'); return m; }));
}

const Setups = page(() => import('./pages/Setups'));
const Markets = page(() => import('./pages/Markets'));
const Analysis = page(() => import('./pages/Analysis'));
const Lab = page(() => import('./pages/Lab'));
const Paper = page(() => import('./pages/Paper'));
const Journal = page(() => import('./pages/Journal'));
const Settings = page(() => import('./pages/Settings'));
const Guide = page(() => import('./pages/Guide'));

const NAV: { page: Page; label: string; icon: typeof QueueListIcon }[][] = [
  [
    { page: 'setups', label: 'Setups', icon: QueueListIcon },
    { page: 'markets', label: 'Markets', icon: ChartBarSquareIcon },
    { page: 'analysis', label: 'Analysis', icon: PresentationChartLineIcon },
    { page: 'lab', label: 'Strategy lab', icon: BeakerIcon },
  ],
  [
    { page: 'paper', label: 'Paper trading', icon: BanknotesIcon },
    { page: 'journal', label: 'Journal', icon: BookOpenIcon },
  ],
  [
    { page: 'settings', label: 'Settings', icon: Cog6ToothIcon },
    { page: 'guide', label: 'Guide', icon: QuestionMarkCircleIcon },
  ],
];
const SECTION_TITLES = ['Scan', 'Practice', 'You'];

const CANDLES = [
  { value: '15m', label: '15 min candles' },
  { value: '1h', label: '1 hour candles' },
  { value: '4h', label: '4 hour candles' },
  { value: '1d', label: 'Daily candles' },
];

function ScanStatus() {
  const { scan, scanning, scanOffline, countdown } = useRute();
  if (scanning) {
    return (
      <HStack gap={2} vAlign="center">
        <Spinner size="sm" aria-label="Scanning" />
        <Text type="supporting" color="secondary">Scanning</Text>
      </HStack>
    );
  }
  if (scanOffline) {
    return (
      <HStack gap={2} vAlign="center">
        <StatusDot variant="error" label="Offline" />
        <Toned tone="error" type="supporting">
          Can't reach RUTE{scan?.timestamp ? `, showing results from ${timeOf(scan.timestamp)}` : ''}. Trying again in {countdown}s
        </Toned>
      </HStack>
    );
  }
  if (!scan) return <Text type="supporting" color="secondary">Waiting for the first scan</Text>;
  if (scan.pending) {
    return <Text type="supporting" color="secondary">Queued: {labelInterval(scan.interval)} scan starts when the current one ends</Text>;
  }
  return (
    <Text type="supporting" color="secondary" hasTabularNumbers>
      Scanned at {timeOf(scan.timestamp)}, next in {countdown}s
    </Text>
  );
}

function Vix() {
  const { regime } = useRute();
  const vix = regime?.vix;
  if (vix === null || vix === undefined) return <Text type="supporting" color="secondary">VIX --</Text>;
  const vol = sentence(regime.volatility_index).toLowerCase();
  const mood = ({ RISK_OFF: 'risk off', RISK_ON: 'risk on' } as Record<string, string>)[regime.risk_sentiment] || '';
  return (
    <Text type="supporting" color="secondary" hasTabularNumbers>
      VIX {Number(vix).toFixed(1)}{vol ? `, ${vol} volatility` : ''}{mood ? `, ${mood}` : ''}
    </Text>
  );
}

function CurrentPage() {
  const { page } = useRute();
  switch (page) {
    case 'markets': return <Markets />;
    case 'analysis': return <Analysis />;
    case 'lab': return <Lab />;
    case 'paper': return <Paper />;
    case 'journal': return <Journal />;
    case 'settings': return <Settings />;
    case 'guide': return <Guide />;
    default: return <Setups />;
  }
}

export default function App() {
  const { page, go, user, interval, changeInterval, triggerScan, scanning, sound, setSound } = useRute();
  // Phones: the scan button shrinks to its icon so the top bar fits (768px is Astryx's md breakpoint).
  const isPhone = useMediaQuery('(max-width: 767px)');

  const logout = async () => {
    try { await post('/api/auth/logout'); } finally { location.href = '/login.html'; }
  };

  const sideNav = (
    <SideNav
      header={<SideNavHeading heading="RUTE" subheading="Scanner" headingHref="#setups" />}
      footer={
        <VStack gap={2} padding={2}>
          <HStack gap={2} hAlign="between" vAlign="center">
            <Text type="supporting" color="secondary" maxLines={1}>
              {user ? `${user.username}${user.is_admin ? ', admin' : ''}` : 'Signed in'}
            </Text>
            <IconButton label="Log out" tooltip="Log out" variant="ghost" size="sm"
              icon={<Icon icon={ArrowRightStartOnRectangleIcon} />} onClick={logout} />
          </HStack>
          <Text type="supporting" color="secondary">Paper trading only. Not financial advice.</Text>
        </VStack>
      }>
      {NAV.map((items, i) => (
        <SideNavSection key={SECTION_TITLES[i]} title={SECTION_TITLES[i]}>
          {items.map((it) => (
            <SideNavItem key={it.page} label={it.label} icon={it.icon} isSelected={page === it.page}
              href={`#${it.page}`} onClick={(e) => { e.preventDefault(); go(it.page); }} />
          ))}
        </SideNavSection>
      ))}
    </SideNav>
  );

  const topNav = (
    <TopNav
      label="Market context"
      startContent={
        <HStack gap={4} vAlign="center" wrap="wrap">
          <Vix />
          <ScanStatus />
        </HStack>
      }
      endContent={
        <HStack gap={2} vAlign="center">
          <QuickFind pages={NAV.flat()} />
          <Selector label="Candle size" isLabelHidden size="sm" options={CANDLES} value={interval}
            onChange={(v) => v && changeInterval(v)} />
          <IconButton label={sound ? 'Sound on for new setups' : 'Sound off'} tooltip={sound ? 'Sound on for new setups' : 'Sound off'}
            variant="ghost" size="sm" icon={<Icon icon={sound ? SpeakerWaveIcon : SpeakerXMarkIcon} />}
            onClick={() => setSound(!sound)} />
          <Button label="Scan now" size="sm" icon={<Icon icon={ArrowPathIcon} />} isLoading={scanning} isIconOnly={isPhone}
            tooltip={isPhone ? 'Scan now' : undefined} onClick={() => void triggerScan(true)} />
        </HStack>
      }
    />
  );

  return (
    <AppShell topNav={topNav} sideNav={sideNav} contentPadding={6}>
      <Suspense fallback={<Spinner size="lg" aria-label="Loading page" />}>
        <CurrentPage />
      </Suspense>
      <TradeDialog />
    </AppShell>
  );
}
