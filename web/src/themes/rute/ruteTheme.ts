// RUTE's own theme, on top of Astryx neutral.
//
// Harbour glass: frosted glass panels over a deep harbour night with a fine dot grid, for long
//        evening sessions. The one bold moment is the light behind the glass: it takes the
//        colour of the market's mood (the VIX: calm green, normal blue, high amber) and, while a
//        trade is checked, the colour of the check (lib/ambient.ts sets --rute-amb).
// Paper: the accent. Main actions and the current selection look like paper, because
//        RUTE is a paper-trading desk. It is never used as decoration.
// Traffic-light meanings stay fixed: green for a gain, red for a loss, amber for a risk.
// Type: Atkinson Hyperlegible Next, drawn so 0/O and 1/l/I cannot be confused: tickers such
//       as SUI20947-USD and prices such as 0.00000323 are read without mistakes.
import { defineTheme } from '@astryxdesign/core/theme';
import { neutralTheme } from '@astryxdesign/theme-neutral';

/** RUTE draws one mode: dark. */
export const colorModes = ['dark'] as const;

const both = (v: string): [string, string] => [v, v];

const HARBOUR = {
  night: '#0A1620',    // behind everything
  popover: '#132A38F2', // menus and pop-ups: nearly solid, so long lists stay readable
};
// Glass: a cool moonlit white at low opacity, so every panel is tinted by what is behind it.
const GLASS = {
  faint: '#D6E6FF08',  // the content area
  base: '#D6E6FF0F',   // cards
  raised: '#D6E6FF1A', // muted cards, hover, the top of a card's sheen
  edge: '#D6E6FF24',   // the hairline round a panel
  shine: '#FFFFFF14',  // the lit top edge
};
const BLUR = 'blur(18px) saturate(150%)';
// The older Safari spelling first: the CSS minifier keeps only the last of the two, and Chrome
// reads only the standard one.
const FROST = { WebkitBackdropFilter: BLUR, backdropFilter: BLUR };
// The light behind the glass. lib/ambient.ts changes --rute-amb; it is registered as a colour, so
// it fades from one mood to the next.
const AMB = 'var(--rute-amb, #3B6FB0)';
const NIGHT_SKY = [
  `radial-gradient(60% 50% at 92% -8%, color-mix(in srgb, ${AMB} 58%, transparent), transparent 70%)`,
  `radial-gradient(50% 45% at -8% 40%, color-mix(in srgb, ${AMB} 26%, #4678D240), transparent 70%)`,
  'radial-gradient(#D6E4FF12 1px, transparent 1.3px) 0 0 / 22px 22px',
].join(', ');
const verdictPane = (tone: string) => ({
  borderColor: `color-mix(in srgb, var(${tone}) 45%, ${GLASS.edge})`,
  boxShadow: `inset 0 1px 0 ${GLASS.shine}, 0 20px 40px -24px color-mix(in srgb, var(${tone}) 40%, transparent)`,
});
const glassPanel = {
  backgroundImage: `linear-gradient(180deg, ${GLASS.raised}, ${GLASS.base})`,
  borderColor: GLASS.edge,
  ...FROST,
};
const MIST = '#E4ECEF';      // primary text
const HAZE = '#93A7B1';      // secondary text
const DIM = '#5C7480';       // disabled text
const PAPER = '#F1ECE2';     // the accent: main actions, selection
const INK = '#10202A';       // text on paper
const LINK = '#9ED3E6';      // links and information
const GAIN = '#4CC38A';
const LOSS = '#F06A5F';
const RISK = '#E8A93B';

export const ruteTheme = defineTheme({
  name: 'rute',
  extends: neutralTheme,
  typography: {
    scale: { base: 15, ratio: 1.2 },
    body: { family: 'Atkinson Hyperlegible Next', fallbacks: '"Segoe UI", Roboto, Helvetica, Arial, sans-serif' },
    heading: {
      family: 'Atkinson Hyperlegible Next',
      fallbacks: '"Segoe UI", Roboto, Helvetica, Arial, sans-serif',
      weights: { 1: 'semibold', 2: 'semibold', 3: 'semibold', 4: 'semibold' },
    },
    code: { family: 'Atkinson Hyperlegible Mono', fallbacks: 'ui-monospace, Consolas, monospace' },
  },
  tokens: {
    '--color-background-body': both(HARBOUR.night),
    // Solid: Astryx also writes tooltip text, status-dot rings and step numbers in this colour,
    // so see-through here makes them vanish. The page area gets its glass below (layout-content).
    '--color-background-surface': both(HARBOUR.night),
    '--color-background-card': both(GLASS.base),
    '--color-background-muted': both(GLASS.raised),
    '--color-background-popover': both(HARBOUR.popover),

    '--color-text-primary': both(MIST),
    '--color-text-secondary': both(HAZE),
    '--color-text-disabled': both(DIM),
    '--color-icon-primary': both(MIST),
    '--color-icon-secondary': both(HAZE),
    '--color-icon-disabled': both(DIM),

    '--color-accent': both(PAPER),
    '--color-accent-muted': both('#F1ECE21F'),
    '--color-on-accent': both(INK),
    '--color-text-accent': both(LINK),
    '--color-icon-accent': both(LINK),

    '--color-success': both(GAIN),
    '--color-error': both(LOSS),
    '--color-warning': both(RISK),
    '--color-success-muted': both('#4CC38A2E'),
    '--color-error-muted': both('#F06A5F2E'),
    '--color-warning-muted': both('#E8A93B2E'),
    '--color-text-success': both(GAIN),
    '--color-text-error': both(LOSS),
    '--color-text-warning': both(RISK),
    '--color-text-info': both(LINK),
    '--color-icon-success': both(GAIN),
    '--color-icon-error': both(LOSS),
    '--color-icon-warning': both(RISK),
    '--color-icon-info': both(LINK),

    '--color-border': both(GLASS.edge),
    '--color-border-emphasized': both('#E4ECEF29'),
    '--color-border-control': both('#E4ECEF3D'),

    // Chart series: candles and the balance curve.
    '--color-data-categorical-green': both(GAIN),
    '--color-data-categorical-red': both(LOSS),
    '--color-data-categorical-blue': both(LINK),
  },
  components: {
    // The night sky and its light fill the whole app; the panels on it are glass.
    'app-shell': { base: { background: `${NIGHT_SKY}, ${HARBOUR.night}` } },
    'app-shell-header': { base: { backgroundColor: 'transparent' } },
    'app-shell-sidenav': { base: { backgroundColor: 'transparent' } },
    // The page area: a faint pane of glass, so the sky shows through.
    'layout-content': { base: { backgroundColor: GLASS.faint } },
    // Glass, flat level (Astryx elevation "none"): cards sit on the page, so only a lit top edge.
    card: {
      base: { ...glassPanel, boxShadow: `inset 0 1px 0 ${GLASS.shine}` },
      // The trade check's verdict: the pane's edge and a soft halo under it take the verdict's colour.
      'variant:verdict-pass': verdictPane('--color-success'),
      'variant:verdict-warn': verdictPane('--color-warning'),
      'variant:verdict-block': verdictPane('--color-error'),
    },
    // Glass, raised levels: what floats keeps Astryx's shadows and gets a denser pane.
    dialog: { base: { ...glassPanel, backgroundColor: '#10222EE0', boxShadow: `inset 0 1px 0 ${GLASS.shine}, var(--shadow-high)` } },
    popover: { base: { ...FROST } },
    'selector-popup': { base: { ...FROST } },
    toast: { base: { ...FROST } },
    // The glass switch: a frosted track, and a lit pane that slides to the choice.
    'segmented-control': { base: { backgroundColor: GLASS.base, ...FROST, boxShadow: `inset 0 0 0 1px ${GLASS.edge}` } },
    'segmented-control-item': { selected: { boxShadow: `inset 0 1px 0 ${GLASS.shine}` } },
    // The page you are on: a lit pane of glass in the side menu.
    'side-nav-item': { selected: { boxShadow: `inset 0 1px 0 ${GLASS.shine}, inset 0 0 0 1px ${GLASS.edge}` } },
  },
  adaptations: {
    rules: [
      // Under a finger (phones, iPads): every control at least 40px tall, the main ones 44px.
      { when: { pointer: 'coarse' }, value: { tokens: { '--size-element-sm': '40px', '--size-element-md': '44px', '--size-element-lg': '48px' } } },
    ],
  },
});
