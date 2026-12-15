// Moving between pages (Modern Web Guidance: directional navigation transitions).
//
// The new page slides in from the side you moved towards: from the right for a page further
// down the side menu, from the left for one further up. The side menu's lit "you are here"
// pane glides from the old item to the new one. The top bar and the side menu stay still.
// With Reduce Motion, or in a browser without View Transitions, the page just changes.
//
// The names are set on the elements only while a change runs, so they never clash.
import { flushSync } from 'react-dom';
import { reducedMotion } from './motion';

type ViewTransition = { ready: Promise<void>; finished: Promise<void> };
type WithTransitions = Document & { startViewTransition?: (update: () => void) => ViewTransition };

const EASE = 'cubic-bezier(0.2, 0.8, 0.2, 1)';
const SLIDE = 40;  // px the new page travels

const pageArea = () => document.querySelector<HTMLElement>('.astryx-app-shell .astryx-layout-content[role="main"]');

// The selected side menu item, only while the menu is on screen (on phones it lives in a drawer).
function navPane(): HTMLElement | null {
  const el = document.querySelector<HTMLElement>('.astryx-app-shell-sidenav .astryx-side-nav-item[data-selected]:not([data-selected="false"])');
  return el && el.getClientRects().length && !el.closest('[role="dialog"]') ? el : null;
}

/** Run `update` (which changes the page) with a slide in `direction`: 1 forward, -1 back. */
export function slideToPage(update: () => void, direction: number) {
  const doc = document as WithTransitions;
  const area = pageArea();
  if (!doc.startViewTransition || !direction || !area || reducedMotion()) {
    update();
    return;
  }
  const named = new Set<HTMLElement>();
  const name = (el: HTMLElement | null, value: string) => {
    if (!el) return;
    el.style.viewTransitionName = value;
    named.add(el);
  };
  name(area, 'rute-page');
  const oldPane = navPane();
  name(oldPane, 'rute-nav');

  const vt = doc.startViewTransition(() => {
    flushSync(update);
    if (oldPane) oldPane.style.viewTransitionName = '';
    name(navPane(), 'rute-nav');
  });
  vt.ready.then(() => {
    const root = document.documentElement;
    // The old page goes at once; the new one waits a beat, so the two never read on top of each other.
    root.animate({ opacity: [1, 0] },
      { duration: 90, easing: 'ease-out', fill: 'both', pseudoElement: '::view-transition-old(rute-page)' });
    root.animate([
      { transform: `translateX(${Math.sign(direction) * SLIDE}px)`, opacity: 0 },
      { opacity: 0, offset: 0.25 },
      { transform: 'none', opacity: 1 },
    ], { duration: 360, easing: EASE, fill: 'both', pseudoElement: '::view-transition-new(rute-page)' });
    // The pane's glide is the browser's own move from the old item to the new: give it the same pace.
    for (const a of document.getAnimations()) {
      const fx = a.effect as KeyframeEffect | null;
      if (fx?.pseudoElement === '::view-transition-group(rute-nav)') fx.updateTiming({ duration: 340, easing: EASE });
    }
  }).catch(() => undefined);
  vt.finished.catch(() => undefined).finally(() => {
    named.forEach((el) => { el.style.viewTransitionName = ''; });
  });
}
