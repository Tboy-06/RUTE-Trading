// Motion helpers on Anime.js. Every animation here explains a change (a price moved, a level
// appeared); nothing loops for decoration. With "reduce motion" on, values jump to their end state.
import { animate } from 'animejs';

export function reducedMotion(): boolean {
  return typeof matchMedia !== 'undefined' && matchMedia('(prefers-reduced-motion: reduce)').matches;
}

/** Tween a number from `from` to `to`, calling `paint` on every frame. Returns a stop function. */
export function tweenNumber(from: number, to: number, paint: (v: number) => void, duration = 450): () => void {
  if (reducedMotion() || !isFinite(from) || from === to) {
    paint(to);
    return () => undefined;
  }
  const state = { v: from };
  const a = animate(state, { v: to, duration, ease: 'out(3)', onRender: () => paint(state.v) });
  return () => { a.pause(); paint(to); };
}
