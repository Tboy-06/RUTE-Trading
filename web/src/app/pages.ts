// The pages, each in its own file that loads when first needed.
//
// A page is loaded before the change to it starts (see go() in rute.tsx), so the slide shows the
// page itself and not a loading spinner. After an update the old page files are gone: a page
// left open reloads once to get the new ones.
import { lazy } from 'react';
import type { ComponentType } from 'react';
import type { Page } from './rute';

const LOADERS: Record<Page, () => Promise<{ default: ComponentType }>> = {
  setups: () => import('../pages/Setups'),
  markets: () => import('../pages/Markets'),
  analysis: () => import('../pages/Analysis'),
  lab: () => import('../pages/Lab'),
  paper: () => import('../pages/Paper'),
  journal: () => import('../pages/Journal'),
  settings: () => import('../pages/Settings'),
  guide: () => import('../pages/Guide'),
};

const ready: Partial<Record<Page, ComponentType>> = {};
const loading: Partial<Record<Page, Promise<{ default: ComponentType }>>> = {};

/** Load a page's file once; later calls get the same promise. */
export function loadPage(p: Page): Promise<{ default: ComponentType }> {
  loading[p] ??= LOADERS[p]().then((m) => {
    sessionStorage.removeItem('rute.reloadedForUpdate');
    ready[p] = m.default;
    return m;
  }).catch((e) => {
    delete loading[p];
    if (sessionStorage.getItem('rute.reloadedForUpdate') !== '1') {
      sessionStorage.setItem('rute.reloadedForUpdate', '1');
      location.reload();
      return new Promise<{ default: ComponentType }>(() => undefined);
    }
    throw e;
  });
  return loading[p]!;
}

const LAZY = {} as Record<Page, ComponentType>;
for (const p of Object.keys(LOADERS) as Page[]) LAZY[p] = lazy(() => loadPage(p));

/** The component for a page: the loaded one when it is ready, else one that loads it. */
export function pageComponent(p: Page): ComponentType {
  return ready[p] ?? LAZY[p];
}
