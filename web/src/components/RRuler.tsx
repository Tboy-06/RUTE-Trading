// The R ruler: the stop distance is 1R, and the targets are drawn on the same scale, so a
// setup's risk and reward can be compared at a glance. The marker shows where the price is now.
// Colours come from the theme through useTheme, because SVG attributes cannot read CSS variables.
//
// Motion (Anime.js): when the ruler appears, the risk and reward bars grow out of the entry; after
// that, the price marker glides to each new price instead of jumping. Nothing else moves.
//
// Editable (the trade box): the stop and the target get handles. Drag them, or focus one and use the
// arrow keys. The scale is then fixed to the strategy's own stop distance, so a handle stays under the
// pointer while it moves; the labels still read in R of your own stop.
import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import type { KeyboardEvent as ReactKeyboardEvent, PointerEvent as ReactPointerEvent } from 'react';
import { createAnimatable, animate } from 'animejs';
import { useTheme } from '@astryxdesign/core/theme';
import { fmtPrice } from '../lib/format';
import { reducedMotion } from '../lib/motion';

export type Levels = { sl: number; tp1: number };

type Edit = {
  /** The strategy's own levels: they set the scale and the limits. */
  base: Levels;
  onChange: (next: Levels) => void;
};

type Props = {
  action: string;
  entry: number;
  sl: number;
  tp1: number;
  tp2?: number | null;
  price?: number | null;
  size?: 'sm' | 'lg';
  edit?: Edit;
};

const fmt = (r: number) => `${Number(r.toFixed(1))}R`;
// Handle limits and step, in multiples of the strategy's stop distance (the server allows a little more).
const STOP_MIN = 0.5;
const STOP_MAX = 2;
const TARGET_MIN = 0.5;
const STEP = 0.05;
const snap = (u: number) => Math.round(u / STEP) * STEP;
const clamp = (v: number, a: number, b: number) => Math.min(b, Math.max(a, v));
const tidy = (p: number) => Number(p.toPrecision(8));

export function RRuler({ action, entry, sl, tp1, tp2, price, size = 'sm', edit }: Props) {
  const { token } = useTheme();
  const buy = action === 'BUY';
  const dir = buy ? 1 : -1;
  // One scale unit: the current stop distance, or the strategy's when the levels can be moved.
  const unit = Math.abs(entry - (edit ? edit.base.sl : sl));
  const valid = unit > 0 && isFinite(entry) && Math.abs(entry - sl) > 0;
  const u = (p: number) => (valid ? ((p - entry) / unit) * dir : 0);
  const uSl = u(sl);
  const uTp = u(tp1);
  const uTp2 = tp2 ? u(tp2) : null;
  const lo = edit ? -STOP_MAX - 0.15 : Math.min(-1, uSl) - 0.15;
  const top = edit ? Math.max(u(edit.base.tp1), 3) + 0.65 : Math.max(uTp2 ?? uTp, uTp) + 0.15;
  const targetMax = top - 0.15;
  const pct = (v: number) => ((Math.min(top, Math.max(lo, v)) - lo) / (top - lo)) * 100;
  const x = (v: number) => `${pct(v)}%`;
  const span = (a: number, b: number) => `${Math.max(0, pct(b) - pct(a))}%`;
  // Rewards read in R of the stop in use.
  const per = Math.abs(uSl) || 1;
  const r1 = Math.abs(uTp) / per;
  const r2 = uTp2 !== null ? Math.abs(uTp2) / per : null;
  const dotU = valid && price ? u(price) : null;
  const nowR = dotU !== null ? dotU / per : null;

  // The latest scale, for animation callbacks that outlive a render.
  const geo = useRef({ pct, uSl, uTp, uTp2 });
  geo.current = { pct, uSl, uTp, uTp2 };

  const svg = useRef<SVGSVGElement>(null);
  const lossBar = useRef<SVGRectElement>(null);
  const gainBar = useRef<SVGRectElement>(null);
  const extBar = useRef<SVGRectElement>(null);
  const dot = useRef<SVGCircleElement>(null);

  // Reveal: the bars grow out of the entry when the ruler appears or its levels change. While the
  // levels are being moved by hand, only a new setup replays it.
  const revealKey = edit ? `${entry}|${edit.base.sl}|${edit.base.tp1}` : `${entry}|${sl}|${tp1}|${tp2}`;
  useLayoutEffect(() => {
    if (!valid || reducedMotion()) return;
    const st = { p: 0 };
    const paint = () => {
      const { pct: P, uSl: a, uTp: b, uTp2: c } = geo.current;
      lossBar.current?.setAttribute('x', `${P(a * st.p)}%`);
      lossBar.current?.setAttribute('width', `${Math.max(0, P(0) - P(a * st.p))}%`);
      gainBar.current?.setAttribute('width', `${Math.max(0, P(b * st.p) - P(0))}%`);
      if (c !== null) extBar.current?.setAttribute('width', `${Math.max(0, P(b + (c - b) * st.p) - P(b))}%`);
    };
    paint();
    const anim = animate(st, { p: 1, duration: 650, ease: 'out(3)', onRender: paint });
    return () => { anim.pause(); st.p = 1; paint(); };
  }, [valid, revealKey]); // eslint-disable-line react-hooks/exhaustive-deps

  // Price marker: placed once by React, then moved only by the animatable, so React never fights it.
  const [dotStart] = useState(dotU ?? 0);
  const dotState = useRef({ r: dotU ?? 0 });
  const mover = useRef<ReturnType<typeof createAnimatable> | null>(null);
  const hasDot = dotU !== null;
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
    if (dotU === null) return;
    if (mover.current) (mover.current as unknown as { r: (v: number) => void }).r(dotU);
    else dot.current?.setAttribute('cx', `${pct(dotU)}%`);
  }, [dotU]); // eslint-disable-line react-hooks/exhaustive-deps

  // Handles: which one is held (a ring shows while it is dragged).
  const held = useRef<'sl' | 'tp1' | null>(null);
  const [dragging, setDragging] = useState<'sl' | 'tp1' | null>(null);

  if (!valid) return null;

  const priceAt = (v: number) => tidy(entry + v * unit * dir);
  const limits = (which: 'sl' | 'tp1'): [number, number] => (which === 'sl' ? [-STOP_MAX, -STOP_MIN] : [TARGET_MIN, targetMax]);
  const move = (which: 'sl' | 'tp1', v: number) => {
    if (!edit) return;
    const [a, b] = limits(which);
    const next = priceAt(clamp(snap(v), a, b));
    if (which === 'sl' ? next !== sl : next !== tp1) edit.onChange({ sl: which === 'sl' ? next : sl, tp1: which === 'tp1' ? next : tp1 });
  };
  const fromPointer = (e: ReactPointerEvent) => {
    const box = svg.current?.getBoundingClientRect();
    if (!box || !box.width) return null;
    return lo + ((e.clientX - box.left) / box.width) * (top - lo);
  };
  const grab = (which: 'sl' | 'tp1') => (e: ReactPointerEvent<SVGGElement>) => {
    e.preventDefault();
    e.currentTarget.setPointerCapture(e.pointerId);
    // Focus the grip too, so the arrow keys can fine-tune what was just dragged.
    e.currentTarget.querySelector<SVGElement>('[role="slider"]')?.focus();
    held.current = which;
    setDragging(which);
  };
  const drag = (e: ReactPointerEvent<SVGGElement>) => {
    if (!held.current) return;
    const v = fromPointer(e);
    if (v !== null) move(held.current, v);
  };
  const drop = (e: ReactPointerEvent<SVGGElement>) => {
    if (e.currentTarget.hasPointerCapture(e.pointerId)) e.currentTarget.releasePointerCapture(e.pointerId);
    held.current = null;
    setDragging(null);
  };
  const key = (which: 'sl' | 'tp1') => (e: ReactKeyboardEvent<SVGCircleElement>) => {
    const now = which === 'sl' ? uSl : uTp;
    const big = e.shiftKey ? 5 : 1;
    const [a, b] = limits(which);
    const steps: Record<string, number> = {
      ArrowRight: STEP * big, ArrowUp: STEP * big, ArrowLeft: -STEP * big, ArrowDown: -STEP * big,
      PageUp: STEP * 5, PageDown: -STEP * 5,
    };
    let v: number | null = null;
    if (e.key in steps) v = now + steps[e.key];
    else if (e.key === 'Home') v = a;
    else if (e.key === 'End') v = b;
    if (v === null) return;
    e.preventDefault();
    move(which, v);
  };

  const lg = size === 'lg';
  const H = lg ? 64 : 48;
  const barY = lg ? 18 : 14;
  const barH = lg ? 12 : 8;
  const midY = barY + barH / 2;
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
    ring: token('--color-text-primary'),
    surface: token('--color-background-card'),
  };

  const label =
    `Risk 1R to the stop at ${fmtPrice(sl)}, first target ${fmt(r1)} at ${fmtPrice(tp1)}` +
    (r2 && tp2 ? `, second target ${fmt(r2)} at ${fmtPrice(tp2)}` : '') +
    (nowR !== null ? `. Price now ${nowR >= 0 ? `${fmt(nowR)} in the trade's favour` : `${fmt(-nowR)} against the trade`}` : '');

  const tick = (v: number, color: string, h = barH + 8) => (
    <rect x={x(v)} y={barY - 4} width={2} height={h} fill={color} transform="translate(-1 0)" />
  );
  // Keep end labels inside the ruler.
  const anchor = (v: number, fallback: 'middle' | 'end' = 'middle') => (pct(v) < 8 ? 'start' : pct(v) > 92 ? 'end' : fallback);

  const handle = (which: 'sl' | 'tp1') => {
    const v = which === 'sl' ? uSl : uTp;
    const color = which === 'sl' ? c.loss : c.gain;
    const [a, b] = limits(which);
    const name = which === 'sl' ? 'Stop' : 'Target';
    const valueText = which === 'sl'
      ? `${fmtPrice(sl)}, risk 1R`
      : `${fmtPrice(tp1)}, reward ${fmt(r1)}`;
    return (
      <g key={which} cursor={dragging === which ? 'grabbing' : 'grab'}
        onPointerDown={grab(which)} onPointerMove={drag} onPointerUp={drop} onPointerCancel={drop}>
        {/* A wide invisible hit area: easy to catch with a finger. */}
        <rect x={x(v)} y={0} width={32} height={H} fill="transparent" transform="translate(-16 0)" />
        {dragging === which ? <circle cx={x(v)} cy={midY} r={lg ? 13 : 11} fill="none" stroke={c.ring} strokeWidth={2} /> : null}
        {/* Only the grip takes keyboard focus, so the browser's focus ring hugs it. */}
        <circle cx={x(v)} cy={midY} r={lg ? 9 : 7} fill={color} stroke={c.surface} strokeWidth={3}
          role="slider" tabIndex={0} aria-label={`${name}, drag or use the arrow keys`}
          aria-orientation="horizontal" aria-valuemin={Math.min(priceAt(a), priceAt(b))}
          aria-valuemax={Math.max(priceAt(a), priceAt(b))} aria-valuenow={which === 'sl' ? sl : tp1}
          aria-valuetext={valueText} onKeyDown={key(which)} />
      </g>
    );
  };

  return (
    <svg ref={svg} width="100%" height={H} role={edit ? 'group' : 'img'} aria-label={label} overflow="visible"
      style={edit ? { touchAction: 'pan-y' } : undefined}>
      <rect x="0" y={barY} width="100%" height={barH} rx={barH / 2} fill={c.track} />
      <rect ref={lossBar} x={x(uSl)} y={barY} width={span(uSl, 0)} height={barH} fill={c.lossFill} />
      <rect ref={gainBar} x={x(0)} y={barY} width={span(0, uTp)} height={barH} fill={c.gainFill} />
      {uTp2 !== null ? <rect ref={extBar} x={x(uTp)} y={barY} width={span(uTp, uTp2)} height={barH} fill={c.gainFill} opacity={0.5} /> : null}
      {edit ? null : tick(uSl, c.loss)}
      {tick(0, c.strong)}
      {edit ? null : tick(uTp, c.gain)}
      {uTp2 !== null ? tick(uTp2, c.gain) : null}
      {hasDot ? (
        <circle ref={dot} cx={x(dotStart)} cy={midY} r={lg ? 6 : 5} fill={c.now}>
          <title>Price now</title>
        </circle>
      ) : null}
      <text x={x(uSl)} y={labelY} fontSize={fs} fill={c.loss} textAnchor={anchor(uSl)}>Stop 1R</text>
      <text x={x(0)} y={labelY} fontSize={fs} fill={c.strong} textAnchor="middle">Entry</text>
      <text x={x(uTp)} y={labelY} fontSize={fs} fill={c.gain} textAnchor={anchor(uTp, r2 || edit ? 'middle' : 'end')}>{`Target ${fmt(r1)}`}</text>
      {r2 && uTp2 !== null ? <text x={x(uTp2)} y={labelY} fontSize={fs} fill={c.text} textAnchor="end">{fmt(r2)}</text> : null}
      {edit ? [handle('sl'), handle('tp1')] : null}
    </svg>
  );
}
