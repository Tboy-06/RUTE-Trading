"""
Opportunity Scanner & Trade Ranking Engine for RUTE
Scans markets across Forex, Crypto, Commodities, and Stocks.

Honest ranking (Phase 1):
- Signals come from finished candles only.
- Live setups use exactly the stop/target rule the backtest tested.
- Every backtest subtracts trading costs and reports results in R.
- A strategy needs MIN_BACKTEST_TRADES trades before it counts as "proven".
- Setups are ranked by average R per trade (weighted by sample size), not win rate.
- Setups in closed markets are not listed.
"""

from concurrent.futures import ThreadPoolExecutor, as_completed
import math
import time
import threading
import logging
from typing import Dict, Any, List, Optional

from market_data import WATCHLIST, get_market_candles, drop_unclosed_bar
from market_catalog import CORE_PRIORITY_SYMBOLS
from market_hours import is_market_open
import data_health
from datetime import datetime, timezone
from strategies import ALL_STRATEGIES
from mtf_engine import get_mtf_matrix
from setup_grade import grade, level_order
from strategies import round_price
from trade_journal import TradeJournal
from rute_config import HISTORY_PERIOD, MIN_BACKTEST_TRADES, cost_pct_for

logger = logging.getLogger("scanner")

# Global cached scan results and thread lock
_SCAN_LOCK = threading.Lock()
_RUN_LOCK = threading.Lock()  # only one full scan at a time
_LATEST_SCAN: Dict[str, Any] = {
    "timestamp": 0,
    "top_setups": [],
    "market_summary": {},
    "all_results": []
}
# The latest scan for each candle size. _LATEST_SCAN above is whichever was published last.
_SCANS: Dict[str, Dict[str, Any]] = {}
_QUEUED: set = set()        # candle sizes waiting for the running scan to finish
_RUNNING: Dict[str, Any] = {"interval": None}

SPARK_POINTS = 24   # recent closes sent with each market, for the sparkline on the Markets page

BACKTEST_KEYS = ("win_rate", "loss_rate", "profit_factor", "total_trades", "max_drawdown_pct",
                 "avg_r", "total_r", "max_drawdown_r", "proven")


def edge_score(avg_r: float, total_trades: int, confluence_score: int = 0) -> float:
    """
    Ranking score. Average R per trade, shrunk towards zero when the sample is small
    (full weight from 50 trades), plus a small bonus when strategies agree.
    """
    weight = min(1.0, math.sqrt(max(total_trades, 0) / 50.0))
    return round(avg_r * 100.0 * weight + confluence_score * 0.1, 1)


def _empty_result(symbol: str, asset_info: Dict[str, Any], df, status: str) -> Dict[str, Any]:
    return {
        "symbol": symbol,
        "name": asset_info.get("name", symbol),
        "type": asset_info.get("type", "unknown"),
        "status": status,
        "current_price": float(df["close"].iloc[-1]) if len(df) > 0 else 0.0,
        "change_pct": 0.0,
        "confluence": "NEUTRAL",
        "confluence_score": 0,
        "buy_votes": 0,
        "sell_votes": 0,
        "avg_win_rate": 0.0,
        "best_setup": None,
        "strategies": [],
        "candles": [],
        "mtf": None,
        "market_open": is_market_open(asset_info.get("type", "unknown")),
    }


def _rebase_setup(setup: Dict[str, Any], live_price: float) -> Dict[str, Any]:
    """Moves a setup built on the last finished candle to the live price, keeping the same distances."""
    if not live_price or live_price <= 0:
        return setup
    shift = live_price - setup["entry"]
    out = dict(setup)
    out["signal_price"] = setup["entry"]
    for k in ("entry", "sl", "tp1", "tp2"):
        out[k] = round_price(setup[k] + shift)
    return out


def _health_now():
    """Current time for data health checks (tests replace this)."""
    return datetime.now(timezone.utc)


def scan_asset(symbol: str, asset_info: Dict[str, Any], interval: str = "1h", include_candles: bool = True) -> Dict[str, Any]:
    """Runs all strategies on a single asset and calculates confluence & backtest statistics."""
    period = HISTORY_PERIOD.get(interval, "6mo")
    df_full = get_market_candles(symbol, interval=interval, period=period)
    df = drop_unclosed_bar(df_full, interval)
    if len(df) < 30:
        return _empty_result(symbol, asset_info, df_full, "insufficient_data")

    asset_type = asset_info.get("type", "unknown")
    health = data_health.assess(df_full, interval, asset_type, _health_now())
    if health["status"] == "BAD":
        logger.warning(f"Skipping {symbol}: bad data ({'; '.join(i['message'] for i in health['issues'])})")
        return dict(_empty_result(symbol, asset_info, df_full, "bad_data"), data_health=health)
    cost_pct = cost_pct_for(asset_type)
    live_price = float(df_full["close"].iloc[-1])
    prev_price = float(df["close"].iloc[-2]) if len(df) >= 2 else live_price
    change_pct = round(((live_price - prev_price) / prev_price) * 100, 2) if prev_price else 0.0

    strategy_results = []
    buy_votes = 0
    sell_votes = 0
    total_strategies = 0
    win_rates = []

    import custom_strategy
    import strategy_tuning
    for Strat in list(ALL_STRATEGIES) + custom_strategy.load_all():
        try:
            params = strategy_tuning.get_params(symbol, Strat.strategy_id, interval)
            res = Strat.run(df, cost_pct=cost_pct, params=params)
        except Exception as e:  # one broken strategy must not stop the market's scan
            logger.warning(f"{Strat.strategy_id} failed on {symbol}: {e}")
            continue
        if "backtest" not in res:
            continue
        strategy_results.append(res)
        total_strategies += 1
        sig = res.get("signal", "NEUTRAL")
        if sig == "BUY":
            buy_votes += 1
        elif sig == "SELL":
            sell_votes += 1
        if sig in ("BUY", "SELL") and res["backtest"].get("proven"):
            win_rates.append(res["backtest"].get("win_rate", 0.0))

    confluence = "NEUTRAL"
    consensus_score = 0
    if total_strategies:
        if buy_votes > sell_votes:
            confluence = "BUY"
            consensus_score = int((buy_votes / total_strategies) * 100)
        elif sell_votes > buy_votes:
            confluence = "SELL"
            consensus_score = int((sell_votes / total_strategies) * 100)

    # Best setup in the agreed direction: proven strategies first, then highest average R.
    best_setup = None
    candidates = [r for r in strategy_results if r.get("setup") and r["setup"]["action"] == confluence]
    if candidates:
        best = max(candidates, key=lambda r: (bool(r["backtest"].get("proven")), r["backtest"].get("avg_r", 0.0)))
        bt = best["backtest"]
        best_setup = {
            **_rebase_setup(best["setup"], live_price),
            "strategy_name": best["name"],
            "strategy_id": best["strategy_id"],
            "tuned": bool(best.get("tuned")),
            **{k: bt.get(k) for k in BACKTEST_KEYS},
        }

    avg_win_rate = round(float(sum(win_rates) / len(win_rates)), 1) if win_rates else 0.0

    recent_candles = []
    if include_candles and len(df_full) > 0:
        for _, row in df_full.tail(50).iterrows():
            recent_candles.append({
                "time": str(row["timestamp"])[:16],
                "open": round(float(row["open"]), 5),
                "high": round(float(row["high"]), 5),
                "low": round(float(row["low"]), 5),
                "close": round(float(row["close"]), 5)
            })

    mtf_data = None
    if include_candles:
        try:
            mtf_data = get_mtf_matrix(symbol)
        except Exception as e:
            logger.warning(f"MTF calculation fallback for {symbol}: {e}")

    return {
        "symbol": symbol,
        "name": asset_info.get("name", symbol),
        "type": asset_type,
        "interval": interval,
        "history_bars": int(len(df)),
        "cost_pct": cost_pct,
        "current_price": live_price,
        "change_pct": change_pct,
        "confluence": confluence,
        "confluence_score": consensus_score,
        "buy_votes": buy_votes,
        "sell_votes": sell_votes,
        "avg_win_rate": avg_win_rate,
        "best_setup": best_setup,
        "strategies": strategy_results,
        "candles": recent_candles,
        "spark": [round(float(v), 10) for v in df_full["close"].tail(SPARK_POINTS)],
        "mtf": mtf_data,
        "market_open": is_market_open(asset_type),
        "min_backtest_trades": MIN_BACKTEST_TRADES,
        "data_health": health,
    }


def build_top_setup(res: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Turns a scan result into a list entry, or None if it should not be listed."""
    setup = res.get("best_setup")
    if not setup or res.get("confluence") not in ("BUY", "SELL"):
        return None
    if not res.get("market_open", True):
        return None
    n = int(setup.get("total_trades") or 0)
    avg_r = float(setup.get("avg_r") or 0.0)
    proven = bool(setup.get("proven"))
    return {
        "symbol": res["symbol"],
        "name": res["name"],
        "type": res["type"],
        "interval": res.get("interval", "1h"),
        "price": res["current_price"],
        "action": res["confluence"],
        "entry": setup["entry"],
        "sl": setup["sl"],
        "tp1": setup["tp1"],
        "tp2": setup["tp2"],
        "rr": setup.get("rr", 1.5),
        "risk": setup.get("risk"),
        "signal_price": setup.get("signal_price", setup["entry"]),
        "bars_since_signal": setup.get("bars_since_signal"),
        "strategy": setup["strategy_name"],
        "strategy_id": setup["strategy_id"],
        "tuned": bool(setup.get("tuned")),
        "data_health": res.get("data_health"),
        "win_rate": setup.get("win_rate", 0.0),
        "loss_rate": setup.get("loss_rate", 0.0),
        "profit_factor": setup.get("profit_factor", 0.0),
        "total_trades": n,
        "max_drawdown_pct": setup.get("max_drawdown_pct", 0.0),
        "max_drawdown_r": setup.get("max_drawdown_r", 0.0),
        "avg_r": avg_r,
        "total_r": setup.get("total_r", 0.0),
        "proven": proven,
        "edge": "POSITIVE" if (proven and avg_r > 0) else ("NEGATIVE" if proven else "UNPROVEN"),
        "confluence_score": res["confluence_score"],
        "cost_pct": res.get("cost_pct", 0.0),
        "market_open": True,
        "opportunity_score": edge_score(avg_r, n, res["confluence_score"]) if proven else None,
        "generated_at": int(time.time()),
    }


def _sort_key(s: Dict[str, Any]):
    # Best picks first, then riskier ones, then the rest; inside each group proven first, best average R first.
    return (level_order((s.get("grade") or {}).get("level")), 1 if s["proven"] else 0,
            s["opportunity_score"] if s["opportunity_score"] is not None else -1e9)


def _grade_all(items: List[Dict[str, Any]]) -> None:
    for s in items:
        s["grade"] = grade(s, MIN_BACKTEST_TRADES)


def _journal_context() -> Dict[str, Any]:
    ctx: Dict[str, Any] = {}
    try:
        from rute_news_lens import RuteNewsLens
        regime = RuteNewsLens.evaluate_market_regime() or {}
        ctx["vix"] = regime.get("vix")
    except Exception:
        ctx["vix"] = None
    return ctx


def _journal_round(all_results: List[Dict[str, Any]], setups: List[Dict[str, Any]], ctx: Dict[str, Any]) -> None:
    try:
        price_map = {r["symbol"]: r["current_price"] for r in all_results if r.get("current_price")}
        TradeJournal.update_prices(price_map)
        for s in setups:
            mtf = s.get("mtf") or {}
            TradeJournal.log_setup(s, context={**ctx, "mtf_score": mtf.get("confluence_score")})
    except Exception as e:
        logger.error(f"Error updating trade journal: {e}")


def _pending(interval: str) -> Dict[str, Any]:
    """What a caller gets while its candle size waits for another scan to finish."""
    return {"timestamp": 0, "interval": interval, "pending": True, "scan_complete": False,
            "top_setups": [], "all_results": [], "total_assets_scanned": 0,
            "total_catalog_size": sum(len(a) for a in WATCHLIST.values()),
            "min_backtest_trades": MIN_BACKTEST_TRADES}


def _cached(interval: str) -> Optional[Dict[str, Any]]:
    with _SCAN_LOCK:
        snap = _SCANS.get(interval)
        return dict(snap) if snap else None


def _queue(interval: str) -> None:
    """Runs a scan of this candle size as soon as the one in progress is done."""
    with _SCAN_LOCK:
        if interval in _QUEUED:
            return
        _QUEUED.add(interval)

    def _wait_and_run():
        try:
            deadline = time.time() + 900
            while time.time() < deadline:
                if _start_scan(interval) is not None:
                    return
                time.sleep(0.5)
        except Exception as e:
            logger.error(f"Queued {interval} scan failed: {e}")
        finally:
            with _SCAN_LOCK:
                _QUEUED.discard(interval)
    threading.Thread(target=_wait_and_run, daemon=True).start()


def run_full_scan(interval: str = "1h") -> Dict[str, Any]:
    """
    Tiered Market Scanner:
    1. Scans core priority assets immediately for a fast first response.
    2. Scans the rest of the catalog in a background thread pool.
    Only one full scan runs at a time. While another runs, this returns the last scan of the
    same candle size, or a "pending" answer, and queues a fresh scan for when it is done.
    It never returns another candle size's setups.
    """
    out = _start_scan(interval)
    if out is not None:
        return out
    if _RUNNING["interval"] == interval:
        # A scan of this size is already running: wait for its first results on a cold start.
        deadline = time.time() + 120
        while time.time() < deadline and _cached(interval) is None and _RUNNING["interval"] == interval:
            time.sleep(0.25)
    else:
        _queue(interval)
    return _cached(interval) or _pending(interval)


def _start_scan(interval: str) -> Optional[Dict[str, Any]]:
    """Runs a full scan if none is running. Returns None when another scan holds the lock."""
    if not _RUN_LOCK.acquire(blocking=False):
        return None
    _RUNNING["interval"] = interval

    start_time = time.time()
    all_results: List[Dict[str, Any]] = []
    top_setups: List[Dict[str, Any]] = []
    results_lock = threading.Lock()

    all_assets = [asset for assets in WATCHLIST.values() for asset in assets]
    core_assets = [a for a in all_assets if a["symbol"] in CORE_PRIORITY_SYMBOLS]
    extended_assets = [a for a in all_assets if a["symbol"] not in CORE_PRIORITY_SYMBOLS]
    ctx = _journal_context()

    def _worker(asset):
        try:
            return scan_asset(asset["symbol"], asset, interval=interval, include_candles=False)
        except Exception as e:
            logger.error(f"Error scanning {asset.get('symbol')}: {e}")
            return None

    def _process_result(res):
        if not res or res.get("status") in ("insufficient_data", "bad_data"):
            return
        with results_lock:
            all_results.append(res)
            entry = build_top_setup(res)
            if entry:
                top_setups.append(entry)

    def _attach_mtf(items):
        for s in items:
            if s.get("mtf") is None:
                try:
                    s["mtf"] = get_mtf_matrix(s["symbol"])
                except Exception:
                    s["mtf"] = None

    def _publish(final: bool = False):
        global _LATEST_SCAN
        with results_lock:
            _grade_all(top_setups)             # again: timeframe data may have arrived
            top_setups.sort(key=_sort_key, reverse=True)
            snapshot_top = list(top_setups)
            snapshot_all = list(all_results)
        with _SCAN_LOCK:
            _SCANS[interval] = _LATEST_SCAN = {
                "timestamp": int(time.time()),
                "interval": interval,
                "scan_duration_sec": round(time.time() - start_time, 2),
                "total_assets_scanned": len(snapshot_all),
                "total_catalog_size": len(all_assets),
                "top_setups_count": len(snapshot_top),
                "proven_setups_count": sum(1 for s in snapshot_top if s["proven"]),
                "best_count": sum(1 for s in snapshot_top if (s.get("grade") or {}).get("level") == "best"),
                "riskier_count": sum(1 for s in snapshot_top if (s.get("grade") or {}).get("level") == "riskier"),
                "min_backtest_trades": MIN_BACKTEST_TRADES,
                "scan_complete": final,
                "top_setups": snapshot_top,
                "all_results": snapshot_all,
            }

    try:
        with ThreadPoolExecutor(max_workers=12) as executor:
            futures = [executor.submit(_worker, asset) for asset in core_assets]
            for f in as_completed(futures):
                _process_result(f.result())

        _grade_all(top_setups)
        top_setups.sort(key=_sort_key, reverse=True)
        _attach_mtf(top_setups[:5])
        _publish(final=not extended_assets)
        _journal_round(all_results, top_setups, ctx)
    except Exception:
        _RUNNING["interval"] = None
        _RUN_LOCK.release()
        raise

    def _bg_extended_worker():
        try:
            chunk_size = 15
            for i in range(0, len(extended_assets), chunk_size):
                # Give way only to a size a page asked for after this one (the keeper never interrupts).
                mine = _REQUESTED.get(interval, 0.0)
                waiting = {w for w in _QUEUED - {interval} if _REQUESTED.get(w, 0.0) > mine}
                if waiting:
                    # Someone is waiting for another candle size: give way. This size refreshes later.
                    logger.info(f"{interval} scan stopped early for a waiting {', '.join(sorted(waiting))} scan")
                    return
                chunk = extended_assets[i:i + chunk_size]
                with ThreadPoolExecutor(max_workers=8) as ex:
                    futs = [ex.submit(_worker, a) for a in chunk]
                    for f in as_completed(futs):
                        _process_result(f.result())
                with results_lock:
                    _grade_all(top_setups)
                    top_setups.sort(key=_sort_key, reverse=True)
                    first_five = top_setups[:5]
                _attach_mtf(first_five)
                _publish(final=False)
                time.sleep(0.15)  # politeness delay to avoid rate limits
            _publish(final=True)
            _journal_round(all_results, top_setups, ctx)
        finally:
            _RUNNING["interval"] = None
            _RUN_LOCK.release()

    threading.Thread(target=_bg_extended_worker, daemon=True).start()

    with _SCAN_LOCK:
        return dict(_SCANS[interval])


def get_latest_scan(interval: str = "1h", max_age: int = 60) -> Dict[str, Any]:
    """
    Fast non-blocking scan provider for one candle size.
    Returns the cached scan immediately and refreshes it in the background when older than max_age.
    """
    snap = _cached(interval)
    if snap is None:
        return run_full_scan(interval)
    if time.time() - snap.get("timestamp", 0) > max_age and _RUNNING["interval"] != interval:
        _queue(interval)
    return snap


def all_listed_setups() -> List[Dict[str, Any]]:
    """Every listed setup across candle sizes, newest scan first."""
    with _SCAN_LOCK:
        scans = list(_SCANS.values())
        if not any(sc is _LATEST_SCAN for sc in scans):
            scans.append(_LATEST_SCAN)
        scans.sort(key=lambda x: x.get("timestamp", 0), reverse=True)
        return [dict(st) for sc in scans for st in (sc.get("top_setups") or [])]


# ---------------------------------------------------------------
# Keeper: scans keep running with no page open, so auto mode, Telegram,
# the daily brief and the journal's forward test never sit on an old scan.
# ---------------------------------------------------------------

KEEPER_SECONDS = 30
RECENT_REQUEST_SECONDS = 15 * 60
_REQUESTED: Dict[str, float] = {}     # candle size -> when a page last asked for it


def note_request(interval: str, now: Optional[float] = None) -> None:
    _REQUESTED[interval] = time.time() if now is None else now


def keep_fresh_once(now: Optional[float] = None) -> None:
    """Refreshes the 1h scan, and any size a page asked for in the last 15 minutes, when they are stale."""
    now = time.time() if now is None else now
    sizes = {"1h"} | {iv for iv, t in list(_REQUESTED.items()) if now - t < RECENT_REQUEST_SECONDS}
    for iv in sorted(sizes):
        try:
            get_latest_scan(iv)        # returns at once; queues a background refresh when stale
        except Exception as e:
            logger.error(f"Keeper could not refresh the {iv} scan: {e}")


_KEEPER_STARTED = False


def start_keeper() -> None:
    global _KEEPER_STARTED
    if _KEEPER_STARTED:
        return
    _KEEPER_STARTED = True

    def _loop():
        while True:
            time.sleep(KEEPER_SECONDS)
            keep_fresh_once()
    threading.Thread(target=_loop, name="scan-keeper", daemon=True).start()
