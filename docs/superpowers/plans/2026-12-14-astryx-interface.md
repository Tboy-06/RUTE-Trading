# Astryx interface Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Rebuild RUTE's interface (login and the nine pages) on the Astryx design system, with the same features and the same API.

**Architecture:** A React 19 + TypeScript app in `web/`, built by Vite into `static/` (two pages: `index.html` and `login.html`, bundles in `static/assets/`). The built files are committed, so `start_scanner.bat` still needs no Node. The Python API does not change, except that `/assets/` becomes public (the login page needs its bundle before anyone is logged in).

**Tech stack:** React 19, Vite, `@astryxdesign/core` 0.7.25 with `theme-neutral` (dark mode), `@heroicons/react` for icons, TradingView Lightweight Charts 5.4.0 (the same bundled file, moved to `web/public/vendor/`).

## Global constraints

- Astryx rules from `web/AGENTS.md`: components for layout (no raw `div`/`span`), theme tokens instead of hex/px, tables for dense data, Badge for counts and statuses only.
- Paper trading only; never send broker keys to the browser; every state-changing call carries `X-RUTE: 1`.
- The chart library file keeps its exact bytes and SRI hash.
- Copy rules from the earlier redesign: plain sentences, no exclamation marks, sentence case.

## Files

- `web/src/lib/api.ts`: fetch wrapper (X-RUTE header, 401 to login, offline message), formatters.
- `web/src/lib/chart.ts`: loads the vendored chart library with SRI, shared chart options.
- `web/src/App.tsx`: AppShell, SideNav, TopNav (VIX, scan state, candle size, scan button), hash routing, scan polling.
- `web/src/pages/*.tsx`: Setups, Markets, Analysis, Lab, Paper, Journal, Settings, Guide.
- `web/src/components/TradeDialog.tsx`: the 24-check trade dialog.
- `web/src/login/*.tsx`: login, sign-up and first-run setup.
- `server.py`: `/assets/` public; test updated.

## Review focus

1. Scan polling counts by the clock and handles `pending` and offline answers, as before.
2. Settings save only changed fields (kill switch safety).
3. Trade dialog sends the card's candle size.
4. Live chart: candle countdown, 5-second polling, no squeeze when drawn off screen.
5. Phone width: navigation through MobileNav, no horizontal overflow.

## Tasks

1. Scaffold, theme, build into `static/`, `/assets/` public (test first), login page.
2. Shell and Setups page.
3. Markets and Analysis (chart, live updates, timeframes, strategies).
4. Paper trading and Journal.
5. Strategy lab, Settings, Guide, trade dialog.
6. `astryx doctor --built`, full pytest, browser check of every page at desktop and phone width, commit and push.
