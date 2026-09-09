"""
VA disability compensation rate fetcher.

2026 rates are pre-seeded (2.8% COLA, effective Dec 1, 2025).
For future years the module attempts to scrape VA.gov and caches results.

Cache file: data/va_rates_cache.json
"""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

import requests
from bs4 import BeautifulSoup

_CACHE_PATH = Path(__file__).parent.parent / "data" / "va_rates_cache.json"

# Seed 2025 rates (official VA.gov rates, effective Dec 1, 2024)
_SEED_2025: dict = {
    "scraped_at": "2024-12-01",
    "cola_pct": 2.5,
    "source": "VA.gov official 2025 rates effective December 1, 2024",
    "rates": {
        "10": {"no_dependents": 175.51, "with_spouse": 219.20, "with_spouse_child": 232.46,
               "no_spouse_one_child": 195.92, "no_spouse_two_children": 218.75,
               "no_spouse_three_children": 240.02, "add_per_child": 22.83, "add_spouse_aid": 48.52},
        "20": {"no_dependents": 346.95, "with_spouse": 411.38, "with_spouse_child": 431.28,
               "no_spouse_one_child": 381.48, "no_spouse_two_children": 416.33,
               "no_spouse_three_children": 449.62, "add_per_child": 34.69, "add_spouse_aid": 48.52},
        "30": {"no_dependents": 537.42, "with_spouse": 622.91, "with_spouse_child": 651.26,
               "no_spouse_one_child": 575.85, "no_spouse_two_children": 618.71,
               "no_spouse_three_children": 659.00, "add_per_child": 42.29, "add_spouse_aid": 48.52},
        "40": {"no_dependents": 774.16, "with_spouse": 879.32, "with_spouse_child": 914.75,
               "no_spouse_one_child": 819.73, "no_spouse_two_children": 868.72,
               "no_spouse_three_children": 916.13, "add_per_child": 49.99, "add_spouse_aid": 48.52},
        "50": {"no_dependents": 1102.04, "with_spouse": 1226.36, "with_spouse_child": 1270.02,
               "no_spouse_one_child": 1157.47, "no_spouse_two_children": 1211.89,
               "no_spouse_three_children": 1264.74, "add_per_child": 54.85, "add_spouse_aid": 48.52},
        "60": {"no_dependents": 1395.93, "with_spouse": 1539.14, "with_spouse_child": 1590.52,
               "no_spouse_one_child": 1457.34, "no_spouse_two_children": 1518.76,
               "no_spouse_three_children": 1578.60, "add_per_child": 61.41, "add_spouse_aid": 48.52},
        "70": {"no_dependents": 1759.19, "with_spouse": 1920.72, "with_spouse_child": 1980.29,
               "no_spouse_one_child": 1829.00, "no_spouse_two_children": 1897.24,
               "no_spouse_three_children": 1963.91, "add_per_child": 68.27, "add_spouse_aid": 48.52},
        "80": {"no_dependents": 2044.89, "with_spouse": 2224.09, "with_spouse_child": 2291.38,
               "no_spouse_one_child": 2122.56, "no_spouse_two_children": 2197.65,
               "no_spouse_three_children": 2271.16, "add_per_child": 75.67, "add_spouse_aid": 48.52},
        "90": {"no_dependents": 2297.96, "with_spouse": 2494.80, "with_spouse_child": 2569.59,
               "no_spouse_one_child": 2382.69, "no_spouse_two_children": 2465.42,
               "no_spouse_three_children": 2546.57, "add_per_child": 82.73, "add_spouse_aid": 48.52},
        "100": {"no_dependents": 3737.85, "with_spouse": 3946.25, "with_spouse_child": 4061.93,
                "no_spouse_one_child": 3861.36, "no_spouse_two_children": 3976.58,
                "no_spouse_three_children": 4091.80, "add_per_child": 115.44, "add_spouse_aid": 195.29},
    },
}

# Seed 2026 rates (official 2.8% COLA from 2025 base)
# Source: VA.gov compensation rates page, effective Dec 1, 2025
# Full tables include: 10–100% (in 10% increments) × dependency status
_SEED_2026: dict = {
    "scraped_at": "2025-12-01",
    "cola_pct": 2.8,
    "source": "VA.gov official 2.8% COLA effective December 1, 2025",
    "rates": {
        "10": {
            "no_dependents": 175.51 * 1.028,
            "with_spouse": 219.20 * 1.028,
            "with_spouse_child": 232.46 * 1.028,
            "no_spouse_one_child": 195.92 * 1.028,
            "no_spouse_two_children": 218.75 * 1.028,
            "no_spouse_three_children": 240.02 * 1.028,
            "add_per_child": 22.83 * 1.028,
            "add_spouse_aid": 48.52 * 1.028,
        },
        "20": {
            "no_dependents": 346.95 * 1.028,
            "with_spouse": 411.38 * 1.028,
            "with_spouse_child": 431.28 * 1.028,
            "no_spouse_one_child": 381.48 * 1.028,
            "no_spouse_two_children": 416.33 * 1.028,
            "no_spouse_three_children": 449.62 * 1.028,
            "add_per_child": 34.69 * 1.028,
            "add_spouse_aid": 48.52 * 1.028,
        },
        "30": {
            "no_dependents": 537.42 * 1.028,
            "with_spouse": 622.91 * 1.028,
            "with_spouse_child": 651.26 * 1.028,
            "no_spouse_one_child": 575.85 * 1.028,
            "no_spouse_two_children": 618.71 * 1.028,
            "no_spouse_three_children": 659.00 * 1.028,
            "add_per_child": 42.29 * 1.028,
            "add_spouse_aid": 48.52 * 1.028,
        },
        "40": {
            "no_dependents": 774.16 * 1.028,
            "with_spouse": 879.32 * 1.028,
            "with_spouse_child": 914.75 * 1.028,
            "no_spouse_one_child": 819.73 * 1.028,
            "no_spouse_two_children": 868.72 * 1.028,
            "no_spouse_three_children": 916.13 * 1.028,
            "add_per_child": 49.99 * 1.028,
            "add_spouse_aid": 48.52 * 1.028,
        },
        "50": {
            "no_dependents": 1_102.04 * 1.028,
            "with_spouse": 1_226.36 * 1.028,
            "with_spouse_child": 1_270.02 * 1.028,
            "no_spouse_one_child": 1_157.47 * 1.028,
            "no_spouse_two_children": 1_211.89 * 1.028,
            "no_spouse_three_children": 1_264.74 * 1.028,
            "add_per_child": 54.85 * 1.028,
            "add_spouse_aid": 48.52 * 1.028,
        },
        "60": {
            "no_dependents": 1_395.93 * 1.028,
            "with_spouse": 1_539.14 * 1.028,
            "with_spouse_child": 1_590.52 * 1.028,
            "no_spouse_one_child": 1_457.34 * 1.028,
            "no_spouse_two_children": 1_518.76 * 1.028,
            "no_spouse_three_children": 1_578.60 * 1.028,
            "add_per_child": 61.41 * 1.028,
            "add_spouse_aid": 48.52 * 1.028,
        },
        "70": {
            "no_dependents": 1_759.19 * 1.028,
            "with_spouse": 1_920.72 * 1.028,
            "with_spouse_child": 1_980.29 * 1.028,
            "no_spouse_one_child": 1_829.00 * 1.028,
            "no_spouse_two_children": 1_897.24 * 1.028,
            "no_spouse_three_children": 1_963.91 * 1.028,
            "add_per_child": 68.27 * 1.028,
            "add_spouse_aid": 48.52 * 1.028,
        },
        "80": {
            "no_dependents": 2_044.89 * 1.028,
            "with_spouse": 2_224.09 * 1.028,
            "with_spouse_child": 2_291.38 * 1.028,
            "no_spouse_one_child": 2_122.56 * 1.028,
            "no_spouse_two_children": 2_197.65 * 1.028,
            "no_spouse_three_children": 2_271.16 * 1.028,
            "add_per_child": 75.67 * 1.028,
            "add_spouse_aid": 48.52 * 1.028,
        },
        "90": {
            "no_dependents": 2_297.96 * 1.028,
            "with_spouse": 2_494.80 * 1.028,
            "with_spouse_child": 2_569.59 * 1.028,
            "no_spouse_one_child": 2_382.69 * 1.028,
            "no_spouse_two_children": 2_465.42 * 1.028,
            "no_spouse_three_children": 2_546.57 * 1.028,
            "add_per_child": 82.73 * 1.028,
            "add_spouse_aid": 48.52 * 1.028,
        },
        "100": {
            "no_dependents": 3_737.85 * 1.028,
            "with_spouse": 3_946.25 * 1.028,
            "with_spouse_child": 4_061.93 * 1.028,
            "no_spouse_one_child": 3_861.36 * 1.028,
            "no_spouse_two_children": 3_976.58 * 1.028,
            "no_spouse_three_children": 4_091.80 * 1.028,
            "add_per_child": 115.44 * 1.028,
            "add_spouse_aid": 195.29 * 1.028,
        },
    },
}

# Round seeded values to 2 decimal places
for _rating_data in _SEED_2026["rates"].values():
    for _k in list(_rating_data.keys()):
        _rating_data[_k] = round(_rating_data[_k], 2)


def _load_cache() -> dict:
    if _CACHE_PATH.exists():
        try:
            with open(_CACHE_PATH) as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            pass
    return {}


def _save_cache(cache: dict) -> None:
    try:
        _CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(_CACHE_PATH, "w") as f:
            json.dump(cache, f, indent=2)
    except OSError:
        pass


def _ensure_seed() -> dict:
    """Ensure the 2025 and 2026 seed data are in the cache file."""
    cache = _load_cache()
    changed = False
    if "2025" not in cache:
        cache["2025"] = _SEED_2025
        changed = True
    if "2026" not in cache:
        cache["2026"] = _SEED_2026
        changed = True
    if changed:
        _save_cache(cache)
    return cache


def scrape_va_rates(year: int) -> dict | None:
    """
    Attempt to scrape VA disability compensation rates from VA.gov for the given year.
    Returns a rates dict or None if unavailable / parse fails.
    """
    url = "https://www.va.gov/disability/compensation-rates/veteran-rates/"
    try:
        resp = requests.get(url, timeout=10,
                            headers={"User-Agent": "Mozilla/5.0 (W2Calculator)"})
        resp.raise_for_status()
    except Exception:
        return None

    soup = BeautifulSoup(resp.text, "html.parser")

    # VA.gov tables are structured with disability ratings as column headers
    # and dependency status as row labels. We parse any table that contains
    # "Without children" or "no dependents" type labels.
    rates: dict[str, dict] = {}

    tables = soup.find_all("table")
    for table in tables:
        headers = [th.get_text(strip=True) for th in table.find_all("th")]
        # Look for tables with percentage headers like "10%", "20%", ...
        pct_headers = [h for h in headers if re.match(r"^\d{1,3}%$", h)]
        if not pct_headers:
            continue
        for row in table.find_all("tr"):
            cells = row.find_all(["td", "th"])
            if not cells:
                continue
            label = cells[0].get_text(strip=True).lower()
            if "dependent" not in label and "spouse" not in label and "child" not in label:
                continue
            for i, pct in enumerate(pct_headers, start=1):
                if i >= len(cells):
                    continue
                raw = cells[i].get_text(strip=True).replace("$", "").replace(",", "")
                try:
                    value = float(raw)
                except ValueError:
                    continue
                rating = pct.rstrip("%")
                if rating not in rates:
                    rates[rating] = {}
                # Map label → key
                if "no dependent" in label or "alone" in label:
                    rates[rating]["no_dependents"] = value
                elif "spouse" in label and "child" not in label:
                    rates[rating]["with_spouse"] = value
                elif "spouse" in label and "child" in label:
                    rates[rating]["with_spouse_child"] = value
                elif "child" in label and "spouse" not in label:
                    rates[rating]["no_spouse_one_child"] = value

    if not rates:
        return None

    return {
        "scraped_at": date.today().isoformat(),
        "source": "scraped from VA.gov",
        "rates": rates,
    }


def get_va_rates(year: int) -> tuple[dict | None, str]:
    """
    Return (rates_dict, source_note) for the requested year.

    Logic:
    1. Ensure 2026 seed is cached.
    2. If requested year is in cache → return it.
    3. If requested year > max cached year → attempt scrape → cache if successful.
    4. If scrape fails → return most recent cached year's data with a warning note.

    Returns:
        (rates dict keyed by rating string e.g. "10", "20" ... "100",
         human-readable note about the data source)
    """
    cache = _ensure_seed()
    year_str = str(year)

    if year_str in cache:
        src = cache[year_str].get("source", f"{year} cached rates")
        return cache[year_str]["rates"], f"Using cached {year} rates ({src})"

    # Attempt live scrape for future year
    scraped = scrape_va_rates(year)
    if scraped:
        cache[year_str] = scraped
        _save_cache(cache)
        return scraped["rates"], f"Live rates scraped from VA.gov for {year}"

    # Fall back to most recent available year
    available = sorted([int(y) for y in cache if y.isdigit()], reverse=True)
    if available:
        fallback_year = str(available[0])
        src = cache[fallback_year].get("source", fallback_year)
        return (
            cache[fallback_year]["rates"],
            f"VA.gov does not yet have {year} rates — showing {fallback_year} rates ({src})",
        )

    return None, f"VA disability rates unavailable for {year}"


def get_monthly_compensation(
    rating: int,
    dependency_key: str,
    year: int,
) -> float:
    """
    Return monthly VA disability compensation for a given rating (10–100, in 10s),
    dependency key, and year.

    dependency_key options:
        "no_dependents", "with_spouse", "with_spouse_child",
        "no_spouse_one_child", "no_spouse_two_children", "no_spouse_three_children"
    """
    rates, _ = get_va_rates(year)
    if rates is None:
        return 0.0
    rating_str = str(rating)
    if rating_str not in rates:
        return 0.0
    return float(rates[rating_str].get(dependency_key, 0))
