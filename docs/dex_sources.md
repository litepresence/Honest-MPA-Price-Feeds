# Adding a DEX source to the BTS:BTC feed

DEX gateway prices feed the BTS:BTC median through
`honest/HONEST.py::gather_dex_btsbtc`. Every gateway contributes **one**
averaged price to the median, regardless of how many markets it lists. Raw
values across denominations are never averaged — each quote is first converted
to BTC terms, then the gateway's quotes are averaged.

## Data flow

1. `pricefeed_dex` publishes `dex["last"]`, a dict of `gateway.asset` -> price.
2. `gather_dex_btsbtc(dex, cex)` reads `dex["last"]` and, per gateway, converts
   each quote to BTC terms using cex medians (`cex[pair]["median"]`).
3. The gateway's BTC-term quotes are averaged into one `gateway_price`.
4. `process_data` takes the median of all gateway prices alongside CEX and
   forex sources to produce the final BTS:BTC feed.

## Gateway quote format

`GATEWAY_QUOTES` maps a gateway name to a list of tuples:

```
(dex_key, op, cex_pair)
```

- `dex_key` — key in `dex["last"]`, e.g. `"XBTSX.BTC"`.
- `op` — how to convert to BTC terms:
  - `None` — quote is already BTC-denominated; use the raw price.
  - `"div"` — `price / cex[cex_pair]["median"]` (quote is in quote-currency,
    e.g. USDT, divide by BTC:USDT).
  - `"mul"` — `price * cex[cex_pair]["median"]` (quote is in another asset,
    e.g. XRP, multiply by XRP:BTC).
- `cex_pair` — the cex pair used for the implied conversion, or `None` when
  `op is None`. Looked up as `cex[cex_pair]["median"]`.

## Example: current gateways

```python
GATEWAY_QUOTES = {
    "XBTSX": [
        ("XBTSX.BTC", None, None),          # already BTC terms
        ("XBTSX.USDT", "div", "BTC:USDT"),  # USDT -> BTC
    ],
    "GDEX": [
        ("GDEX.BTC", None, None),
        ("GDEX.USDT", "div", "BTC:USDT"),
    ],
    "IOB": [
        ("IOB.XRP", "mul", "XRP:BTC"),      # XRP -> BTC
        ("IOB.XLM", "mul", "XLM:BTC"),      # XLM -> BTC
    ],
}
```

XBTSX and GDEX each contribute `average(BTC, USDT/BTC:USDT)`. IOB contributes
`average(XRP*XRP:BTC, XLM*XLM:BTC)`. The final BTS:BTC median is over these
three gateway values plus CEX and forex sources.

## How to add a new DEX gateway

1. Confirm the gateway publishes to `dex["last"]` under a `gateway.asset` key
   (check the metanode output / CURRENCIES list).
2. Add an entry to `GATEWAY_QUOTES` keyed by the gateway name, listing each
   of its markets as a `(dex_key, op, cex_pair)` tuple.
3. Make sure the required cex medians exist (e.g. `BTC:USDT`, `XRP:BTC`) —
   quotes whose cex median is missing are skipped gracefully.
4. A gateway with no usable quotes contributes nothing; it is simply absent
   from the median rather than skewing it.

## What to avoid

- Do not append each market price separately into `dex_btsbtc_list` — that
  overweights gateways listing multiple markets.
- Do not average raw USDT, XRP, etc. values directly; convert each to BTC
  terms first.
- Do not add `BTWTY.EOS` — that gateway is not live.
