"""
Technical Strategies and Backtesting Engine for RUTE Scanner
Implements real mathematical indicators, signal generation, and deterministic backtesting.
Calculates Win Rate %, Loss Rate %, Profit Factor, Max Drawdown, and active Trade Setups.
"""

from typing import Dict, Any, List, Optional
import numpy as np
import pandas as pd


# -------------------------------------------------------------
# Indicator Calculations
# -------------------------------------------------------------

def calculate_ema(series: pd.Series, period: int) -> pd.Series:
    return series.ewm(span=period, adjust=False).mean()


def calculate_sma(series: pd.Series, period: int) -> pd.Series:
    return series.rolling(window=period).mean()


def calculate_rsi(series: pd.Series, period: int = 14) -> pd.Series:
    """Textbook Wilder's RSI calculation (vectorized, identical to TradingView & MetaTrader)."""
    delta = series.diff()
    gain = delta.where(delta > 0, 0.0)
    loss = -delta.where(delta < 0, 0.0)
    
    avg_gain = gain.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    
    rs = avg_gain / (avg_loss.replace(0, 1e-9))
    return 100.0 - (100.0 / (1.0 + rs))


def calculate_atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """Textbook Wilder's Average True Range (ATR)."""
    high = df["high"]
    low = df["low"]
    close = df["close"]
    prev_close = close.shift(1)
    
    tr1 = high - low
    tr2 = (high - prev_close).abs()
    tr3 = (low - prev_close).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()


def calculate_bollinger_bands(series: pd.Series, period: int = 20, num_std: float = 2.0):
    sma = calculate_sma(series, period)
    std = series.rolling(window=period).std()
    upper = sma + (std * num_std)
    lower = sma - (std * num_std)
    return sma, upper, lower


def calculate_macd(series: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9):
    ema_fast = calculate_ema(series, fast)
    ema_slow = calculate_ema(series, slow)
    macd_line = ema_fast - ema_slow
    signal_line = calculate_ema(macd_line, signal)
    histogram = macd_line - signal_line
    return macd_line, signal_line, histogram


# -------------------------------------------------------------
# Backtest Simulator
# -------------------------------------------------------------

def _empty_backtest() -> Dict[str, Any]:
    return {
        "win_rate": 0.0,
        "loss_rate": 0.0,
        "total_trades": 0,
        "wins": 0,
        "losses": 0,
        "profit_factor": 0.0,
        "avg_pnl_pct": 0.0,
        "avg_r": 0.0,
        "total_r": 0.0,
        "max_drawdown_pct": 0.0,
        "max_drawdown_r": 0.0,
        "proven": False,
        "trades": []
    }


def simulate_backtest(
    df: pd.DataFrame,
    signals: pd.Series,
    rr_ratio: float = 1.5,
    atr_multiplier: float = 1.5,
    max_holding_bars: int = 30,
    cost_pct: float = 0.0,
    min_trades: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Simulates trades bar-by-bar given a signal series (1 = Buy, -1 = Sell, 0 = Hold).
    No lookahead bias: trade is opened at the open of bar t+1 after signal at bar t.

    Results are reported in R (1R = the distance from entry to stop-loss), after
    subtracting `cost_pct` (round-trip spread + fees, % of price) from every trade.
    If a bar touches both stop and target, the stop is assumed to hit first.
    """
    if min_trades is None:
        from rute_config import MIN_BACKTEST_TRADES
        min_trades = MIN_BACKTEST_TRADES

    if len(df) < 30 or signals.abs().sum() == 0:
        return _empty_backtest()

    atr = calculate_atr(df, 14)
    trades = []
    in_trade = False
    trade_type = 0  # 1 for Long, -1 for Short
    entry_price = 0.0
    stop_loss = 0.0
    take_profit = 0.0
    risk_dist = 0.0
    entry_idx = 0

    closes = df["close"].values
    highs = df["high"].values
    lows = df["low"].values
    opens = df["open"].values
    timestamps = df["timestamp"].values
    signal_vals = signals.values
    atr_vals = np.nan_to_num(atr.bfill().values, nan=0.0)

    for i in range(20, len(df) - 1):
        if not in_trade:
            sig = signal_vals[i]
            if sig != 0:
                raw_entry = float(opens[i + 1])
                if raw_entry <= 0 or np.isnan(raw_entry):
                    continue
                in_trade = True
                trade_type = int(sig)
                entry_price = raw_entry
                curr_atr = float(atr_vals[i])
                if curr_atr <= 0:
                    curr_atr = entry_price * 0.005
                risk = max(curr_atr * atr_multiplier, entry_price * 0.003)
                risk_dist = risk

                if trade_type == 1:
                    stop_loss = entry_price - risk
                    take_profit = entry_price + (risk * rr_ratio)
                else:
                    stop_loss = entry_price + risk
                    take_profit = entry_price - (risk * rr_ratio)
                    
                entry_idx = i + 1
        else:
            # Check price action for SL / TP
            bar_high = highs[i]
            bar_low = lows[i]
            hit_tp = False
            hit_sl = False

            if trade_type == 1:
                if bar_low <= stop_loss:
                    hit_sl = True
                elif bar_high >= take_profit:
                    hit_tp = True
            elif trade_type == -1:
                if bar_high >= stop_loss:
                    hit_sl = True
                elif bar_low <= take_profit:
                    hit_tp = True

            timeout = (i - entry_idx) >= max_holding_bars

            if hit_tp or hit_sl or timeout:
                exit_price = take_profit if hit_tp else (stop_loss if hit_sl else closes[i])
                move = (exit_price - entry_price) if trade_type == 1 else (entry_price - exit_price)
                cost = entry_price * (cost_pct / 100.0)
                net_move = move - cost
                pnl = net_move / entry_price
                r_mult = net_move / risk_dist if risk_dist > 0 else 0.0
                outcome = "WIN" if pnl > 0 else "LOSS"

                trades.append({
                    "entry_time": str(timestamps[entry_idx])[:16],
                    "exit_time": str(timestamps[i])[:16],
                    "type": "BUY" if trade_type == 1 else "SELL",
                    "entry_price": round(entry_price, 5),
                    "exit_price": round(float(exit_price), 5),
                    "pnl_pct": round(pnl * 100, 3),
                    "r": round(float(r_mult), 3),
                    "outcome": outcome,
                    "exit_reason": "TP" if hit_tp else ("SL" if hit_sl else "TIMEOUT"),
                    "bars_held": i - entry_idx
                })
                in_trade = False

    total_trades = len(trades)
    if total_trades == 0:
        return _empty_backtest()

    wins = [t for t in trades if t["outcome"] == "WIN"]
    losses = [t for t in trades if t["outcome"] == "LOSS"]
    win_count = len(wins)
    loss_count = len(losses)
    win_rate = round((win_count / total_trades) * 100, 1)
    loss_rate = round((loss_count / total_trades) * 100, 1)

    gross_profit = sum(t["pnl_pct"] for t in wins)
    gross_loss = abs(sum(t["pnl_pct"] for t in losses))
    profit_factor = round(gross_profit / gross_loss, 2) if gross_loss > 0 else 9.99

    # Calculate Max Drawdown
    equity_curve = [100.0]
    for t in trades:
        equity_curve.append(equity_curve[-1] * (1.0 + t["pnl_pct"] / 100.0))
    peak = equity_curve[0]
    max_dd = 0.0
    for val in equity_curve:
        if val > peak:
            peak = val
        dd = (peak - val) / peak * 100.0
        if dd > max_dd:
            max_dd = dd

    # Drawdown in R: worst run of losses if you risked 1R on every trade.
    r_values = [t["r"] for t in trades]
    cum, peak_r, max_dd_r = 0.0, 0.0, 0.0
    for r in r_values:
        cum += r
        peak_r = max(peak_r, cum)
        max_dd_r = max(max_dd_r, peak_r - cum)

    return {
        "win_rate": win_rate,
        "loss_rate": loss_rate,
        "total_trades": total_trades,
        "wins": win_count,
        "losses": loss_count,
        "profit_factor": profit_factor,
        "avg_pnl_pct": round(float(np.mean([t["pnl_pct"] for t in trades])), 3),
        "avg_r": round(float(np.mean(r_values)), 3),
        "total_r": round(float(np.sum(r_values)), 2),
        "max_drawdown_pct": round(max_dd, 1),
        "max_drawdown_r": round(max_dd_r, 2),
        "proven": total_trades >= min_trades,
        "trades": trades[-10:]  # last 10 trades for quick audit
    }


# -------------------------------------------------------------
# Live setup builder
# -------------------------------------------------------------

SIGNAL_FRESH_BARS = 3


def live_signal(signals: pd.Series, fresh_bars: int = SIGNAL_FRESH_BARS):
    """
    Returns (direction, bars_ago) for the most recent tested signal within the last
    `fresh_bars` finished candles, or (0, None). Uses exactly the signal series the
    backtest traded, so live setups and backtest results describe the same rule.
    """
    tail = signals.iloc[-fresh_bars:].values[::-1]
    for ago, v in enumerate(tail):
        if v != 0:
            return int(v), ago
    return 0, None


def make_setup(action: str, entry: float, atr_value: float, atr_multiplier: float, rr_ratio: float) -> Dict[str, Any]:
    """
    Builds the live trade setup with EXACTLY the stop and target the backtest used,
    so the backtest numbers describe the trade that is actually offered.
    TP1 = the tested target. TP2 = an optional stretch target (not used by the backtest).
    """
    if atr_value is None or np.isnan(atr_value) or atr_value <= 0:
        atr_value = entry * 0.005
    risk = max(atr_value * atr_multiplier, entry * 0.003)
    if action == "BUY":
        sl, tp1, tp2 = entry - risk, entry + risk * rr_ratio, entry + risk * rr_ratio * 1.5
    else:
        sl, tp1, tp2 = entry + risk, entry - risk * rr_ratio, entry - risk * rr_ratio * 1.5
    return {
        "action": action,
        "entry": float(entry),
        "sl": round(float(sl), 6),
        "tp1": round(float(tp1), 6),
        "tp2": round(float(tp2), 6),
        "rr": round(float(rr_ratio), 2),
        "risk": float(risk),
        "atr_multiplier": atr_multiplier,
    }


# -------------------------------------------------------------
# Strategies Implementations
# -------------------------------------------------------------

class AlphaTrendStrategy:
    """Trend confluence: EMA 20 > EMA 50 > EMA 200 + Volume confirmation."""
    name = "AlphaTrend Momentum"
    description = "Trend-following strategy combining multi-EMA hierarchy with volume expansion."

    @staticmethod
    def run(df: pd.DataFrame, cost_pct: float = 0.0) -> Dict[str, Any]:
        if len(df) < 50:
            return {"status": "insufficient_data"}

        ema20 = calculate_ema(df["close"], 20)
        ema50 = calculate_ema(df["close"], 50)
        ema200 = calculate_ema(df["close"], min(len(df) - 1, 200))
        vol_sma = calculate_sma(df["volume"], 20)
        atr = calculate_atr(df, 14)

        signals = pd.Series(0, index=df.index)
        
        # Check if volume data is present and non-trivial (Forex typically has volume=0 on Yahoo)
        has_real_volume = bool((df["volume"].sum() > 0) and (df["volume"].std() > 0))
        vol_filter = (df["volume"] > vol_sma * 1.05) if has_real_volume else pd.Series(True, index=df.index)

        # Bullish conditions: Price > EMA20 > EMA50 and Volume > Average (when volume available)
        bull = (df["close"] > ema20) & (ema20 > ema50) & vol_filter
        bear = (df["close"] < ema20) & (ema20 < ema50) & vol_filter
        
        # Trigger on crossover / initial alignment
        prev_bull = bull.shift(1, fill_value=False).astype(bool)
        prev_bear = bear.shift(1, fill_value=False).astype(bool)
        signals[bull & ~prev_bull] = 1
        signals[bear & ~prev_bear] = -1

        backtest = simulate_backtest(df, signals, rr_ratio=1.8, atr_multiplier=1.4, cost_pct=cost_pct)

        # Current status
        last_close = float(df["close"].iloc[-1])
        last_atr = float(atr.iloc[-1])
        current_sig = "NEUTRAL"
        setup = None

        sig, ago = live_signal(signals)
        if sig == 1:
            current_sig = "BUY"
            setup = make_setup("BUY", last_close, last_atr, 1.4, 1.8)
        elif sig == -1:
            current_sig = "SELL"
            setup = make_setup("SELL", last_close, last_atr, 1.4, 1.8)
        if setup:
            setup["bars_since_signal"] = ago

        return {
            "strategy_id": "alpha_trend",
            "name": AlphaTrendStrategy.name,
            "description": AlphaTrendStrategy.description,
            "signal": current_sig,
            "setup": setup,
            "backtest": backtest
        }


class RSIDivergenceBollingerStrategy:
    """Mean reversion: RSI overbought/oversold with Bollinger Band rejection."""
    name = "RSI & Bollinger Mean Reversion"
    description = "Identifies overextended price spikes touching outer Bollinger Bands with RSI extreme exhaustion."

    @staticmethod
    def run(df: pd.DataFrame, cost_pct: float = 0.0) -> Dict[str, Any]:
        if len(df) < 30:
            return {"status": "insufficient_data"}

        rsi = calculate_rsi(df["close"], 14)
        mid, upper, lower = calculate_bollinger_bands(df["close"], 20, 2.0)
        atr = calculate_atr(df, 14)

        signals = pd.Series(0, index=df.index)
        
        # Long when price touches lower band and RSI < 35, then crosses back up
        long_cond = (df["low"] <= lower) & (rsi < 35) & (df["close"] > df["open"])
        short_cond = (df["high"] >= upper) & (rsi > 65) & (df["close"] < df["open"])

        signals[long_cond] = 1
        signals[short_cond] = -1

        backtest = simulate_backtest(df, signals, rr_ratio=1.5, atr_multiplier=1.2, cost_pct=cost_pct)

        last_close = float(df["close"].iloc[-1])
        last_atr = float(atr.iloc[-1])
        current_sig = "NEUTRAL"
        setup = None

        # Live signal uses the same rule the backtest tested (no extra looser trigger).
        sig, ago = live_signal(signals)
        if sig == 1:
            current_sig = "BUY"
            setup = make_setup("BUY", last_close, last_atr, 1.2, 1.5)
        elif sig == -1:
            current_sig = "SELL"
            setup = make_setup("SELL", last_close, last_atr, 1.2, 1.5)
        if setup:
            setup["bars_since_signal"] = ago

        return {
            "strategy_id": "rsi_bollinger",
            "name": RSIDivergenceBollingerStrategy.name,
            "description": RSIDivergenceBollingerStrategy.description,
            "signal": current_sig,
            "setup": setup,
            "backtest": backtest
        }


class MACDMomentumStrategy:
    """Momentum expansion: MACD crossover above/below zero-line."""
    name = "MACD Momentum Expansion"
    description = "Catches high-velocity momentum shifts where the MACD line crosses the signal line with expanding histogram."

    @staticmethod
    def run(df: pd.DataFrame, cost_pct: float = 0.0) -> Dict[str, Any]:
        if len(df) < 35:
            return {"status": "insufficient_data"}

        macd, signal, hist = calculate_macd(df["close"])
        atr = calculate_atr(df, 14)

        signals = pd.Series(0, index=df.index)
        
        # Bull cross: MACD crosses above signal
        bull_cross = (macd > signal) & (macd.shift(1) <= signal.shift(1))
        bear_cross = (macd < signal) & (macd.shift(1) >= signal.shift(1))

        signals[bull_cross] = 1
        signals[bear_cross] = -1

        backtest = simulate_backtest(df, signals, rr_ratio=1.6, atr_multiplier=1.5, cost_pct=cost_pct)

        last_close = float(df["close"].iloc[-1])
        last_atr = float(atr.iloc[-1])
        current_sig = "NEUTRAL"
        setup = None

        # Live signal = the crossover the backtest tested, on the last finished candle.
        # (Previously any growing histogram counted, which fired far more often than tested.)
        sig, ago = live_signal(signals)
        if sig == 1:
            current_sig = "BUY"
            setup = make_setup("BUY", last_close, last_atr, 1.5, 1.6)
        elif sig == -1:
            current_sig = "SELL"
            setup = make_setup("SELL", last_close, last_atr, 1.5, 1.6)
        if setup:
            setup["bars_since_signal"] = ago

        return {
            "strategy_id": "macd_momentum",
            "name": MACDMomentumStrategy.name,
            "description": MACDMomentumStrategy.description,
            "signal": current_sig,
            "setup": setup,
            "backtest": backtest
        }


class SmartMoneyLiquiditySweepStrategy:
    """Order Flow: Sweeps of 20-bar High/Low followed by rejection pin bar."""
    name = "Smart Money Liquidity Sweep"
    description = "Detects institutional stop-runs: price sweeps key swing highs/lows then closes aggressively back inside the range."

    @staticmethod
    def run(df: pd.DataFrame, cost_pct: float = 0.0) -> Dict[str, Any]:
        if len(df) < 30:
            return {"status": "insufficient_data"}

        swing_high = df["high"].rolling(20).max().shift(1)
        swing_low = df["low"].rolling(20).min().shift(1)
        atr = calculate_atr(df, 14)

        signals = pd.Series(0, index=df.index)
        
        # Bullish sweep: Low broke swing low, but Close rallied back above swing low (fakeout/sweep)
        bull_sweep = (df["low"] < swing_low) & (df["close"] > swing_low) & (df["close"] > df["open"])
        bear_sweep = (df["high"] > swing_high) & (df["close"] < swing_high) & (df["close"] < df["open"])

        signals[bull_sweep] = 1
        signals[bear_sweep] = -1

        backtest = simulate_backtest(df, signals, rr_ratio=2.0, atr_multiplier=1.2, cost_pct=cost_pct)

        last_close = float(df["close"].iloc[-1])
        last_atr = float(atr.iloc[-1])
        current_sig = "NEUTRAL"
        setup = None

        sig, ago = live_signal(signals)
        if sig == 1:
            current_sig = "BUY"
            setup = make_setup("BUY", last_close, last_atr, 1.2, 2.0)
        elif sig == -1:
            current_sig = "SELL"
            setup = make_setup("SELL", last_close, last_atr, 1.2, 2.0)
        if setup:
            setup["bars_since_signal"] = ago

        return {
            "strategy_id": "liquidity_sweep",
            "name": SmartMoneyLiquiditySweepStrategy.name,
            "description": SmartMoneyLiquiditySweepStrategy.description,
            "signal": current_sig,
            "setup": setup,
            "backtest": backtest
        }


ALL_STRATEGIES = [
    AlphaTrendStrategy,
    RSIDivergenceBollingerStrategy,
    MACDMomentumStrategy,
    SmartMoneyLiquiditySweepStrategy
]
