// Number and text formats, the same as the previous interface.

export function fmtPrice(p: unknown): string {
  if (p === undefined || p === null || p === '' || isNaN(Number(p))) return '--';
  const n = Number(p);
  const a = Math.abs(n);
  // Tiny coins (0.0000140) need about 5 significant digits, or entry, stop and target look the same.
  const dec = a >= 100 ? 2 : a >= 10 ? 3 : a >= 0.01 ? 5 : a > 0 ? Math.min(12, Math.ceil(-Math.log10(a)) + 4) : 2;
  return n.toLocaleString('en-US', { minimumFractionDigits: dec, maximumFractionDigits: dec });
}

const sign = (v: number) => (v > 0 ? '+' : v < 0 ? '−' : '');

export function fmtPct(pct: unknown): string {
  if (pct === undefined || pct === null || isNaN(Number(pct))) return '--';
  const n = Number(pct);
  return `${sign(n)}${Math.abs(n).toFixed(2)}%`;
}

export function fmtR(r: unknown): string {
  if (r === null || r === undefined || isNaN(Number(r))) return '--';
  const v = Number(r);
  return `${sign(v)}${Math.abs(v).toFixed(2)}R`;
}

export function fmtMoney(v: unknown, currency: 'USD' | 'NGN' = 'USD', rate = 1): string {
  if (v === null || v === undefined || isNaN(Number(v))) return '--';
  const n = Number(v) * (currency === 'NGN' ? rate : 1);
  const s = Math.abs(n).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  return `${n < 0 ? '−' : ''}${currency === 'NGN' ? '₦' : '$'}${s}`;
}

export function sentence(s: unknown): string {
  const t = String(s || '').replace(/_/g, ' ').toLowerCase().trim();
  return t ? t[0].toUpperCase() + t.slice(1) : '';
}

export function timeOf(ts: number | null | undefined): string {
  return ts ? new Date(ts * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : '--';
}

export function dateTimeOf(ts: number | null | undefined): string {
  return ts
    ? new Date(ts * 1000).toLocaleString([], { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
    : '--';
}

export const INTERVAL_LABEL: Record<string, string> = { '15m': '15 min', '1h': '1 hour', '4h': '4 hour', '1d': 'daily' };
export const labelInterval = (iv: string) => INTERVAL_LABEL[iv] || iv;

export type Tone = 'success' | 'error' | 'neutral';
export const toneOf = (v: unknown): Tone => (Number(v) > 0 ? 'success' : Number(v) < 0 ? 'error' : 'neutral');
