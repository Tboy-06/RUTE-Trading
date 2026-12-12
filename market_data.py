"""
Market Data Provider for RUTE Scanner
100% Real, Authentic Live Market Feeds across Forex, Crypto, Commodities, and Equities.
Zero synthetic data, zero randomized numbers.
Uses direct Yahoo Finance JSON Chart endpoints with yfinance and Binance REST APIs.
"""

import time
import logging
import threading
import warnings
from typing import Optional, Dict, Any, List
import requests
import pandas as pd
import numpy as np

warnings.simplefilter(action="ignore")
logger = logging.getLogger("market_data")

from market_catalog import MASTER_WATCHLIST, CORE_PRIORITY_SYMBOLS

# Real Asset Catalog (Top 100 Stocks, Top 100 Crypto, Top 60+ Forex & Commodities)
WATCHLIST = MASTER_WATCHLIST

_CACHE: Dict[str, tuple[float, pd.DataFrame]] = {}
_CACHE_LOCK = threading.Lock()
CACHE_TTL_SECONDS = 45  # default cache
# Long histories barely change between scans; refetching them every minute only
# invites rate limits. Fresh prices for trading come from get_live_price().
CACHE_TTL_BY_INTERVAL = {"1m": 15, "5m": 30, "15m": 60, "30m": 120, "1h": 300, "2h": 300, "4h": 600, "1d": 1800}


def _fetch_direct_yahoo(symbol: str, interval: str = "1h", range_period: str = "1mo",
                        min_rows: int = 11) -> Optional[pd.DataFrame]:
    """Fetches real raw candles directly from Yahoo Finance v8 chart JSON API.
    Answers shorter than min_rows count as failed (history needs many candles, the live chart a few)."""
    try:
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?interval={interval}&range={range_period}"
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
        resp = requests.get(url, headers=headers, timeout=6)
        if resp.status_code == 200:
            res_json = resp.json()
            chart = res_json.get("chart", {}).get("result", [])
            if not chart:
                return None
            data = chart[0]
            timestamps = data.get("timestamp", [])
            quote = data.get("indicators", {}).get("quote", [{}])[0]
            opens = quote.get("open", [])
            highs = quote.get("high", [])
            lows = quote.get("low", [])
            closes = quote.get("close", [])
            volumes = quote.get("volume", [])

            if not timestamps or not closes:
                return None

            df = pd.DataFrame({
                "timestamp": pd.to_datetime(timestamps, unit="s"),
                "open": opens,
                "high": highs,
                "low": lows,
                "close": closes,
                "volume": volumes
            }).dropna()

            for col in ["open", "high", "low", "close", "volume"]:
                df[col] = df[col].astype(float)

            return df if len(df) >= min_rows else None
    except Exception as e:
        logger.warning(f"Direct Yahoo fetch failed for {symbol}: {e}")
    return None


# Scanning uses 15m/1h/4h/1d; the chart also offers 1m, 5m, 30m and 2h, like TradingView.
INTERVAL_SECONDS = {"1m": 60, "5m": 300, "15m": 900, "30m": 1800, "1h": 3600, "2h": 7200, "4h": 14400, "1d": 86400}
# Yahoo has no 2h or 4h candles: those are built from 1h.
YAHOO_BUILT_FROM_1H = {"2h", "4h"}
_PERIOD_DAYS = {"1d": 1, "5d": 5, "1mo": 30, "3mo": 91, "6mo": 182, "1y": 365, "2y": 730}


def bars_for_period(interval: str, period: str) -> int:
    """How many candles of `interval` cover `period` (24/7 market)."""
    days = _PERIOD_DAYS.get(period, 30)
    secs = INTERVAL_SECONDS.get(interval, 3600)
    return max(50, int(days * 86400 / secs))


# Pairs Binance answered "Invalid symbol" for (Kaspa, custom coins): asking again only wastes a request.
_NOT_ON_BINANCE: set = set()


def _fetch_from_binance(binance_symbol: str, interval: str = "1h", bars: int = 250) -> Optional[pd.DataFrame]:
    """Fetches crypto OHLCV bars from the Binance public API, paging back for long histories."""
    if binance_symbol in _NOT_ON_BINANCE:
        return None
    bi_interval = interval if interval in INTERVAL_SECONDS else "1h"   # Binance names them the same way
    bars = max(1, min(int(bars), 5000))
    frames: List[pd.DataFrame] = []
    end_time: Optional[int] = None
    remaining = bars
    try:
        while remaining > 0:
            limit = min(1000, remaining)
            url = f"https://api.binance.com/api/v3/klines?symbol={binance_symbol}&interval={bi_interval}&limit={limit}"
            if end_time is not None:
                url += f"&endTime={end_time}"
            resp = requests.get(url, timeout=6)
            if resp.status_code != 200:
                if resp.status_code == 400 and _invalid_symbol(resp):
                    _NOT_ON_BINANCE.add(binance_symbol)
                break
            data = resp.json()
            if not data:
                break
            df = pd.DataFrame(data, columns=[
                "open_time", "open", "high", "low", "close", "volume",
                "close_time", "quote_volume", "count", "taker_buy_volume",
                "taker_buy_quote_volume", "ignore"
            ])
            frames.append(df)
            remaining -= len(df)
            if len(df) < limit:
                break
            end_time = int(df["open_time"].iloc[0]) - 1
    except Exception as e:
        logger.warning(f"Binance live fetch failed for {binance_symbol}: {e}")

    if not frames:
        return None
    df = pd.concat(frames[::-1], ignore_index=True).drop_duplicates(subset="open_time")
    df = df.sort_values("open_time").reset_index(drop=True)
    df["timestamp"] = pd.to_datetime(df["open_time"], unit="ms")
    for col in ["open", "high", "low", "close", "volume"]:
        df[col] = df[col].astype(float)
    return df[["timestamp", "open", "high", "low", "close", "volume"]]


def _invalid_symbol(resp) -> bool:
    try:
        return resp.json().get("code") == -1121
    except Exception:
        return False


def resample_ohlcv(df: pd.DataFrame, rule: str) -> pd.DataFrame:
    """Builds bigger candles (e.g. 4h from 1h)."""
    if df is None or len(df) == 0:
        return df
    out = (
        df.set_index("timestamp")
        .resample(rule, label="left", closed="left")
        .agg({"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"})
        .dropna()
        .reset_index()
    )
    return out


def drop_unclosed_bar(df: pd.DataFrame, interval: str, now_ts: Optional[float] = None) -> pd.DataFrame:
    """
    Removes the last candle if it is still forming.
    Signals must come from finished candles, otherwise they flicker on and off
    before the candle closes (the backtest only ever sees finished candles).
    """
    if df is None or len(df) == 0:
        return df
    secs = INTERVAL_SECONDS.get(interval)
    if not secs:
        return df
    now_ts = time.time() if now_ts is None else now_ts
    last_open = pd.Timestamp(df["timestamp"].iloc[-1])
    if last_open.tzinfo is None:
        last_open = last_open.tz_localize("UTC")
    if last_open.timestamp() + secs > now_ts:
        return df.iloc[:-1].reset_index(drop=True)
    return df


def get_market_candles(symbol: str, interval: str = "1h", period: str = "1mo") -> pd.DataFrame:
    """
    Fetch genuine, real-time historical market candles.
    100% real data from exchanges and financial providers.
    Thread-safe with lightning-fast Binance routing for crypto.
    """
    cache_key = f"{symbol}_{interval}_{period}"
    now = time.time()
    ttl = CACHE_TTL_BY_INTERVAL.get(interval, CACHE_TTL_SECONDS) if period not in ("1d", "5d") else CACHE_TTL_SECONDS

    with _CACHE_LOCK:
        if cache_key in _CACHE:
            cached_time, cached_df = _CACHE[cache_key]
            if now - cached_time < ttl:
                return cached_df.copy()

    # 1. Fast Path for Crypto: Query Binance directly first (50x faster, zero rate limits)
    is_crypto = "-USD" in symbol or any(symbol in [item["symbol"] for item in WATCHLIST.get("Crypto", [])] for cat in [WATCHLIST])
    crypto_entry = next((item for cat in WATCHLIST.values() for item in cat if item.get("symbol") == symbol and "binance" in item), None)
    
    binance_sym = None
    if crypto_entry:
        binance_sym = crypto_entry["binance"]
    elif is_crypto and symbol.endswith("-USD"):
        base = symbol.split("-")[0]
        # Remove any trailing coinmarketcap numeric IDs e.g. SUI20947 -> SUI
        import re
        clean_base = re.sub(r"\d+$", "", base)
        binance_sym = f"{clean_base}USDT"

    if binance_sym:
        b_df = _fetch_from_binance(binance_sym, interval=interval, bars=bars_for_period(interval, period))
        if b_df is not None and len(b_df) >= 20:
            with _CACHE_LOCK:
                _CACHE[cache_key] = (now, b_df)
            return b_df

    # 2. Primary for Stocks, Forex & Commodities: Direct Yahoo Finance live JSON API.
    # Yahoo has no 4h candles, so 4h is built from 1h.
    yahoo_interval = "1h" if interval in YAHOO_BUILT_FROM_1H else interval
    direct_df = _fetch_direct_yahoo(symbol, interval=yahoo_interval, range_period=period)
    if direct_df is not None and interval in YAHOO_BUILT_FROM_1H:
        direct_df = resample_ohlcv(direct_df, interval)
    if direct_df is not None and len(direct_df) >= 20:
        with _CACHE_LOCK:
            _CACHE[cache_key] = (now, direct_df)
        return direct_df

    # 3. Tertiary: yfinance library fallback
    try:
        import yfinance as yf
        ticker = yf.Ticker(symbol)
        df = ticker.history(interval=yahoo_interval, period=period)
        if df is not None and len(df) >= 20:
            df = df.reset_index()
            date_col = "Datetime" if "Datetime" in df.columns else "Date"
            df = df.rename(columns={
                date_col: "timestamp",
                "Open": "open",
                "High": "high",
                "Low": "low",
                "Close": "close",
                "Volume": "volume"
            })
            df = df[["timestamp", "open", "high", "low", "close", "volume"]]
            df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True).dt.tz_localize(None)
            if interval in YAHOO_BUILT_FROM_1H:
                df = resample_ohlcv(df, interval)
            with _CACHE_LOCK:
                _CACHE[cache_key] = (now, df)
            return df
    except Exception as e:
        logger.warning(f"yfinance fallback failed for {symbol}: {e}")

    logger.error(f"Real market data currently unreachable for {symbol}")
    return pd.DataFrame(columns=["timestamp", "open", "high", "low", "close", "volume"])


# Shortest Yahoo range that still holds the last few candles of each timeframe.
_RECENT_YAHOO_RANGE = {"1m": "1d", "5m": "1d", "15m": "5d", "30m": "5d", "1h": "5d", "2h": "5d", "4h": "1mo", "1d": "5d"}
RECENT_TTL_BINANCE = 4     # seconds: Binance is real time and has generous limits
RECENT_TTL_YAHOO = 10


def get_recent_candles(symbol: str, interval: str, bars: int = 3) -> pd.DataFrame:
    """
    The last few candles, the newest one still forming, for the live chart.
    Cached a few seconds so several open pages do not multiply the requests.
    """
    cache_key = f"recent_{symbol}_{interval}_{bars}"
    now = time.time()
    binance_sym = _binance_symbol_for(symbol)
    ttl = RECENT_TTL_BINANCE if binance_sym else RECENT_TTL_YAHOO
    with _CACHE_LOCK:
        hit = _CACHE.get(cache_key)
        if hit and now - hit[0] < ttl:
            return hit[1].copy()
    df = None
    if binance_sym:
        df = _fetch_from_binance(binance_sym, interval=interval, bars=bars)
    if df is None or len(df) == 0:
        yahoo_interval = "1h" if interval in YAHOO_BUILT_FROM_1H else interval
        df = _fetch_direct_yahoo(symbol, interval=yahoo_interval, range_period=_RECENT_YAHOO_RANGE.get(interval, "5d"),
                                 min_rows=1)
        if df is not None and interval in YAHOO_BUILT_FROM_1H:
            df = resample_ohlcv(df, interval)
    if df is None or len(df) == 0:
        return pd.DataFrame(columns=["timestamp", "open", "high", "low", "close", "volume"])
    df = df.tail(bars).reset_index(drop=True)
    with _CACHE_LOCK:
        _CACHE[cache_key] = (now, df)
    return df.copy()


_LIVE_CACHE: Dict[str, tuple[float, float]] = {}
LIVE_PRICE_TTL = 10  # seconds


def _binance_symbol_for(symbol: str) -> Optional[str]:
    entry = next((item for cat in WATCHLIST.values() for item in cat
                  if item.get("symbol") == symbol and "binance" in item), None)
    if entry:
        return entry["binance"]
    if symbol.endswith("-USD"):
        import re
        return f"{re.sub(r'[0-9]+$', '', symbol.split('-')[0])}USDT"
    return None


def get_live_price(symbol: str) -> float:
    """
    Fresh price for trading decisions (cached for 10 seconds only).
    Crypto: Binance ticker. Everything else: Yahoo's latest 1-minute candle.
    Returns 0.0 when no price is available.
    """
    now = time.time()
    with _CACHE_LOCK:
        hit = _LIVE_CACHE.get(symbol)
        if hit and now - hit[0] < LIVE_PRICE_TTL:
            return hit[1]

    price = 0.0
    bsym = _binance_symbol_for(symbol)
    if bsym and bsym not in _NOT_ON_BINANCE:
        try:
            r = requests.get(f"https://api.binance.com/api/v3/ticker/price?symbol={bsym}", timeout=5)
            if r.status_code == 200:
                price = float(r.json().get("price", 0.0))
        except Exception as e:
            logger.warning(f"Binance live price failed for {bsym}: {e}")
    if price <= 0:
        df = _fetch_direct_yahoo(symbol, interval="1m", range_period="1d", min_rows=1)
        if df is not None and len(df) > 0:
            price = float(df["close"].iloc[-1])
    if price <= 0:
        price = get_current_price(symbol)

    if price > 0:
        with _CACHE_LOCK:
            _LIVE_CACHE[symbol] = (now, price)
    return price


def get_current_price(symbol: str) -> float:
    """Returns the latest real price for symbol."""
    df = get_market_candles(symbol, interval="15m", period="5d")
    if len(df) > 0:
        return float(df["close"].iloc[-1])
    return 0.0
