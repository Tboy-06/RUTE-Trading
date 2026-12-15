/* eslint-disable @typescript-eslint/no-explicit-any */
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import type { ReactNode } from 'react';
import { useToast } from '@astryxdesign/core/Toast';
import { api, ApiError, errorText } from '../lib/api';
import { slideToPage } from '../lib/pageTransition';
import { loadPage } from './pages';

export const PAGES = ['setups', 'markets', 'analysis', 'lab', 'paper', 'journal', 'settings', 'guide'] as const;
export type Page = (typeof PAGES)[number];
export const PAGE_TITLES: Record<Page, string> = {
  setups: 'Setups', markets: 'Markets', analysis: 'Analysis', lab: 'Strategy lab',
  paper: 'Paper trading', journal: 'Journal', settings: 'Settings', guide: 'Guide',
};

export type TradeRequest = { symbol: string; strategy_id: string; action: string; interval: string };
export type User = { id: number; username: string; is_admin: boolean };

const SCAN_EVERY = 60;

type Rute = {
  user: User | null;
  page: Page;
  go: (p: Page) => void;
  interval: string;
  changeInterval: (iv: string) => void;
  scan: any | null;
  scanning: boolean;
  scanOffline: boolean;
  countdown: number;
  triggerScan: (force?: boolean) => Promise<void>;
  scanVersion: number;
  regime: any | null;
  headlines: any[];
  asset: string;
  openAnalysis: (symbol: string) => void;
  trade: TradeRequest | null;
  openTrade: (t: TradeRequest) => void;
  closeTrade: () => void;
  notify: (msg: string) => void;
  sound: boolean;
  setSound: (on: boolean) => void;
  reloadScanLists: () => Promise<void>;
};

const Ctx = createContext<Rute | null>(null);

export function useRute(): Rute {
  const v = useContext(Ctx);
  if (!v) throw new Error('useRute outside RuteProvider');
  return v;
}

function pageFromHash(): Page {
  const h = location.hash.slice(1);
  if (h === 'overview') return 'markets';
  return (PAGES as readonly string[]).includes(h) ? (h as Page) : 'setups';
}

function chime() {
  try {
    const W = window as any;
    const ctx = new (W.AudioContext || W.webkitAudioContext)();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = 'sine';
    osc.frequency.setValueAtTime(587.33, ctx.currentTime);
    osc.frequency.exponentialRampToValueAtTime(880, ctx.currentTime + 0.15);
    gain.gain.setValueAtTime(0.08, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.35);
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start();
    osc.stop(ctx.currentTime + 0.35);
  } catch {
    /* no audio: fine */
  }
}

export function RuteProvider({ children }: { children: ReactNode }) {
  const showToast = useToast();
  const notify = useCallback((msg: string) => showToast({ body: msg }), [showToast]);

  const [user, setUser] = useState<User | null>(null);
  const [page, setPage] = useState<Page>(pageFromHash);
  const [interval, setIntervalState] = useState('1h');
  const [scan, setScan] = useState<any | null>(null);
  const [scanVersion, setScanVersion] = useState(0);
  const [scanning, setScanning] = useState(false);
  const [scanOffline, setScanOffline] = useState(false);
  const [countdown, setCountdown] = useState(SCAN_EVERY);
  const [regime, setRegime] = useState<any | null>(null);
  const [headlines, setHeadlines] = useState<any[]>([]);
  const [asset, setAsset] = useState('BTC-USD');
  const [trade, setTrade] = useState<TradeRequest | null>(null);
  const [sound, setSoundState] = useState(() => localStorage.getItem('rute.sound') !== 'off');

  // Refs so timers always see the latest values.
  const intervalRef = useRef(interval);
  const scanningRef = useRef(false);
  const offlineRef = useRef(false);
  const nextScanAt = useRef(Date.now() + SCAN_EVERY * 1000);   // by the clock: browsers slow timers in background tabs
  const soundRef = useRef(sound);
  const countRef = useRef(0);

  const scanIn = (sec: number) => {
    nextScanAt.current = Date.now() + sec * 1000;
    setCountdown(sec);
  };

  const triggerScan = useCallback(async (force = false) => {
    if (scanningRef.current && !force) return;
    scanningRef.current = true;
    setScanning(true);
    const iv = intervalRef.current;
    try {
      const data = await api(force ? `/api/scan/force?interval=${iv}` : `/api/scan?interval=${iv}`);
      if (iv !== intervalRef.current) return;          // the candle size changed while this was loading
      const n = (data.top_setups || []).length;
      if (soundRef.current && countRef.current > 0 && n > countRef.current) chime();
      countRef.current = n;
      setScan(data);
      setScanVersion((v) => v + 1);
      offlineRef.current = false;
      setScanOffline(false);
      scanIn(data.pending ? 5 : SCAN_EVERY);            // a queued scan is checked again soon
    } catch (e) {
      if (e instanceof ApiError && e.offline) {
        if (!offlineRef.current) notify(e.message);       // once, not every minute
        offlineRef.current = true;
        setScanOffline(true);
        scanIn(15);
      } else {
        notify(errorText(e) || 'Scan failed');
        scanIn(SCAN_EVERY);
      }
    } finally {
      scanningRef.current = false;
      setScanning(false);
    }
  }, [notify]);

  const reloadScanLists = useCallback(async () => {
    try {
      const data = await api(`/api/scan?interval=${intervalRef.current}`);
      setScan(data);
      setScanVersion((v) => v + 1);
    } catch {
      /* the next scan updates it */
    }
  }, []);

  const changeInterval = useCallback((iv: string) => {
    intervalRef.current = iv;
    setIntervalState(iv);
    notify(`Scanning on ${{ '15m': '15 min', '1h': '1 hour', '4h': '4 hour', '1d': 'daily' }[iv] || iv} candles`);
    void triggerScan(true);
  }, [notify, triggerScan]);

  // Changing page: load its file first, then slide to it from the side you moved towards
  // (further down the side menu is forward). A later click wins over one still loading.
  const shownPage = useRef(page);
  const wantedPage = useRef(page);
  const showPage = useCallback((p: Page) => {
    wantedPage.current = p;
    const run = () => {
      if (wantedPage.current !== p || shownPage.current === p) return;
      const direction = Math.sign(PAGES.indexOf(p) - PAGES.indexOf(shownPage.current));
      shownPage.current = p;
      slideToPage(() => setPage(p), direction);
    };
    loadPage(p).then(run, run);
  }, []);

  const go = useCallback((p: Page) => {
    if (location.hash !== `#${p}`) history.pushState(null, '', `#${p}`);
    showPage(p);
  }, [showPage]);

  const openAnalysis = useCallback((symbol: string) => {
    setAsset(symbol);
    go('analysis');
  }, [go]);

  const setSound = useCallback((on: boolean) => {
    soundRef.current = on;
    setSoundState(on);
    localStorage.setItem('rute.sound', on ? 'on' : 'off');
    notify(on ? 'Sound on for new setups' : 'Sound off');
    if (on) chime();
  }, [notify]);

  // Page from the address bar.
  useEffect(() => {
    const onHash = () => showPage(pageFromHash());
    window.addEventListener('hashchange', onHash);
    window.addEventListener('popstate', onHash);
    // The other pages' files, once this one has settled, so moving to them is instant.
    const preload = window.setTimeout(() => PAGES.forEach((p) => void loadPage(p).catch(() => undefined)), 3000);
    return () => {
      window.removeEventListener('hashchange', onHash);
      window.removeEventListener('popstate', onHash);
      window.clearTimeout(preload);
    };
  }, [showPage]);

  useEffect(() => {
    document.title = `${PAGE_TITLES[page]} · RUTE`;
  }, [page]);

  // Who is signed in.
  useEffect(() => {
    api('/api/auth/status').then((st) => {
      if (!st?.logged_in) location.href = '/login.html';
      else setUser(st.user);
    }).catch(() => undefined);
  }, []);

  // Scans: first one now, then by the clock; when the tab comes back and a scan is due, at once.
  useEffect(() => {
    void triggerScan();
    scanIn(SCAN_EVERY);
    const tick = () => {
      if (scanningRef.current) return;
      const left = Math.max(0, Math.ceil((nextScanAt.current - Date.now()) / 1000));
      setCountdown(left);
      if (left <= 0) {
        scanIn(SCAN_EVERY);
        void triggerScan(false);
      }
    };
    const id = window.setInterval(tick, 1000);
    const onVis = () => { if (!document.hidden) tick(); };
    document.addEventListener('visibilitychange', onVis);
    return () => {
      window.clearInterval(id);
      document.removeEventListener('visibilitychange', onVis);
    };
  }, [triggerScan]);

  // Headlines and the VIX, every minute.
  useEffect(() => {
    const load = () => api('/api/macro-news').then((n) => {
      setRegime(n.regime || null);
      setHeadlines((n.headlines || []).filter((h: any) => h && h.title && h.link).slice(0, 6));
    }).catch(() => undefined);
    void load();
    const id = window.setInterval(load, 60000);
    return () => window.clearInterval(id);
  }, []);

  const value = useMemo<Rute>(() => ({
    user, page, go, interval, changeInterval, scan, scanning, scanOffline, countdown, triggerScan, scanVersion,
    regime, headlines, asset, openAnalysis, trade, openTrade: setTrade, closeTrade: () => setTrade(null),
    notify, sound, setSound, reloadScanLists,
  }), [user, page, go, interval, changeInterval, scan, scanning, scanOffline, countdown, triggerScan, scanVersion,
    regime, headlines, asset, openAnalysis, trade, notify, sound, setSound, reloadScanLists]);

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
