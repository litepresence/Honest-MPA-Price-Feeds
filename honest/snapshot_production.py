"""
Builds presentation-ready tables for the HONEST snapshot viewer.

All derivation happens here. The viewer is a thin renderer: it only displays
pre-computed values. The only math the viewer does is
(price / final - 1) * 100 for source deviation charts.

Mirrors process_data() in HONEST.py exactly so the snapshot matches the
final feed median: each DEX gateway, CEX exchange, and forex aggregator
appears exactly once; _implied intermediaries are excluded.
"""

from pricefeed_dex import GATEWAY_QUOTES
from utilities import sigfig


def _gateway_btc_price(dex_last, cex, quotes):
    """Average a gateway's quotes into one BTC-denominated price.

    Mirrors gateway_btc_price() in HONEST.py.
    Tuple: (dex_key, op, cex_pair)
      op None  -> dex_key is already in BTC terms, use raw price
      op "div" -> price / cex[cex_pair]["median"]
      op "mul" -> price * cex[cex_pair]["median"]
    """
    btc_prices = []
    for dex_key, op, cex_pair in quotes:
        price = dex_last.get(dex_key)
        if price is None:
            continue
        if op is None:
            btc_prices.append(price)
            continue
        cex_median = cex.get(cex_pair, {}).get("median")
        if cex_median is None:
            continue
        btc_prices.append(price / cex_median if op == "div" else price * cex_median)
    if not btc_prices:
        return None
    return sum(btc_prices) / len(btc_prices)


# ---------------------------------------------------------------------------
# BTS:BTC sources
# ---------------------------------------------------------------------------


def build_bts_btc_sources(cex, dex, forex):
    """List of {name, kind, price} — every BTS:BTC source exactly once.

    Mirrors process_data() so the snapshot matches the final feed median.
    kind in {"DEX", "CEX", "AGG"}.
    """
    sources = []

    # DEX: one averaged price per gateway in GATEWAY_QUOTES
    dex_last = (dex or {}).get("last", {}) or {}
    for gateway, quotes in GATEWAY_QUOTES.items():
        price = _gateway_btc_price(dex_last, cex, quotes)
        if price is not None:
            sources.append({"name": gateway, "kind": "DEX", "price": price})

    # CEX: one per exchange from BTS:BTC data, exclude _implied intermediaries
    btsbtc_data = ((cex or {}).get("BTS:BTC") or {}).get("data", {}) or {}
    for exchange, price in btsbtc_data.items():
        if exchange.endswith("_implied"):
            continue
        if isinstance(price, (int, float)) and price > 0:
            sources.append({"name": exchange, "kind": "CEX", "price": price})

    # AGG: one per forex source, price / BTC:USD median
    btcusd = (cex or {}).get("BTC:USD", {}).get("median")
    if isinstance(btcusd, (int, float)) and btcusd > 0:
        for entry in ((forex or {}).get("aggregate") or {}).get("BTS:USD", []) or []:
            if isinstance(entry, (list, tuple)) and len(entry) >= 2:
                price, src = entry[0], entry[1]
                if isinstance(price, (int, float)) and src:
                    conv = price / btcusd
                    if conv > 0:
                        sources.append({"name": src, "kind": "AGG", "price": conv})

    return sources


# ---------------------------------------------------------------------------
# DEX table
# ---------------------------------------------------------------------------


def build_dex_table(dex):
    """Pre-computed DEX matrix for the viewer.

    Returns {gateways, tokens, rows} where rows is one entry per token with
    values keyed by gateway. Missing values are -1. All prices sigfig'd to 4.
    """
    last = (dex or {}).get("last", {}) or {}
    gateways = sorted({k.split(".")[0] for k in last})
    tokens = sorted({k.split(".")[1] for k in last})

    if not gateways or not tokens:
        return None

    rows = []
    for token in tokens:
        values = {}
        for gateway in gateways:
            key = f"{gateway}.{token}"
            v = last.get(key)
            values[gateway] = sigfig(v, 4) if isinstance(v, (int, float)) else -1
        rows.append({"token": token, "values": values})

    return {"gateways": gateways, "tokens": tokens, "rows": rows}


# ---------------------------------------------------------------------------
# CEX tables (one per quote base)
# ---------------------------------------------------------------------------


def _cex_pair_data(cex, pair):
    """Safely extract {exchange: price} and median for a CEX pair."""
    data = (cex or {}).get(pair)
    if not isinstance(data, dict):
        return {}, None
    raw = data.get("data", {}) or {}
    prices = {ex: p for ex, p in raw.items() if isinstance(p, (int, float)) and p > 0}
    median = data.get("median")
    if not isinstance(median, (int, float)):
        median = None
    return prices, median


def build_cex_tables(cex):
    """Pre-computed CEX tables for the viewer.

    Returns a list, one entry per quote base (BTC, USD, USDT):
    {quote, pairs, exchanges, rows} where rows includes exchange rows plus a
    "median" row. All prices sigfig'd to 4; missing values are -1.
    """
    cex = cex or {}
    quotes = ["BTC", "USD", "USDT"]
    tables = []

    for quote in quotes:
        pairs = sorted(p for p in cex if p.endswith(f":{quote}"))
        if not pairs:
            continue

        # collect exchanges (excluding _implied) across all pairs
        exchange_set = set()
        pair_data = {}
        for pair in pairs:
            prices, _ = _cex_pair_data(cex, pair)
            pair_data[pair] = prices
            exchange_set.update(prices.keys())
        exchanges = sorted(exchange_set)

        if not exchanges:
            continue

        # median per pair
        medians = {}
        for pair in pairs:
            _, median = _cex_pair_data(cex, pair)
            medians[pair] = median

        rows = []
        for ex in exchanges:
            values = {}
            for pair in pairs:
                v = pair_data[pair].get(ex, -1)
                values[pair] = sigfig(v, 4) if isinstance(v, (int, float)) else -1
            rows.append({"name": ex, "values": values})

        # median row
        median_values = {}
        for pair in pairs:
            m = medians[pair]
            median_values[pair] = sigfig(m, 4) if isinstance(m, (int, float)) else -1
        rows.append({"name": "median", "values": median_values})

        tables.append(
            {
                "quote": quote,
                "pairs": pairs,
                "exchanges": exchanges,
                "rows": rows,
            }
        )

    return tables


# ---------------------------------------------------------------------------
# FOREX table
# ---------------------------------------------------------------------------


def build_forex_table(forex):
    """Pre-computed FOREX / aggregator matrix for the viewer.

    Returns {pairs, sources, rows} where rows is one entry per source plus a
    "median" row. All prices sigfig'd to 4; missing values are -1.
    """
    forex = forex or {}
    aggregate = forex.get("aggregate") or {}
    medians = forex.get("medians") or {}

    pairs = sorted(aggregate.keys())
    if not pairs:
        return None

    # collect all sources
    source_set = set()
    for entries in aggregate.values():
        for entry in entries or []:
            if isinstance(entry, (list, tuple)) and len(entry) >= 2:
                source_set.add(entry[1])
    sources = sorted(source_set)

    # price per source per pair
    source_prices = {}
    for src in sources:
        source_prices[src] = {}
    for pair in pairs:
        for entry in aggregate.get(pair, []) or []:
            if isinstance(entry, (list, tuple)) and len(entry) >= 2:
                price, src = entry[0], entry[1]
                if isinstance(price, (int, float)):
                    source_prices[src][pair] = price

    rows = []
    for src in sources:
        values = {}
        for pair in pairs:
            v = source_prices[src].get(pair, -1)
            values[pair] = sigfig(v, 4) if isinstance(v, (int, float)) else -1
        rows.append({"source": src, "values": values})

    # median row
    median_values = {}
    for pair in pairs:
        m = medians.get(pair)
        med_val = m[0] if isinstance(m, (list, tuple)) and len(m) >= 1 else None
        median_values[pair] = (
            sigfig(med_val, 4) if isinstance(med_val, (int, float)) else -1
        )
    rows.append({"source": "median", "values": median_values})

    return {"pairs": pairs, "sources": sources, "rows": rows}


# ---------------------------------------------------------------------------
# Aggregate entry point
# ---------------------------------------------------------------------------


def build_viewer_tables(cex, dex, forex, feed):
    """Return all viewer-ready tables in one dict."""
    return {
        "bts_btc_sources": build_bts_btc_sources(cex, dex, forex),
        "dex_table": build_dex_table(dex),
        "cex_tables": build_cex_tables(cex),
        "forex_table": build_forex_table(forex),
    }
