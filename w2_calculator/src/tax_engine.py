"""
Federal income tax, FICA, and retirement deduction calculations.

Supports tax years 2025 and 2026.  All dollar amounts are annual unless noted.

2026 key changes (OBBBA + inflation):
  - Standard deductions raised ~2.2%
  - SS wage base: $184,500 (up from $176,100)
  - 401k limit: $24,500 (up from $23,500)
  - IRA limit: $7,500 (up from $7,000)
  - New OBBBA deductions: senior ($6K), overtime ($12.5K/$25K), SALT $40K
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Federal tax bracket tables
# Format: {year: {filing_status: [(threshold, rate), ...]}}
# Each tuple means: income up to `threshold` is taxed at `rate`.
# The last entry uses float('inf') as threshold.
# ---------------------------------------------------------------------------

_BRACKETS: dict[int, dict[str, list[tuple[float, float]]]] = {
    2025: {
        "single": [
            (11_925, 0.10),
            (48_475, 0.12),
            (103_350, 0.22),
            (197_300, 0.24),
            (250_525, 0.32),
            (626_350, 0.35),
            (float("inf"), 0.37),
        ],
        "mfj": [
            (23_850, 0.10),
            (96_950, 0.12),
            (206_700, 0.22),
            (394_600, 0.24),
            (501_050, 0.32),
            (751_600, 0.35),
            (float("inf"), 0.37),
        ],
        "mfs": [  # mirrors single
            (11_925, 0.10),
            (48_475, 0.12),
            (103_350, 0.22),
            (197_300, 0.24),
            (250_525, 0.32),
            (626_350, 0.35),
            (float("inf"), 0.37),
        ],
        "hoh": [
            (17_000, 0.10),
            (64_850, 0.12),
            (103_350, 0.22),
            (197_300, 0.24),
            (250_525, 0.32),
            (626_350, 0.35),
            (float("inf"), 0.37),
        ],
    },
    2026: {
        # IRS Rev. Proc. 2025-32 (OBBBA inflation adjustments)
        # Bottom 2 brackets: +4% inflation adjustment
        # Upper brackets: +2.3% inflation adjustment
        "single": [
            (12_400, 0.10),
            (50_400, 0.12),
            (105_700, 0.22),
            (201_775, 0.24),
            (256_225, 0.32),
            (640_600, 0.35),
            (float("inf"), 0.37),
        ],
        "mfj": [
            (24_800, 0.10),
            (100_800, 0.12),
            (211_400, 0.22),
            (403_550, 0.24),
            (512_450, 0.32),
            (768_700, 0.35),
            (float("inf"), 0.37),
        ],
        "mfs": [  # mirrors single
            (12_400, 0.10),
            (50_400, 0.12),
            (105_700, 0.22),
            (201_775, 0.24),
            (256_225, 0.32),
            (640_600, 0.35),
            (float("inf"), 0.37),
        ],
        "hoh": [
            # HoH: wider 10%/12% brackets; upper brackets same as single
            (17_700, 0.10),
            (67_450, 0.12),
            (105_700, 0.22),
            (201_775, 0.24),
            (256_225, 0.32),
            (640_600, 0.35),
            (float("inf"), 0.37),
        ],
    },
}

_STANDARD_DEDUCTION: dict[int, dict[str, float]] = {
    2025: {"single": 15_750, "mfj": 31_500, "mfs": 15_750, "hoh": 23_850},
    2026: {"single": 16_100, "mfj": 32_200, "mfs": 16_100, "hoh": 24_150},
}

# Additional standard deduction for age 65+ (per taxpayer)
_SENIOR_ADDL_DEDUCTION: dict[int, dict[str, float]] = {
    2025: {"single": 2_000, "mfj": 1_600, "mfs": 1_600, "hoh": 2_000},
    2026: {"single": 2_050, "mfj": 1_650, "mfs": 1_650, "hoh": 2_050},
}

# FICA
_SS_WAGE_BASE: dict[int, float] = {2025: 176_100, 2026: 184_500}
_SS_RATE = 0.062
_MEDICARE_RATE = 0.0145
_ADDL_MEDICARE_RATE = 0.009
_ADDL_MEDICARE_THRESHOLD: dict[str, float] = {
    "single": 200_000, "mfj": 250_000, "mfs": 125_000, "hoh": 200_000,
}

# Retirement contribution limits
_RETIREMENT_LIMITS: dict[int, dict] = {
    2025: {
        "401k": 23_500,
        "401k_catchup_standard": 7_500,   # ages 50-59, 64+
        "401k_catchup_super": 11_250,       # ages 60-63 (SECURE 2.0)
        "ira": 7_000,
        "ira_catchup": 1_000,
    },
    2026: {
        "401k": 24_500,
        "401k_catchup_standard": 8_000,
        "401k_catchup_super": 11_250,
        "ira": 7_500,
        "ira_catchup": 1_100,
    },
}

# Traditional IRA deductibility phaseout (with workplace plan)
_TRAD_IRA_PHASEOUT: dict[int, dict[str, tuple[float, float]]] = {
    2025: {"single": (79_000, 89_000), "mfj": (126_000, 146_000),
           "mfs": (0, 10_000), "hoh": (79_000, 89_000)},
    2026: {"single": (81_000, 91_000), "mfj": (129_000, 149_000),
           "mfs": (0, 10_000), "hoh": (81_000, 91_000)},
}

# Roth IRA contribution phaseout
_ROTH_IRA_PHASEOUT: dict[int, dict[str, tuple[float, float]]] = {
    2025: {"single": (150_000, 165_000), "mfj": (236_000, 246_000),
           "mfs": (0, 10_000), "hoh": (150_000, 165_000)},
    2026: {"single": (153_000, 168_000), "mfj": (242_000, 252_000),
           "mfs": (0, 10_000), "hoh": (153_000, 168_000)},
}

# OBBBA senior deduction (2026+ only)
_SENIOR_OBBBA_DEDUCTION = 6_000
_SENIOR_OBBBA_PHASEOUT_START: dict[str, float] = {
    "single": 75_000, "mfj": 150_000, "mfs": 75_000, "hoh": 75_000,
}
_SENIOR_OBBBA_PHASEOUT_RATE = 0.06  # 6 cents per dollar over threshold

PAY_PERIODS: dict[str, int] = {
    "Annual": 1,
    "Monthly": 12,
    "Semi-Monthly": 24,
    "Biweekly": 26,
    "Weekly": 52,
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def _phaseout_ratio(income: float, lo: float, hi: float) -> float:
    """Return the fraction 0.0–1.0 of benefit remaining (0 = fully phased out)."""
    if income <= lo:
        return 1.0
    if income >= hi:
        return 0.0
    return 1.0 - (income - lo) / (hi - lo)


# ---------------------------------------------------------------------------
# Federal income tax
# ---------------------------------------------------------------------------

def compute_federal_tax(taxable_income: float, filing_status: str, year: int) -> dict:
    """
    Compute federal income tax using progressive brackets.

    Returns:
        {
          "tax": float,
          "marginal_rate": float,
          "effective_rate": float,
          "breakdown": [{"rate": float, "income": float, "tax": float}]
        }
    """
    brackets = _BRACKETS[year][filing_status]
    tax = 0.0
    prev = 0.0
    marginal = 0.0
    breakdown = []

    for threshold, rate in brackets:
        if taxable_income <= 0:
            break
        taxable_in_bracket = min(taxable_income, threshold) - prev
        if taxable_in_bracket <= 0:
            prev = threshold
            continue
        bracket_tax = taxable_in_bracket * rate
        tax += bracket_tax
        breakdown.append({
            "rate": rate,
            "income": taxable_in_bracket,
            "tax": bracket_tax,
        })
        marginal = rate
        if taxable_income <= threshold:
            break
        prev = threshold

    effective = tax / taxable_income if taxable_income > 0 else 0.0
    return {"tax": tax, "marginal_rate": marginal, "effective_rate": effective,
            "breakdown": breakdown}


# ---------------------------------------------------------------------------
# FICA
# ---------------------------------------------------------------------------

def compute_fica(gross_wages: float, filing_status: str, year: int) -> dict:
    """
    Compute Social Security + Medicare taxes on W-2 wages.

    Returns:
        {
          "ss_tax": float,
          "medicare_tax": float,
          "additional_medicare_tax": float,
          "total_fica": float,
        }
    """
    wage_base = _SS_WAGE_BASE[year]
    ss_tax = min(gross_wages, wage_base) * _SS_RATE
    medicare_tax = gross_wages * _MEDICARE_RATE
    addl_threshold = _ADDL_MEDICARE_THRESHOLD[filing_status]
    additional_medicare = max(0.0, gross_wages - addl_threshold) * _ADDL_MEDICARE_RATE

    return {
        "ss_tax": ss_tax,
        "medicare_tax": medicare_tax,
        "additional_medicare_tax": additional_medicare,
        "total_fica": ss_tax + medicare_tax + additional_medicare,
    }


# ---------------------------------------------------------------------------
# 401k / IRA contribution limits and deductibility
# ---------------------------------------------------------------------------

def max_401k_contribution(age: int, year: int) -> float:
    """Return maximum allowable 401k contribution for a given age and year."""
    limits = _RETIREMENT_LIMITS[year]
    base = limits["401k"]
    if age >= 60 and age <= 63:
        return base + limits["401k_catchup_super"]
    if age >= 50:
        return base + limits["401k_catchup_standard"]
    return base


def max_ira_contribution(age: int, year: int) -> float:
    """Return maximum allowable IRA contribution for a given age and year."""
    limits = _RETIREMENT_LIMITS[year]
    base = limits["ira"]
    if age >= 50:
        return base + limits["ira_catchup"]
    return base


def traditional_ira_deductible_amount(
    contribution: float,
    agi: float,
    filing_status: str,
    has_workplace_plan: bool,
    year: int,
) -> float:
    """
    Return the deductible portion of a Traditional IRA contribution.

    If the taxpayer (or spouse) has a workplace retirement plan, the
    deductible amount phases out based on MAGI. Without a workplace plan,
    the full contribution is deductible regardless of income.
    """
    if not has_workplace_plan:
        return contribution
    lo, hi = _TRAD_IRA_PHASEOUT[year][filing_status]
    ratio = _phaseout_ratio(agi, lo, hi)
    return contribution * ratio


def roth_ira_eligible_amount(
    desired: float,
    agi: float,
    filing_status: str,
    age: int,
    year: int,
) -> float:
    """Return the allowable Roth IRA contribution after income phaseout."""
    limit = max_ira_contribution(age, year)
    capped = min(desired, limit)
    lo, hi = _ROTH_IRA_PHASEOUT[year][filing_status]
    ratio = _phaseout_ratio(agi, lo, hi)
    return capped * ratio


# ---------------------------------------------------------------------------
# OBBBA deductions (2026+)
# ---------------------------------------------------------------------------

def _senior_obbba_deduction(num_qualifying: int, agi: float, filing_status: str) -> float:
    """
    Compute the OBBBA senior deduction for 2026.
    $6,000 per qualifying taxpayer (65+), phases out at 6% over threshold.
    """
    gross_deduction = _SENIOR_OBBBA_DEDUCTION * num_qualifying
    threshold = _SENIOR_OBBBA_PHASEOUT_START[filing_status]
    if agi <= threshold:
        return gross_deduction
    reduction = (agi - threshold) * _SENIOR_OBBBA_PHASEOUT_RATE
    return max(0.0, gross_deduction - reduction)


# ---------------------------------------------------------------------------
# Full W-2 calculation
# ---------------------------------------------------------------------------

def compute_full_w2(inputs: dict) -> dict:
    """
    Compute full W-2 take-home pay analysis.

    Required inputs:
        gross_salary:           float   - annual gross W-2 wages
        filing_status:          str     - "single" | "mfj" | "mfs" | "hoh"
        year:                   int     - 2025 or 2026
        state_tax:              float   - state income tax (pre-computed by state_tax module)
        pay_frequency:          str     - key from PAY_PERIODS

    Optional retirement:
        traditional_401k:       float   - pre-tax 401k contribution
        roth_401k:              float   - Roth 401k contribution (post-tax)
        traditional_ira:        float   - Traditional IRA contribution
        roth_ira:               float   - Roth IRA contribution
        age:                    int     - taxpayer's age (for catch-up limits)
        has_workplace_plan:     bool    - for Traditional IRA deductibility
        prior_year_fica_wages:  float   - for Roth catch-up requirement check

    Optional OBBBA (2026):
        overtime_wages:         float   - deductible overtime wages (max $12.5K / $25K MFJ)
        num_senior_taxpayers:   int     - qualifying taxpayers aged 65+ (0/1/2)
        salt_itemized:          float   - SALT if itemizing (capped at $40K in 2026)
        itemize:                bool    - True to itemize instead of standard deduction

    Returns a dict with full breakdown suitable for UI display.
    """
    gross = float(inputs["gross_salary"])
    fs = inputs["filing_status"]
    year = int(inputs["year"])
    pay_freq = inputs.get("pay_frequency", "Biweekly")
    periods = PAY_PERIODS[pay_freq]

    age = int(inputs.get("age", 40))
    has_workplace = bool(inputs.get("has_workplace_plan", True))
    prior_fica = float(inputs.get("prior_year_fica_wages", gross))

    # --- Pre-tax retirement contributions (reduce federal + state AGI) ---
    trad_401k = _clamp(float(inputs.get("traditional_401k", 0)),
                       0, max_401k_contribution(age, year))
    roth_401k = _clamp(float(inputs.get("roth_401k", 0)),
                       0, max_401k_contribution(age, year))
    # 401k combined limit
    total_401k = trad_401k + roth_401k
    limit_401k = max_401k_contribution(age, year)
    if total_401k > limit_401k:
        # Scale down proportionally
        scale = limit_401k / total_401k
        trad_401k *= scale
        roth_401k *= scale

    # Roth catch-up requirement (SECURE 2.0): if prior-year FICA > $150K and
    # employee is 50+, catch-up must be Roth — we just note it, not enforce.
    roth_catchup_required = (age >= 50 and prior_fica > 150_000)

    # W-2 wages subject to FICA = gross (401k doesn't reduce FICA wages)
    fica_wages = gross

    # AGI before IRA = gross - traditional_401k
    agi_before_ira = gross - trad_401k

    # --- IRA ---
    trad_ira_desired = float(inputs.get("traditional_ira", 0))
    roth_ira_desired = float(inputs.get("roth_ira", 0))
    ira_limit = max_ira_contribution(age, year)

    # Combined IRA limit
    total_ira_desired = trad_ira_desired + roth_ira_desired
    if total_ira_desired > ira_limit:
        scale = ira_limit / total_ira_desired
        trad_ira_desired *= scale
        roth_ira_desired *= scale

    trad_ira_deductible = traditional_ira_deductible_amount(
        trad_ira_desired, agi_before_ira, fs, has_workplace, year
    )
    roth_ira_actual = roth_ira_eligible_amount(
        roth_ira_desired, agi_before_ira, fs, age, year
    )

    # AGI after deductible Traditional IRA
    agi = agi_before_ira - trad_ira_deductible

    # --- Deductions ---
    std_ded = _STANDARD_DEDUCTION[year][fs]
    senior_addl = 0.0
    senior_obbba = 0.0
    overtime_ded = 0.0
    salt_cap = 0.0

    num_senior = int(inputs.get("num_senior_taxpayers", 0))
    if num_senior > 0:
        std_ded += _SENIOR_ADDL_DEDUCTION[year][fs] * num_senior

    itemize = bool(inputs.get("itemize", False))
    salt_paid = float(inputs.get("salt_itemized", 0))

    if year >= 2026:
        # Senior OBBBA deduction
        if num_senior > 0:
            senior_obbba = _senior_obbba_deduction(num_senior, agi, fs)

        # Overtime pay deduction
        ot_limit = 25_000 if fs == "mfj" else 12_500
        overtime_wages = float(inputs.get("overtime_wages", 0))
        overtime_ded = min(overtime_wages, ot_limit)

        # SALT cap raised to $40K in 2026
        salt_cap = 40_000
    else:
        salt_cap = 10_000

    if itemize:
        itemized_total = min(salt_paid, salt_cap)
        deduction = max(itemized_total, std_ded)
    else:
        deduction = std_ded

    deduction += senior_obbba + overtime_ded

    # --- Federal taxable income ---
    federal_taxable = max(0.0, agi - deduction)

    # --- Federal income tax ---
    fed_result = compute_federal_tax(federal_taxable, fs, year)

    # --- FICA ---
    fica_result = compute_fica(fica_wages, fs, year)

    # --- State tax (passed in pre-computed) ---
    state_tax = float(inputs.get("state_tax", 0))

    # --- Post-tax deductions (reduce take-home but not taxes) ---
    roth_401k_actual = roth_401k
    roth_ira_actual = min(roth_ira_actual, roth_ira_desired)

    pre_tax_total = trad_401k + trad_ira_deductible
    post_tax_total = roth_401k_actual + roth_ira_actual

    # --- Net take-home ---
    net_annual = (
        gross
        - fed_result["tax"]
        - fica_result["total_fica"]
        - state_tax
        - trad_401k         # pre-tax retirement reduces take-home
        - roth_401k_actual  # post-tax retirement reduces take-home
        - trad_ira_desired  # IRA out-of-pocket regardless of deductibility
        - roth_ira_actual
    )

    net_per_period = net_annual / periods

    effective_total = (
        (fed_result["tax"] + fica_result["total_fica"] + state_tax) / gross
        if gross > 0 else 0.0
    )

    return {
        "gross_annual": gross,
        "agi": agi,
        "federal_taxable_income": federal_taxable,
        "standard_deduction": std_ded,
        "senior_obbba_deduction": senior_obbba,
        "overtime_deduction": overtime_ded,
        "total_deduction": deduction,
        "federal_tax": fed_result["tax"],
        "federal_marginal_rate": fed_result["marginal_rate"],
        "federal_effective_rate": fed_result["effective_rate"],
        "federal_bracket_breakdown": fed_result["breakdown"],
        "ss_tax": fica_result["ss_tax"],
        "medicare_tax": fica_result["medicare_tax"],
        "additional_medicare_tax": fica_result["additional_medicare_tax"],
        "total_fica": fica_result["total_fica"],
        "state_tax": state_tax,
        "traditional_401k": trad_401k,
        "roth_401k": roth_401k_actual,
        "traditional_ira_contribution": trad_ira_desired,
        "traditional_ira_deductible": trad_ira_deductible,
        "roth_ira_contribution": roth_ira_actual,
        "roth_catchup_required": roth_catchup_required,
        "pre_tax_retirement_total": pre_tax_total,
        "post_tax_retirement_total": post_tax_total,
        "net_annual": net_annual,
        "net_per_period": net_per_period,
        "pay_frequency": pay_freq,
        "effective_total_rate": effective_total,
    }
