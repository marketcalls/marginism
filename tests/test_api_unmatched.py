"""``RiskEngine.basket()`` / ``orders()`` must error on a position that
cannot be resolved to a contract in the SPAN file, instead of silently
letting it contribute zero margin to a ``{"status": "success"}`` payload.
A silently dropped leg under-states the basket's real margin requirement;
in the worst case — a naked short leg — the entire SPAN+ELM of that leg
goes missing from the reported total.

Scenario used throughout: one resolvable NIFTY CE leg plus the same leg with
a strike the file does not carry (99999).
"""

from pathlib import Path

import pytest

from marginism import RiskEngine

# Minimal synthetic SPAN fixture: one NIFTY combined commodity with a PHY
# spot price and a single 23550 CE (expiry 2026-06-30). Structure notes are
# in the fixture file itself.
_SPN_PATH = Path(__file__).parent / "data" / "test_api_unmatched.spn"

# BOGUS differs from GOOD only in the strike, which is not listed in the
# file. Tests treat these as read-only.
GOOD = {"symbol": "NIFTY", "instrument": "CE", "expiry": "2026-06-30",
        "strike": 23550, "transaction_type": "SELL", "quantity": 65}
BOGUS = dict(GOOD, strike=99999)  # not a listed strike


@pytest.fixture()
def engine():
    """A ``RiskEngine`` loaded from the minimal ``.spn`` fixture."""
    return RiskEngine.from_file(str(_SPN_PATH), symbols=["NIFTY"])


def test_basket_raises_on_unresolvable_leg(engine):
    """An unresolvable leg must raise — never a 0-margin 'success'."""
    with pytest.raises(KeyError) as excinfo:
        engine.basket([GOOD, BOGUS])
    # the error must name the position so the caller can tell which leg failed
    msg = str(excinfo.value)
    assert "NIFTY" in msg
    assert "99999" in msg


def test_orders_raises_on_unresolvable_leg(engine):
    """``orders()`` enforces the same contract as ``basket()``."""
    with pytest.raises(KeyError) as excinfo:
        engine.orders([GOOD, BOGUS])
    assert "99999" in str(excinfo.value)


def test_basket_of_resolvable_legs_still_succeeds(engine):
    """Control case: a fully-resolvable basket keeps working."""
    res = engine.basket([GOOD])
    assert res["status"] == "success"
    total = res["data"]["final"]["total"]
    assert total > 0
    # a single-leg basket has nothing to net: leg total == final, no benefit
    assert res["data"]["orders"][0]["total"] == total
    assert res["data"]["margin_benefit"] == 0.0


def test_orders_of_resolvable_legs_still_succeeds(engine):
    """Per-order path: a resolvable leg reports a positive margin."""
    res = engine.orders([GOOD])
    assert res["status"] == "success"
    assert res["data"][0]["total"] > 0
