import HONEST
import pytest


def test_gather_dex_btsbtc_uses_iob_xlm_pool():
    dex = {
        "last": {
            "GDEX.BTC": 0.00002,
            "IOB.XRP": 0.02,
            "IOB.XLM": 0.01,
            "BTWTY.EOS": 0.03,
        }
    }
    cex = {
        "XRP:BTC": {"median": 0.00005},
        "XLM:BTC": {"median": 0.00002},
        "EOS:BTC": {"median": 0.00007},
    }

    prices, by_source = HONEST.gather_dex_btsbtc(dex, cex)

    assert by_source["IOB.XLM"] == pytest.approx(0.01 * 0.00002)
    assert by_source["IOB.XLM"] in prices
    assert set(by_source) == {"GDEX.BTC", "IOB.XRP", "IOB.XLM", "BTWTY.EOS"}


def test_gather_dex_btsbtc_skips_missing_cex_cross():
    dex = {"last": {"GDEX.BTC": 0.00002, "IOB.XLM": 0.01}}
    cex = {
        "XRP:BTC": {"median": 0.00005},
        "EOS:BTC": {"median": 0.00007},
    }

    prices, by_source = HONEST.gather_dex_btsbtc(dex, cex)

    assert "IOB.XLM" not in by_source
    assert by_source == {"GDEX.BTC": 0.00002}
    assert prices == [0.00002]
