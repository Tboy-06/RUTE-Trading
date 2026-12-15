// The light behind the glass (the theme paints it from --rute-amb).
//
// It follows the latest verdict: the market's mood from the VIX, or, while a trade is being
// checked, that check. The colour is registered as a <color>, so the browser fades it from one
// mood to the next; with Reduce Motion it changes at once.
import { reducedMotion } from './motion';

export type Tone = 'calm' | 'normal' | 'caution' | 'pass' | 'warn' | 'block';

const COLOURS: Record<Tone, string> = {
  calm: '#2F9D74',     // VIX low: green
  normal: '#3B6FB0',   // VIX normal: harbour blue
  caution: '#B8862B',  // VIX high: amber
  pass: '#2F9D74',     // every check passed
  warn: '#B8862B',     // warnings to read
  block: '#C0443E',    // the trade is blocked
};

const layers: { market: Tone; trade: Tone | null } = { market: 'normal', trade: null };
let registered = false;

function paint() {
  const root = document.documentElement;
  if (!registered) {
    registered = true;
    try {
      CSS.registerProperty({ name: '--rute-amb', syntax: '<color>', inherits: true, initialValue: COLOURS.normal });
    } catch {
      /* registered already, or not supported: the colour then changes without a fade */
    }
  }
  root.style.transition = reducedMotion() ? '' : '--rute-amb 1.2s cubic-bezier(0.2, 0.8, 0.2, 1)';
  root.style.setProperty('--rute-amb', COLOURS[layers.trade ?? layers.market]);
}

/** The market's mood, from the VIX band RUTE reports (LOW, MODERATE, HIGH). */
export function setMarketMood(volatility: string | null | undefined) {
  layers.market = volatility === 'LOW' ? 'calm' : volatility === 'HIGH' ? 'caution' : 'normal';
  paint();
}

/** The verdict of the trade being checked; null when the trade box closes. */
export function setTradeVerdict(tone: 'pass' | 'warn' | 'block' | null) {
  layers.trade = tone;
  paint();
}
