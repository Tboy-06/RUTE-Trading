"""
Grades a listed setup so the page can say which trades are worth practising and why.

  best     proven edge after costs that is not tiny, wins outweigh losses clearly,
           clean data, and the bigger timeframes are not pulling the other way
  riskier  proven and positive after costs, but it misses one of the rules above
  avoid    not enough backtest trades, loses after costs, or bad price data

Every grade lists what can go wrong. Nothing here promises a profit: these are
backtest numbers, and the journal shows how the setups did afterwards.
"""

from typing import Any, Dict, List, Optional

BEST_MIN_AVG_R = 0.10
BEST_MIN_PROFIT_FACTOR = 1.2
_LEVELS = {"avoid": 0, "riskier": 1, "best": 2}
_TF_NAMES = (("m15", "15 min"), ("h1", "1 hour"), ("macro", "daily"))


def level_order(level: Optional[str]) -> int:
    return _LEVELS.get(level or "", 0)


def _num(v: Any, default: float = 0.0) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _fmt_r(r: float) -> str:
    return f"{r:+.2f}R"


def _timeframes(setup: Dict[str, Any]):
    """(names that agree with the trade, names against it), or None without data."""
    mtf = setup.get("mtf")
    if not isinstance(mtf, dict):
        return None
    want = "BULL" if setup.get("action") == "BUY" else "BEAR"
    other = "BEAR" if want == "BULL" else "BULL"
    agree, against = [], []
    for key, name in _TF_NAMES:
        trend = str((mtf.get(key) or {}).get("trend") or "")
        if trend.startswith(want):
            agree.append(name)
        elif trend.startswith(other):
            against.append(name)
    return agree, against


def _join(names: List[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def grade(setup: Dict[str, Any], min_trades: int) -> Dict[str, Any]:
    n = int(_num(setup.get("total_trades")))
    avg_r = _num(setup.get("avg_r"))
    pf = _num(setup.get("profit_factor"))
    win = _num(setup.get("win_rate"))
    rr = _num(setup.get("rr"))
    worst = abs(_num(setup.get("max_drawdown_r")))
    proven = bool(setup.get("proven"))
    side = "buy" if setup.get("action") == "BUY" else "sell"
    health = setup.get("data_health") or {}
    status = health.get("status", "OK")
    issues = health.get("issues") or []

    why: List[str] = []
    risks: List[str] = []
    misses = 0

    # The edge itself.
    if not proven:
        risks.append(f"Only {n} backtest trades so far, fewer than the {min_trades} needed to trust the numbers")
    elif avg_r <= 0:
        risks.append(f"Over {n} past trades this strategy lost {_fmt_r(avg_r)} per trade after costs")
    else:
        why.append(f"Over {n} past trades this strategy made {_fmt_r(avg_r)} per trade after costs")
        if avg_r < BEST_MIN_AVG_R:
            misses += 1
            risks.append(f"The edge is thin ({_fmt_r(avg_r)} a trade): costs or a bad fill can wipe it out")

    if proven and avg_r > 0:
        if pf >= BEST_MIN_PROFIT_FACTOR:
            why.append(f"Its wins add up to {pf:.1f} times its losses")
        else:
            misses += 1
            risks.append(f"Its wins only just cover its losses (profit factor {pf:.2f})")

    if rr >= 1.5:
        why.append(f"The target is {rr:.1f}R away, so one win pays for {int(rr)} losses")

    # Bigger timeframes.
    tf = _timeframes(setup)
    if tf is None:
        risks.append("The timeframe check has not run for this market yet")
    else:
        agree, against = tf
        if len(against) >= 2:
            misses += 1
            risks.append(f"The {_join(against)} trend points against this {side}")
        elif len(agree) >= 2:
            why.append(f"The {_join(agree)} trends point the same way as this {side}")
        else:
            misses += 1
            risks.append("The timeframes disagree, so there is no clear trend behind the trade")

    # Data quality.
    if status == "BAD":
        risks.append("The price data looks wrong: " + str((issues[0] or {}).get("message", "check the chart")))
    elif status == "WARN":
        misses += 1
        risks.append("Doubtful price data: " + str((issues[0] or {}).get("message", "check the chart")))

    # Risks every trade carries, said in numbers.
    if 0 < win < 50:
        risks.append(f"It loses more often than it wins ({100 - win:.0f}% of trades): expect losses in a row")
    if worst > 0:
        risks.append(f"Its worst losing run in the backtest was {worst:.1f}R, about {worst:.0f}% of the account at 1% risk a trade")
    if not risks:
        risks.append("Past results do not promise the next trade")

    if not proven or avg_r <= 0 or status == "BAD":
        level = "avoid"
    elif misses:
        level = "riskier"
    else:
        level = "best"
    return {"level": level, "why": why, "risks": risks}
