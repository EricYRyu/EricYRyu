"""
State income tax calculations + zip code → state lookup.

State bracket data is loaded from data/state_brackets.json.
Zip → state lookup uses the free Zippopotam.us API (no key required),
cached in st.session_state for the duration of a Streamlit session.
"""

from __future__ import annotations

import json
from pathlib import Path

import requests

_DATA_PATH = Path(__file__).parent.parent / "data" / "state_brackets.json"
_BRACKETS: dict | None = None


def _load_brackets() -> dict:
    global _BRACKETS
    if _BRACKETS is None:
        with open(_DATA_PATH) as f:
            _BRACKETS = json.load(f)
    return _BRACKETS


# ---------------------------------------------------------------------------
# Zip → state
# ---------------------------------------------------------------------------

def lookup_state_from_zip(zip_code: str) -> str | None:
    """
    Return the 2-letter state abbreviation for a US zip code.
    Uses the Zippopotam.us free API.  Returns None on any error.
    """
    zip_code = zip_code.strip()
    if len(zip_code) < 5 or not zip_code[:5].isdigit():
        return None
    try:
        resp = requests.get(
            f"https://api.zippopotam.us/us/{zip_code[:5]}",
            timeout=3,
        )
        if resp.status_code != 200:
            return None
        data = resp.json()
        return data["places"][0]["state abbreviation"]
    except Exception:
        return None


# ---------------------------------------------------------------------------
# State tax computation
# ---------------------------------------------------------------------------

def _apply_graduated(income: float, brackets: list[dict]) -> float:
    """Compute tax from a list of bracket dicts {min, max, rate}."""
    tax = 0.0
    for bracket in brackets:
        lo = bracket["min"]
        hi = bracket.get("max", float("inf"))
        if income <= lo:
            break
        taxable = min(income, hi) - lo
        tax += taxable * bracket["rate"]
    return tax


def compute_state_tax(
    taxable_income: float,
    state_code: str,
    filing_status: str,
    year: int,
) -> float:
    """
    Compute state income tax.

    filing_status: "single" | "mfj" | "mfs" | "hoh"
    Returns annual tax as a float.
    """
    data = _load_brackets()
    state = data.get(state_code.upper())
    if state is None:
        return 0.0

    tax_type = state.get("type", "none")

    if tax_type == "none":
        return 0.0

    # Determine which year's data to use (fall back to latest available)
    year_str = str(year)
    available_years = sorted(
        [k for k in state if k.isdigit()], key=int, reverse=True
    )
    if not available_years:
        return 0.0
    selected_year = year_str if year_str in state else available_years[0]

    year_data = state[selected_year]

    # Subtract state standard deduction if available
    std_ded_map = state.get("standard_deduction", {})
    # Map HoH → single for states that don't distinguish
    fs_key = filing_status if filing_status in std_ded_map else "single"
    std_ded = std_ded_map.get(fs_key, 0)
    net_income = max(0.0, taxable_income - std_ded)

    if tax_type == "flat":
        rate = year_data.get("rate", 0)
        return net_income * rate

    if tax_type == "graduated":
        fs_key = filing_status
        # Fall back: mfs → single, hoh → single if not present
        if fs_key not in year_data:
            fs_key = "single"
        brackets = year_data.get(fs_key, [])
        return _apply_graduated(net_income, brackets)

    return 0.0


def state_display_name(state_code: str) -> str:
    data = _load_brackets()
    state = data.get(state_code.upper(), {})
    return state.get("name", state_code)


def all_states() -> list[tuple[str, str]]:
    """Return sorted list of (code, name) for all states."""
    data = _load_brackets()
    return sorted(
        [(code, info["name"]) for code, info in data.items()],
        key=lambda x: x[1],
    )
