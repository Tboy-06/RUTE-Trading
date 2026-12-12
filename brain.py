"""
RUTE brain (Phase 7): a small model that learns from RUTE's own forward-tested
journal which listed setups tend to work out.

Honesty rules, enforced in code:
- It does nothing until there are MIN_SAMPLES (300) closed setups.
- It is tested walk-forward: always trained on the past, scored on the next,
  unseen block of time, never the other way round.
- It switches on only if, on those unseen blocks, the setups it would take
  average clearly more R than simply taking every setup ("the baseline"):
  by at least MIN_IMPROVEMENT_R and by more than two standard errors, and
  with a positive average itself.
- Its output is advice (TAKE / SMALLER / SKIP). It never blocks a trade on
  its own; auto mode can be told to require TAKE.

The model is a plain logistic regression on features that exist both in the
journal and on a live setup, so it cannot peek at anything it would not know
at decision time.
"""

import json
import math
import os
import threading
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import numpy as np

from rute_config import DATA_DIR

MIN_SAMPLES = 300
MIN_IMPROVEMENT_R = 0.05
MIN_TAKE_SHARE = 0.2
N_FOLDS = 5
TAKE_ABOVE_R = 0.10        # expected R above this -> TAKE; between 0 and this -> SMALLER

TYPES = ["crypto", "forex", "stock", "index", "commodity"]
STRATEGIES = ["alpha_trend", "rsi_bollinger", "macd_momentum", "liquidity_sweep"]

_lock = threading.Lock()
_MODEL: Optional[Dict[str, Any]] = None
_REPORT: Dict[str, Any] = {"status": "not_trained"}


def model_dir() -> str:
    d = os.path.join(os.environ.get("RUTE_DATA_DIR") or DATA_DIR, "brain_models")
    os.makedirs(d, exist_ok=True)
    return d


def model_path() -> str:
    return os.path.join(model_dir(), "brain.joblib")


def report_path() -> str:
    return os.path.join(model_dir(), "brain_report.json")


# ---------------------------------------------------------------
# Features (same for a journal row and a live setup)
# ---------------------------------------------------------------

def _f(v, default=0.0) -> float:
    try:
        x = float(v)
        return x if math.isfinite(x) else default
    except (TypeError, ValueError):
        return default


def features(src: Dict[str, Any]) -> Dict[str, float]:
    """Accepts a journal row (market_type, backtest_trades, hour_utc...) or a live
    setup from the scanner (type, total_trades, generated_at...)."""
    mtype = (src.get("market_type") or src.get("type") or "").lower()
    strat = src.get("strategy_id") or ""
    trades = src.get("backtest_trades", src.get("total_trades"))
    if src.get("hour_utc") is not None:
        hour, weekday = _f(src.get("hour_utc")), _f(src.get("weekday"))
    else:
        ts = src.get("generated_at") or src.get("timestamp") or time.time()
        dt = datetime.fromtimestamp(float(ts), tz=timezone.utc)
        hour, weekday = float(dt.hour), float(dt.weekday())
    out: Dict[str, float] = {}
    for t in TYPES:
        out[f"type_{t}"] = 1.0 if mtype == t else 0.0
    for s in STRATEGIES:
        out[f"strat_{s}"] = 1.0 if strat == s else 0.0
    out["is_buy"] = 1.0 if src.get("action") == "BUY" else 0.0
    out["rr"] = _f(src.get("rr"), 1.5)
    out["avg_r"] = _f(src.get("avg_r"))
    out["log_trades"] = math.log1p(max(0.0, _f(trades)))
    out["proven"] = 1.0 if src.get("proven") else 0.0
    out["bars_since_signal"] = _f(src.get("bars_since_signal"))
    out["cost_pct"] = _f(src.get("cost_pct"))
    out["confluence"] = _f(src.get("confluence_score"), 50.0) / 100.0
    out["hour_utc"] = hour / 23.0
    out["weekday"] = weekday / 6.0
    return out


def _matrix(rows: List[Dict[str, Any]]) -> np.ndarray:
    return np.array([list(features(r).values()) for r in rows], dtype=float)


# ---------------------------------------------------------------
# Training and walk-forward test
# ---------------------------------------------------------------

def _fit(X: np.ndarray, r: np.ndarray) -> Optional[Dict[str, Any]]:
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    y = (r > 0).astype(int)
    if y.min() == y.max():
        return None
    try:  # scikit-learn >= 1.10 names regularisation strength `alpha` (= 1 / C)
        lr = LogisticRegression(alpha=2.0, max_iter=1000)
    except TypeError:
        lr = LogisticRegression(C=0.5, max_iter=1000)
    clf = make_pipeline(StandardScaler(), lr)
    clf.fit(X, y)
    wins, losses = r[r > 0], r[r <= 0]
    return {"clf": clf,
            "avg_win_r": float(wins.mean()) if len(wins) else 1.0,
            "avg_loss_r": float(-losses.mean()) if len(losses) else 1.0}


def _expected_r(model: Dict[str, Any], X: np.ndarray) -> np.ndarray:
    p = model["clf"].predict_proba(X)[:, 1]
    return p * model["avg_win_r"] - (1 - p) * model["avg_loss_r"], p


def walk_forward(rows: List[Dict[str, Any]], n_folds: int = N_FOLDS) -> Dict[str, Any]:
    rows = sorted(rows, key=lambda r: r.get("timestamp") or 0)
    X = _matrix(rows)
    r = np.array([_f(x.get("r_result")) for x in rows])
    chunks = np.array_split(np.arange(len(rows)), n_folds + 1)
    folds, taken_r, all_r = [], [], []
    for k in range(1, n_folds + 1):
        train_idx = np.concatenate(chunks[:k])
        test_idx = chunks[k]
        model = _fit(X[train_idx], r[train_idx])
        if model is None or len(test_idx) == 0:
            continue
        exp_r, _ = _expected_r(model, X[test_idx])
        take = exp_r > 0
        taken_r.extend(r[test_idx][take].tolist())
        all_r.extend(r[test_idx].tolist())
        folds.append({
            "train_rows": int(len(train_idx)), "test_rows": int(len(test_idx)),
            "train_last_ts": int(rows[train_idx[-1]].get("timestamp") or 0),
            "test_first_ts": int(rows[test_idx[0]].get("timestamp") or 0),
            "baseline_avg_r": round(float(r[test_idx].mean()), 3),
            "brain_avg_r": round(float(r[test_idx][take].mean()), 3) if take.any() else None,
            "brain_took": int(take.sum()),
        })
    taken = np.array(taken_r)
    base = np.array(all_r)
    out = {"folds": folds, "tested_rows": int(len(base)), "brain_took": int(len(taken))}
    if len(base) == 0:
        return {**out, "baseline_avg_r": 0.0, "brain_avg_r": 0.0, "beats_baseline": False}
    base_avg = float(base.mean())
    brain_avg = float(taken.mean()) if len(taken) else float("-inf")
    se = float(taken.std(ddof=1) / math.sqrt(len(taken))) if len(taken) > 1 else float("inf")
    needed = max(MIN_IMPROVEMENT_R, 2 * se)
    beats = (len(taken) >= MIN_TAKE_SHARE * len(base) and brain_avg > 0 and brain_avg - base_avg >= needed)
    return {**out,
            "baseline_avg_r": round(base_avg, 3), "baseline_total_r": round(float(base.sum()), 2),
            "brain_avg_r": round(brain_avg, 3) if len(taken) else None,
            "brain_total_r": round(float(taken.sum()), 2),
            "improvement_needed_r": round(needed, 3), "beats_baseline": bool(beats)}


def train(rows: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """Trains, tests walk-forward, and switches the brain on only if it earns it."""
    global _MODEL, _REPORT
    if rows is None:
        from trade_journal import TradeJournal
        rows = TradeJournal.closed_rows()
    rows = [r for r in rows if r.get("r_result") is not None]
    report: Dict[str, Any] = {"trained_at": int(time.time()), "samples": len(rows), "min_samples": MIN_SAMPLES}
    if len(rows) < MIN_SAMPLES:
        report.update(status="not_enough_data",
                      message=f"{len(rows)} closed setups so far; the brain needs {MIN_SAMPLES}.")
        _set(None, report)
        return report
    wf = walk_forward(rows)
    report.update(wf)
    if not wf["beats_baseline"]:
        report.update(status="no_better_than_baseline",
                      message="On data it never saw, the brain did not clearly beat taking every setup, "
                              "so it stays off.")
        _set(None, report)
        return report
    rows_sorted = sorted(rows, key=lambda r: r.get("timestamp") or 0)
    model = _fit(_matrix(rows_sorted), np.array([_f(x.get("r_result")) for x in rows_sorted]))
    report.update(status="active",
                  message=f"Brain on: picked setups averaged {wf['brain_avg_r']:+.2f}R vs "
                          f"{wf['baseline_avg_r']:+.2f}R for taking everything (unseen data).")
    _set(model, report)
    _save(model, report)
    return report


def _set(model, report) -> None:
    global _MODEL, _REPORT
    with _lock:
        _MODEL, _REPORT = model, report
    if model is None:
        try:
            if os.path.exists(model_path()):
                os.remove(model_path())
        except OSError:
            pass
        _write_report(report)


def _write_report(report) -> None:
    try:
        with open(report_path(), "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2)
    except OSError:
        pass


def _save(model, report) -> None:
    import joblib
    joblib.dump(model, model_path())
    _write_report(report)


def load() -> None:
    """Loads the saved model (if the last training switched the brain on)."""
    global _MODEL, _REPORT
    try:
        with open(report_path(), encoding="utf-8") as fh:
            report = json.load(fh)
    except (OSError, ValueError):
        return
    model = None
    if report.get("status") == "active" and os.path.exists(model_path()):
        import joblib
        model = joblib.load(model_path())
    with _lock:
        _MODEL, _REPORT = model, report


def reset() -> None:
    _set(None, {"status": "not_trained"})


def status() -> Dict[str, Any]:
    with _lock:
        return dict(_REPORT)


# ---------------------------------------------------------------
# Advice
# ---------------------------------------------------------------

def advise(setup: Dict[str, Any], extra: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
    with _lock:
        model = _MODEL
    if model is None:
        return None
    exp, p = _expected_r(model, _matrix([setup]))
    exp_r, p_win = float(exp[0]), float(p[0])
    if exp_r > TAKE_ABOVE_R:
        verdict, msg = "TAKE", "Setups like this have worked out in RUTE's own record."
    elif exp_r > 0:
        verdict, msg = "SMALLER", "Only a slight edge for setups like this; consider a smaller size."
    else:
        verdict, msg = "SKIP", "Setups like this have mostly lost in RUTE's own record."
    return {"verdict": verdict, "p_win": round(p_win, 3), "expected_r": round(exp_r, 3),
            "message": f"{msg} (estimated win chance {p_win:.0%}, expected {exp_r:+.2f}R)"}


_started = False


def start(retrain_hours: int = 24) -> None:
    """Loads the saved brain and retrains it once a day in the background."""
    global _started
    if _started:
        return
    _started = True
    load()

    def loop():
        while True:
            try:
                train()
            except Exception:
                pass
            time.sleep(retrain_hours * 3600)

    threading.Thread(target=loop, name="brain", daemon=True).start()
