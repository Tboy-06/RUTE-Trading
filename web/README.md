# RUTE interface

The pages of RUTE, built with React and the Astryx design system (theme: neutral, dark).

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
