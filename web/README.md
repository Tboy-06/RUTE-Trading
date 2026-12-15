# RUTE interface

The pages of RUTE, built with React and the Astryx design system, with RUTE's own theme.

You only need this folder to change the interface. Running RUTE does not need Node: the built
pages are committed in `../static`, and `start_scanner.bat` serves them.

## Change the interface

```powershell
cd web
npm install
npm run dev       # pages on http://localhost:5173, API from a RUTE running on port 8080
npm run build     # writes the built pages into ../static; commit them
```

## Where things are

- `src/App.tsx`: the frame (side navigation, top bar) and the page switch
- `src/app/rute.tsx`: shared state: scans by the clock, headlines and VIX, the trade dialog
- `src/pages/`: Setups, Markets, Analysis, Strategy lab, Paper trading, Journal, Settings, Guide
- `src/components/`: the trade check dialog, the live chart, small shared pieces
- `src/login/`: the login, sign-up and first-run page
- `public/vendor/`: TradingView Lightweight Charts 5.4.0 (Apache 2.0), kept byte for byte; the page checks its hash

`AGENTS.md` holds the Astryx rules: components for layout, theme tokens instead of raw colours, tables for dense data.

## The look, and why

- **Harbour glass** instead of flat black: frosted glass panels (`backdrop-filter`, a moonlit tint and a lit
  top edge) over a deep harbour night with a fine dot grid. All of it is in the theme's `components`, so every
  card, the dialog, menus and the switches pick it up; nothing is styled page by page.
- **The light behind the glass follows the latest verdict** (`src/lib/ambient.ts`): the market's mood from the
  VIX (calm green, normal blue, high amber), and while a trade is checked, that check (green clear, amber
  warnings, red blocked). It is a registered CSS colour, so it fades from one mood to the next.
- **The trade check's verdict is the main thing in the trade box** (`src/components/Verdict.tsx`): a ring that
  fills to the share of checks passed, in the verdict's colour, with one plain line of advice. The doctor notes
  that the verdict panes replace the card's edge and shadow; that is on purpose.
- **Paper is the accent** (`#F1ECE2`): main actions and the current selection look like paper, because RUTE is a
  paper-trading desk. It is never used as decoration.
- **Traffic-light meanings stay fixed:** green is a gain, red a loss, amber a risk. Nothing else uses them.
- **Atkinson Hyperlegible Next** for all text, drawn so 0/O and 1/l/I cannot be confused (tickers like
  SUI20947-USD, prices like 0.00000323). **Atkinson Hyperlegible Mono** for prices, so digits line up.
- **The R ruler** (`src/components/RRuler.tsx`) is the one bold element: every setup draws its stop (1R) and
  targets on one scale, with a marker for the price now. In the trade box the stop and target have handles:
  drag them, or select one and use the arrow keys.

- **Motion only answers something:** the ruler grows out of the entry once, the price dot glides to each new
  price, and changing figures count to their new value (Anime.js, the only animation library). A new page
  slides in from the side you moved towards and the side menu's lit pane glides to it (`src/lib/pageTransition.ts`,
  View Transitions, after Modern Web Guidance); the candle size is a glass switch whose pane slides (Astryx's
  segmented control, wide screens). Reduced-motion settings turn all of it off.
- **Touch screens:** under a finger (phones, iPads) every control is at least 40px tall and the main ones 44px,
  through a theme adaptation. Checked at 360, 412, 768, 1024, 1280 and 1440 wide with no sideways scrolling.
- **Borrowed patterns, rebuilt with Astryx:** trend lines in Markets and a green/red balance curve (Bklit's
  sparkline and profit/loss line), Ctrl+K quick find, sortable columns and loading placeholders (shadcn/ui's
  command menu, data table and skeleton). No Tailwind or second component library was added.

The theme lives in `src/themes/rute/ruteTheme.ts`. After changing it, run `npx astryx theme build src/themes/rute/ruteTheme.ts`.
