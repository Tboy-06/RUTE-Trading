"""The market list only holds markets that still trade, each listed once."""
import market_catalog as mc

# Binance stopped these pairs (delisted or renamed); scanning them only wastes time.
DEAD_BINANCE_PAIRS = {"FTMUSDT", "MKRUSDT", "BEAMUSDT", "EOSUSDT", "KLAYUSDT", "FXSUSDT", "LRCUSDT"}


def _all():
    return [a for group in mc.MASTER_WATCHLIST.values() for a in group]


def test_no_dead_binance_pairs():
    assert {a.get("binance") for a in mc.TOP_CRYPTO_100} & DEAD_BINANCE_PAIRS == set()


def test_symbols_and_pairs_are_unique():
    syms = [a["symbol"] for a in _all()]
    assert len(syms) == len(set(syms))
    pairs = [a["binance"] for a in mc.TOP_CRYPTO_100]
    assert len(pairs) == len(set(pairs))


def test_core_symbols_are_in_the_catalog():
    syms = {a["symbol"] for a in _all()}
    assert set(mc.CORE_PRIORITY_SYMBOLS) <= syms
