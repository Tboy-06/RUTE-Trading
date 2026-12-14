"""
RUTE Scanner & Strategy Testing Server
FastAPI Web Server binding to 0.0.0.0:8080.
Provides REST APIs for mobile and desktop web browsers with zero desktop MT5 popups.
"""

import os
import socket
import logging
from typing import Optional
from fastapi import Depends, FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect

import rute_db
from deps import current_user
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from scanner import run_full_scan, get_latest_scan, scan_asset
from market_data import WATCHLIST, get_current_price
from rute_pulse import RutePulse
from rute_news_lens import RuteNewsLens
from rute_connect import RuteConnect
from rute_visuals import RuteVisuals
import tunnel_manager
from mtf_engine import get_mtf_matrix
from trade_journal import TradeJournal

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("server")

from contextlib import asynccontextmanager


@asynccontextmanager
async def lifespan(app_: FastAPI):
    """Pre-warms the market scan in the background and starts the paper-trade monitor."""
    import threading
    import paper_engine as _pe
    threading.Thread(target=run_full_scan, daemon=True).start()
    import scanner
    scanner.start_keeper()   # keeps scanning with no page open (auto mode, Telegram, journal)
    _pe.start_monitor()
    import auto_trader
    import notifier
    notifier.start()
    auto_trader.start()
    import brain
    brain.start()
    import daily_brief
    import telegram_bot
    daily_brief.start()
    telegram_bot.start()
    yield


app = FastAPI(title="RUTE Trade Scanner & Strategy Tester", version="2.0", lifespan=lifespan)

# The dashboard is served from this same server, so no cross-site access is needed.
# (The old allow-all CORS rule would let any website read your account once logins exist.)

import auth
import auth_api
import trading_api
import paper_engine
from fastapi import Request
from fastapi.responses import RedirectResponse

app.include_router(auth_api.router)
app.include_router(trading_api.router)
import broker_api
app.include_router(broker_api.router)
import lab_api
app.include_router(lab_api.router)
import insights_api
app.include_router(insights_api.router)

# Pages anyone may load (they contain no data; the data comes from the protected API).
PUBLIC_PATHS = {"/login.html", "/auth.js", "/rute.css", "/favicon.ico"}
ADMIN_PREFIXES = ("/api/tunnel", "/api/admin")
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


@app.middleware("http")
async def require_login(request: Request, call_next):
    path = request.url.path
    request.state.user = auth.user_for_token(request.cookies.get(auth.SESSION_COOKIE))
    user = request.state.user

    if path.startswith("/api/"):
        # Other websites cannot add custom headers without CORS, so this stops cross-site form tricks.
        if request.method in UNSAFE_METHODS and request.headers.get("x-rute") != "1":
            return JSONResponse({"detail": "Missing X-RUTE header"}, status_code=403)
        if not path.startswith("/api/auth/"):
            if not user:
                return JSONResponse({"detail": "Please log in."}, status_code=401)
            if path.startswith(ADMIN_PREFIXES) and not user.get("is_admin"):
                return JSONResponse({"detail": "Admins only."}, status_code=403)
    elif path not in PUBLIC_PATHS and not user:
        if path in ("/", "/index.html"):
            return RedirectResponse("/login.html", status_code=303)
        return JSONResponse({"detail": "Please log in."}, status_code=401)

    response = await call_next(request)
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    if not path.startswith("/api/"):
        # Pages and scripts: the browser checks for a newer copy each time (a cheap 304 when unchanged),
        # so after an update it never runs old scripts against new pages.
        response.headers.setdefault("Cache-Control", "no-cache")
    return response

STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")


def get_local_ip() -> str:
    """Finds the primary local LAN IP address of this machine."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
    except Exception:
        ip = "127.0.0.1"
    finally:
        s.close()
    return ip


@app.get("/api/network-info")
def network_info():
    """Returns local network details so user knows exact URL for phone access."""
    ip = get_local_ip()
    port = 8080
    return {
        "status": "online",
        "local_ip": ip,
        "port": port,
        "desktop_url": f"http://localhost:{port}",
        "mobile_url": f"http://{ip}:{port}",
        "instructions": "Ensure your phone is connected to the same Wi-Fi network, then open mobile_url in Safari or Chrome."
    }


@app.get("/api/watchlist")
def get_watchlist():
    return WATCHLIST


@app.get("/api/pulse")
def get_system_pulse():
    """RutePulse: Real-time background process lineage and RAM/CPU watchdog."""
    return RutePulse.get_system_pulse()


@app.get("/api/macro-news")
def get_macro_news():
    """RuteNewsLens: Live financial RSS headlines and real-time CBOE VIX volatility regime."""
    return {
        "headlines": RuteNewsLens.get_live_headlines(),
        "regime": RuteNewsLens.evaluate_market_regime()
    }


@app.get("/api/connect")
def get_connect_manifest():
    """RuteConnect: Pairing codes and cellular remote tunnel instructions."""
    return RuteConnect.get_connection_manifest(port=8080)


def _scan_interval(interval: str) -> str:
    from rute_config import HISTORY_PERIOD
    import scanner
    if interval not in HISTORY_PERIOD:
        raise HTTPException(400, f"Candle size must be one of: {', '.join(HISTORY_PERIOD)}")
    scanner.note_request(interval)     # the keeper keeps sizes people are looking at fresh
    return interval


@app.get("/api/scan")
def get_scan(interval: str = Query("1h", description="Candle interval (15m, 1h, 4h, 1d)"),
             user=Depends(current_user)):
    """Ranked setups across all markets, with your hidden markets removed and starred ones first."""
    import user_lists
    scan = get_latest_scan(_scan_interval(interval))
    return user_lists.personalise(scan, rute_db.get_settings(user["id"]))


@app.get("/api/scan/force")
def force_scan(interval: str = Query("1h"), user=Depends(current_user)):
    """Forces an instant fresh market rescan."""
    import user_lists
    return user_lists.personalise(run_full_scan(interval=_scan_interval(interval)), rute_db.get_settings(user["id"]))


@app.get("/api/asset/{symbol}")
def get_asset_detail(symbol: str, interval: str = Query("1h")):
    """Deep-dive backtest and strategy breakdown for a single symbol."""
    clean_sym = symbol.strip()
    found_info = None
    for category, assets in WATCHLIST.items():
        for item in assets:
            if item["symbol"].upper() == clean_sym.upper():
                found_info = item
                break
        if found_info:
            break
            
    if not found_info:
        from lab_api import asset_type_for   # guessed from the ticker, so market hours and costs fit
        found_info = {"symbol": clean_sym.upper(), "name": clean_sym.upper(), "type": asset_type_for(clean_sym.upper())}
        
    return scan_asset(clean_sym, found_info, interval=_scan_interval(interval), include_candles=True)


# -------------------------------------------------------------
# Cloudflare Mobile Tunnel Endpoints
# -------------------------------------------------------------
@app.post("/api/tunnel/start")
def api_start_tunnel():
    """Starts Cloudflare Tunnel for mobile access on 4G/5G cellular."""
    return tunnel_manager.start_tunnel(port=8080)


@app.post("/api/tunnel/stop")
def api_stop_tunnel():
    """Stops active Cloudflare Tunnel."""
    return tunnel_manager.stop_tunnel()


@app.get("/api/tunnel/status")
def api_tunnel_status():
    """Returns current Cloudflare Tunnel state and public URL."""
    return tunnel_manager.get_tunnel_status()


# -------------------------------------------------------------
# Forward-Testing Trade Journal Endpoints
# -------------------------------------------------------------
@app.get("/api/journal")
def api_get_journal(limit: int = 50):
    """Returns forward-tested logged trade history and real-world win/loss stats."""
    return TradeJournal.get_journal(limit=limit)


@app.post("/api/journal/log")
def api_log_trade(setup: dict, request: Request):
    """Logs a setup to forward-test. Admin only: the journal is the brain's training data."""
    if not request.state.user.get("is_admin"):
        return JSONResponse({"detail": "Admins only."}, status_code=403)
    trade_id = TradeJournal.log_setup(setup)
    return {"status": "logged", "id": trade_id}


# -------------------------------------------------------------
# Multi-Timeframe Confluence Matrix Endpoint
# -------------------------------------------------------------
@app.get("/api/mtf/{symbol}")
def api_get_mtf(symbol: str):
    """Returns 15m, 1h, and 4h trend alignment for an asset."""
    return get_mtf_matrix(symbol)


# -------------------------------------------------------------
# Dynamic Arbitrary Market Scanner (User can scan ANY global symbol)
# -------------------------------------------------------------
@app.get("/api/scan/custom")
def api_scan_custom(symbol: str = Query(..., description="Any global ticker, e.g. META, NFLX, GBPJPY=X"), interval: str = Query("1h")):
    """Scans and backtests any arbitrary market ticker on-the-fly without hardcoding."""
    clean_sym = symbol.strip().upper()
    from lab_api import asset_type_for
    info = {"symbol": clean_sym, "name": clean_sym, "type": asset_type_for(clean_sym)}
    return scan_asset(clean_sym, info, interval=_scan_interval(interval), include_candles=True)


# Mount static directory for frontend
app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")


if __name__ == "__main__":
    import uvicorn
    local_ip = get_local_ip()
    port = 8080
    print("\n" + "=" * 65)
    print("  [+] RUTE HIGH-PROBABILITY TRADE SCANNER IS RUNNING!")
    print(f"  [PC] Laptop / Desktop: http://localhost:{port}")
    print(f"  [PHONE] Phone (Same Wi-Fi): http://{local_ip}:{port}")
    print("  Everyone on this Wi-Fi can reach the login page. Use a strong password.")
    print("=" * 65 + "\n")
    uvicorn.run(app, host="0.0.0.0", port=port, log_level="info")
