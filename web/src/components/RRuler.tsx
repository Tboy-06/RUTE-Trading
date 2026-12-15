// The R ruler: the stop distance is 1R, and the targets are drawn on the same scale, so a
// setup's risk and reward can be compared at a glance. The marker shows where the price is now.
// Colours come from the theme through useTheme, because SVG attributes cannot read CSS variables.
//
// Motion (Anime.js): when the ruler appears, the risk and reward bars grow out of the entry; after
// that, the price marker glides to each new price instead of jumping. Nothing else moves.
import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { createAnimatable, animate } from 'animejs';
import { useTheme } from '@astryxdesign/core/theme';
import { fmtPrice } from '../lib/format';
import { reducedMotion } from '../lib/motion';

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
  const valid = risk > 0 && isFinite(entry);
  const buy = action === 'BUY';
  const r1 = valid ? Math.abs(tp1 - entry) / risk : 1;
  const r2 = valid && tp2 ? Math.abs(tp2 - entry) / risk : null;
  const top = Math.max(r2 ?? r1, r1) + 0.15;
  const lo = -1.15;
  const pct = (r: number) => ((Math.min(top, Math.max(lo, r)) - lo) / (top - lo)) * 100;
  const x = (r: number) => `${pct(r)}%`;
  const span = (a: number, b: number) => `${Math.max(0, pct(b) - pct(a))}%`;
  const nowR = valid && price ? ((price - entry) / risk) * (buy ? 1 : -1) : null;

  // The latest scale, for animation callbacks that outlive a render.
  const geo = useRef({ pct, r1, r2 });
  geo.current = { pct, r1, r2 };

  const lossBar = useRef<SVGRectElement>(null);
  const gainBar = useRef<SVGRectElement>(null);
  const extBar = useRef<SVGRectElement>(null);
  const dot = useRef<SVGCircleElement>(null);

  // Reveal: the bars grow out of the entry when the ruler appears or its levels change.
  useLayoutEffect(() => {
    if (!valid || reducedMotion()) return;
    const st = { p: 0 };
    const paint = () => {
      const { pct: P, r1: a, r2: b } = geo.current;
      lossBar.current?.setAttribute('x', `${P(-st.p)}%`);
      lossBar.current?.setAttribute('width', `${Math.max(0, P(0) - P(-st.p))}%`);
      gainBar.current?.setAttribute('width', `${Math.max(0, P(a * st.p) - P(0))}%`);
      if (b !== null) extBar.current?.setAttribute('width', `${Math.max(0, P(a + (b - a) * st.p) - P(a))}%`);
    };
    paint();
    const anim = animate(st, { p: 1, duration: 650, ease: 'out(3)', onRender: paint });
    return () => { anim.pause(); st.p = 1; paint(); };
  }, [valid, entry, sl, tp1, tp2]);

  // Price marker: placed once by React, then moved only by the animatable, so React never fights it.
  const [dotStart] = useState(nowR ?? 0);
  const dotState = useRef({ r: nowR ?? 0 });
  const mover = useRef<ReturnType<typeof createAnimatable> | null>(null);
  const hasDot = nowR !== null;
  useEffect(() => {
    if (!hasDot || !dot.current) return;
    const st = dotState.current;
    mover.current = createAnimatable(st, {
      r: reducedMotion() ? 0 : 900,
      ease: 'out(3)',
      onRender: () => dot.current?.setAttribute('cx', `${geo.current.pct(st.r)}%`),
    });
    return () => { mover.current?.revert(); mover.current = null; };
  }, [hasDot]);
  useEffect(() => {
    if (nowR === null) return;
    if (mover.current) (mover.current as unknown as { r: (v: number) => void }).r(nowR);
    else dot.current?.setAttribute('cx', `${pct(nowR)}%`);
  }, [nowR]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!valid) return null;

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
      <rect ref={lossBar} x={x(-1)} y={barY} width={span(-1, 0)} height={barH} fill={c.lossFill} />
      <rect ref={gainBar} x={x(0)} y={barY} width={span(0, r1)} height={barH} fill={c.gainFill} />
      {r2 ? <rect ref={extBar} x={x(r1)} y={barY} width={span(r1, r2)} height={barH} fill={c.gainFill} opacity={0.5} /> : null}
      {tick(-1, c.loss)}
      {tick(0, c.strong)}
      {tick(r1, c.gain)}
      {r2 ? tick(r2, c.gain) : null}
      {hasDot ? (
        <circle ref={dot} cx={x(dotStart)} cy={barY + barH / 2} r={lg ? 6 : 5} fill={c.now}>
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
