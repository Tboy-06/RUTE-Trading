// RUTE's own theme, on top of Astryx neutral.
//
// Harbour: a deep blue night background instead of black, for long evening sessions.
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
  deep: '#0E1B24',     // navigation and page wash
  surface: '#12232F',  // the content area
  card: '#172C3A',     // cards
  raised: '#1C3443',   // muted cards, hover
  popover: '#1A3140',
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
    '--color-background-body': both(HARBOUR.deep),
    '--color-background-surface': both(HARBOUR.surface),
    '--color-background-card': both(HARBOUR.card),
    '--color-background-muted': both(HARBOUR.raised),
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

    '--color-border': both('#E4ECEF17'),
    '--color-border-emphasized': both('#E4ECEF29'),
    '--color-border-control': both('#E4ECEF3D'),

    // Chart series: candles and the balance curve.
    '--color-data-categorical-green': both(GAIN),
    '--color-data-categorical-red': both(LOSS),
    '--color-data-categorical-blue': both(LINK),
  },
});
