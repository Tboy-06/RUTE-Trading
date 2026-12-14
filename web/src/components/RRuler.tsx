// The R ruler: the stop distance is 1R, and the targets are drawn on the same scale, so a
// setup's risk and reward can be compared at a glance. The marker shows where the price is now.
// Colours come from the theme through useTheme, because SVG attributes cannot read CSS variables.
import { useTheme } from '@astryxdesign/core/theme';
import { fmtPrice } from '../lib/format';

type Props = {
  action: string;
  entry: number;
  sl: number;
  tp1: number;
  tp2?: number | null;
  price?: number | null;
  size?: 'sm' | 'lg';
};

const fmt = (r: number) => `${Number(r.toFixed(1))}R`;

export function RRuler({ action, entry, sl, tp1, tp2, price, size = 'sm' }: Props) {
  const { token } = useTheme();
  const risk = Math.abs(entry - sl);
  if (!(risk > 0) || !isFinite(entry)) return null;
  const buy = action === 'BUY';
  const r1 = Math.abs(tp1 - entry) / risk;
  const r2 = tp2 ? Math.abs(tp2 - entry) / risk : null;
  const top = Math.max(r2 ?? r1, r1) + 0.15;
  const lo = -1.15;
  const pct = (r: number) => ((Math.min(top, Math.max(lo, r)) - lo) / (top - lo)) * 100;
  const x = (r: number) => `${pct(r)}%`;
  const span = (a: number, b: number) => `${Math.max(0, pct(b) - pct(a))}%`;
  const nowR = price ? ((price - entry) / risk) * (buy ? 1 : -1) : null;

  const lg = size === 'lg';
  const H = lg ? 64 : 48;
  const barY = lg ? 18 : 14;
  const barH = lg ? 12 : 8;
  const labelY = barY + barH + (lg ? 20 : 16);
  const fs = lg ? 13 : 11;

  const c = {
    loss: token('--color-error'),
    lossFill: token('--color-error-muted'),
    gain: token('--color-success'),
    gainFill: token('--color-success-muted'),
    track: token('--color-border'),
    text: token('--color-text-secondary'),
    strong: token('--color-text-primary'),
    now: token('--color-accent'),
  };

  const label =
    `Risk 1R to the stop at ${fmtPrice(sl)}, first target ${fmt(r1)} at ${fmtPrice(tp1)}` +
    (r2 && tp2 ? `, second target ${fmt(r2)} at ${fmtPrice(tp2)}` : '') +
    (nowR !== null ? `. Price now ${nowR >= 0 ? `${fmt(nowR)} in the trade's favour` : `${fmt(-nowR)} against the trade`}` : '');

  const tick = (r: number, color: string, h = barH + 8) => (
    <rect x={x(r)} y={barY - 4} width={2} height={h} fill={color} transform="translate(-1 0)" />
  );

  return (
    <svg width="100%" height={H} role="img" aria-label={label} overflow="visible">
      <rect x="0" y={barY} width="100%" height={barH} rx={barH / 2} fill={c.track} />
      <rect x={x(-1)} y={barY} width={span(-1, 0)} height={barH} fill={c.lossFill} />
      <rect x={x(0)} y={barY} width={span(0, r1)} height={barH} fill={c.gainFill} />
      {r2 ? <rect x={x(r1)} y={barY} width={span(r1, r2)} height={barH} fill={c.gainFill} opacity={0.5} /> : null}
      {tick(-1, c.loss)}
      {tick(0, c.strong)}
      {tick(r1, c.gain)}
      {r2 ? tick(r2, c.gain) : null}
      {nowR !== null ? (
        <circle cx={x(nowR)} cy={barY + barH / 2} r={lg ? 6 : 5} fill={c.now} stroke={c.strong} strokeWidth={0}>
          <title>Price now</title>
        </circle>
      ) : null}
      <text x={x(-1)} y={labelY} fontSize={fs} fill={c.loss} textAnchor="middle">Stop 1R</text>
      <text x={x(0)} y={labelY} fontSize={fs} fill={c.strong} textAnchor="middle">Entry</text>
      <text x={x(r1)} y={labelY} fontSize={fs} fill={c.gain} textAnchor={r2 ? 'middle' : 'end'}>{`Target ${fmt(r1)}`}</text>
      {r2 ? <text x={x(r2)} y={labelY} fontSize={fs} fill={c.text} textAnchor="end">{fmt(r2)}</text> : null}
    </svg>
  );
}
