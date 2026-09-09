"""
DoD military retirement system calculations.

Supports: High-3, BRS (Blended Retirement System), Final Pay, REDUX.
Also includes SBP (Survivor Benefit Plan) and CRDP/CRSC concurrent receipt.

Pay grades: E-1 through E-9, W-1 through W-5, O-1 through O-10.
Pay tables use 2026 monthly basic pay (3.8% raise effective Jan 1, 2026).
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# 2026 Monthly Basic Pay Tables (DoD DFAS, effective Jan 1, 2026)
# Format: {grade: {years_of_service: monthly_pay}}
# Years-of-service keys represent "under N years" thresholds.
# ---------------------------------------------------------------------------

_PAY_2026: dict[str, dict[int, float]] = {
    # Enlisted
    "E-1":  {2: 2407.20, 3: 2407.20, 999: 2407.20},
    "E-2":  {2: 2697.90, 999: 2697.90},
    "E-3":  {2: 2836.80, 3: 3020.40, 4: 3020.40, 999: 3020.40},
    "E-4":  {2: 3140.40, 3: 3354.00, 4: 3556.50, 6: 3682.50, 999: 3682.50},
    "E-5":  {2: 3343.50, 3: 3565.50, 4: 3694.50, 6: 4110.30, 8: 4314.60,
             10: 4395.00, 12: 4466.40, 999: 4466.40},
    "E-6":  {2: 3643.50, 3: 3934.50, 4: 4063.50, 6: 4351.50, 8: 4629.00,
             10: 4759.50, 12: 4900.50, 14: 5031.90, 16: 5135.40, 18: 5244.00,
             20: 5354.40, 22: 5354.40, 999: 5354.40},
    "E-7":  {2: 4208.40, 3: 4589.10, 4: 4720.80, 6: 4873.50, 8: 5041.50,
             10: 5247.90, 12: 4968.00, 14: 5137.50, 16: 5340.60, 18: 5559.00,
             20: 5761.20, 22: 5956.80, 24: 6092.10, 26: 6236.70, 999: 6236.70},
    "E-8":  {6: 5821.50, 8: 6043.50, 10: 6302.40, 12: 6532.80, 14: 6722.10,
             16: 6989.70, 18: 7195.20, 20: 7393.50, 22: 7589.10, 24: 7782.30,
             26: 7980.60, 999: 7980.60},
    "E-9":  {8: 6720.90, 10: 6961.50, 12: 7189.20, 14: 7451.40, 16: 7736.40,
             18: 8022.90, 20: 8320.80, 22: 8627.40, 24: 8947.50, 26: 9261.00,
             38: 9584.10, 999: 9584.10},

    # Warrant Officers
    "W-1":  {2: 4150.20, 3: 4374.00, 4: 4543.50, 6: 4872.00, 8: 5098.50,
             10: 5395.80, 12: 5618.10, 14: 5842.80, 16: 6069.00, 18: 6287.40,
             20: 6287.40, 999: 6287.40},
    "W-2":  {2: 4774.50, 4: 5007.60, 6: 5265.00, 8: 5514.90, 10: 5761.80,
             12: 5996.70, 14: 6248.40, 16: 6497.10, 18: 6744.60, 20: 6996.90,
             22: 7241.10, 999: 7241.10},
    "W-3":  {2: 5522.10, 4: 5738.70, 6: 6011.70, 8: 6302.10, 10: 6591.30,
             12: 6883.80, 14: 7173.90, 16: 7462.50, 18: 7750.80, 20: 8042.70,
             22: 8329.50, 24: 8329.50, 999: 8329.50},
    "W-4":  {2: 6083.40, 4: 6355.80, 6: 6625.50, 8: 6893.10, 10: 7263.90,
             12: 7634.40, 14: 8005.50, 16: 8376.00, 18: 8676.30, 20: 9082.20,
             22: 9399.30, 24: 9721.50, 26: 10047.30, 999: 10047.30},
    "W-5":  {20: 9741.60, 22: 10064.40, 24: 10064.40, 26: 10064.40, 999: 10064.40},

    # Commissioned Officers
    "O-1":  {2: 4150.20, 3: 4325.70, 4: 4325.70, 999: 4325.70},
    "O-2":  {2: 4788.00, 3: 5462.70, 4: 5588.10, 6: 5588.10, 999: 5588.10},
    "O-3":  {2: 5535.60, 3: 6270.60, 4: 6754.20, 6: 7831.20, 8: 8054.40,
             10: 8376.60, 12: 8494.20, 14: 8494.20, 999: 8494.20},
    "O-4":  {2: 6509.40, 4: 7541.40, 6: 8046.30, 8: 8593.80, 10: 9420.00,
             12: 9804.60, 14: 10044.30, 16: 10044.30, 999: 10044.30},
    "O-5":  {2: 7583.40, 4: 8647.80, 6: 9247.80, 8: 9533.10, 10: 10110.30,
             12: 10648.80, 14: 11103.60, 16: 11484.90, 18: 11799.90,
             20: 11799.90, 999: 11799.90},
    "O-6":  {2: 9107.40, 4: 10009.20, 6: 10662.00, 8: 10662.00, 10: 10794.90,
             12: 11121.00, 14: 11697.30, 16: 12524.10, 18: 13201.80,
             20: 13668.00, 22: 14110.20, 999: 14110.20},
    "O-7":  {2: 13340.40, 4: 13340.40, 6: 13497.90, 8: 13838.40,
             10: 14354.40, 12: 14783.70, 14: 15342.60, 16: 16089.60,
             18: 16089.60, 20: 17029.20, 22: 17029.20, 999: 17029.20},
    "O-8":  {2: 16079.40, 4: 16637.70, 6: 17028.00, 8: 17472.90,
             10: 18150.00, 12: 18477.00, 14: 18995.10, 16: 18995.10,
             18: 18995.10, 999: 18999.00},  # capped
    "O-9":  {2: 18999.00, 999: 18999.00},  # Executive Schedule Level II cap
    "O-10": {2: 18999.00, 999: 18999.00},  # Executive Schedule Level II cap
}

# Executive Schedule Level II cap (applies to O-7+)
_EXEC_SCHEDULE_CAP = 18_999.00

PAY_TABLES: dict[int, dict] = {2026: _PAY_2026}

BRANCHES = ["Army", "Navy", "Marine Corps", "Air Force", "Space Force", "Coast Guard"]

# BRS Continuation Pay multipliers (Active Component defaults)
# Range varies by branch and negotiation (2.5×–13× monthly base)
_BRS_CONT_PAY_DEFAULT_MULTIPLIER = 2.5  # minimum active duty

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def get_base_pay(grade: str, years_service: int, year: int = 2026) -> float:
    """
    Return monthly basic pay for a given grade and years of service.
    Falls back to 2026 table for any unsupported year.
    """
    table = PAY_TABLES.get(year, _PAY_2026)
    grade_table = table.get(grade.upper())
    if not grade_table:
        return 0.0
    # Find the highest applicable threshold
    applicable = 0.0
    for threshold, pay in sorted(grade_table.items()):
        if years_service < threshold:
            return pay
        applicable = pay
    return applicable


def _retirement_cola(base: float, years_until_retirement: int = 0) -> float:
    """Placeholder for COLA projections; returns base unchanged by default."""
    return base


# ---------------------------------------------------------------------------
# High-3 Retirement System
# ---------------------------------------------------------------------------

def compute_high3(years_served: int, avg_high3_monthly: float) -> dict:
    """
    High-3 retirement: 2.5% × years × average of 3 highest years' monthly base pay.

    Args:
        years_served:       total active-duty years at retirement
        avg_high3_monthly:  average of the 3 highest years' monthly basic pay

    Returns dict with monthly and annual retired pay, multiplier, and notes.
    """
    multiplier = min(0.025 * years_served, 0.75)  # capped at 75% at 30 years
    monthly_retired = multiplier * avg_high3_monthly
    annual_retired = monthly_retired * 12
    return {
        "system": "High-3",
        "multiplier": multiplier,
        "monthly_retired_pay": round(monthly_retired, 2),
        "annual_retired_pay": round(annual_retired, 2),
        "sbp_cost_monthly": None,  # computed separately
        "notes": (
            f"{years_served} yrs × 2.5% = {multiplier*100:.1f}% of avg high-3 pay."
            " Max 75% at 30 years."
        ),
    }


# ---------------------------------------------------------------------------
# Blended Retirement System (BRS)
# ---------------------------------------------------------------------------

def compute_brs(
    years_served: int,
    avg_high3_monthly: float,
    member_tsp_pct: float = 5.0,
    continuation_pay_multiplier: float = _BRS_CONT_PAY_DEFAULT_MULTIPLIER,
    monthly_base_at_12_years: float = 0.0,
    component: str = "active",
) -> dict:
    """
    BRS retirement: pension + TSP matching + continuation pay.

    Pension = 2.0% × years × avg high-3 monthly base pay.
    TSP:
      - Government auto-contributes 1% of basic pay after 60 days service.
      - Matches up to 4% more (dollar-for-dollar on first 3%, $0.50 per $1 on next 2%).
      - Max government contribution = 5% when member contributes ≥ 5%.
    Continuation Pay:
      - Paid at 12 YOS as lump sum = multiplier × monthly base pay.
      - Active: 2.5× – 13× (branch-dependent). Reserve: 0.5× – 6×.

    Args:
        years_served:                   years at retirement
        avg_high3_monthly:              avg of 3 highest years' monthly base pay
        member_tsp_pct:                 member's TSP contribution % (0–100)
        continuation_pay_multiplier:    multiplier applied at 12 YOS
        monthly_base_at_12_years:       base pay at 12 YOS (for continuation pay calc)
        component:                      "active" or "reserve"

    Returns dict with detailed BRS breakdown.
    """
    # Pension
    multiplier = min(0.020 * years_served, 0.60)  # 60% cap at 30 years
    monthly_pension = multiplier * avg_high3_monthly
    annual_pension = monthly_pension * 12

    # TSP matching (current-year estimate using avg pay as proxy)
    # Government: 1% auto + match up to 4%
    member_pct = min(float(member_tsp_pct), 100.0) / 100.0
    auto_contrib = 0.01 * avg_high3_monthly
    if member_pct >= 0.03:
        match_tier1 = 0.03 * avg_high3_monthly      # 100% match on first 3%
    else:
        match_tier1 = member_pct * avg_high3_monthly
    if member_pct >= 0.05:
        match_tier2 = 0.005 * avg_high3_monthly      # 50% match on 4th–5th %
    elif member_pct > 0.03:
        match_tier2 = (member_pct - 0.03) * 0.5 * avg_high3_monthly
    else:
        match_tier2 = 0.0
    govt_tsp_monthly = auto_contrib + match_tier1 + match_tier2
    member_tsp_monthly = member_pct * avg_high3_monthly
    total_tsp_monthly = govt_tsp_monthly + member_tsp_monthly
    annual_tsp_total = total_tsp_monthly * 12

    # Continuation Pay (one-time at 12 YOS)
    cont_pay = continuation_pay_multiplier * monthly_base_at_12_years

    return {
        "system": "BRS",
        "multiplier": multiplier,
        "monthly_pension": round(monthly_pension, 2),
        "annual_pension": round(annual_pension, 2),
        "member_tsp_monthly": round(member_tsp_monthly, 2),
        "govt_tsp_monthly": round(govt_tsp_monthly, 2),
        "total_tsp_monthly": round(total_tsp_monthly, 2),
        "annual_tsp_total": round(annual_tsp_total, 2),
        "continuation_pay_lump_sum": round(cont_pay, 2),
        "notes": (
            f"{years_served} yrs × 2.0% = {multiplier*100:.1f}% pension. "
            f"TSP: member {member_tsp_pct:.0f}% + govt ~{govt_tsp_monthly/avg_high3_monthly*100:.1f}% match."
        ),
    }


# ---------------------------------------------------------------------------
# Final Pay (pre-Sep 8, 1980)
# ---------------------------------------------------------------------------

def compute_final_pay(years_served: int, final_monthly_base: float) -> dict:
    """
    Final Pay: 2.5% × years × final month's basic pay.
    Only for service members who entered before September 8, 1980.
    """
    multiplier = min(0.025 * years_served, 0.75)
    monthly = multiplier * final_monthly_base
    annual = monthly * 12
    return {
        "system": "Final Pay",
        "multiplier": multiplier,
        "monthly_retired_pay": round(monthly, 2),
        "annual_retired_pay": round(annual, 2),
        "notes": (
            f"{years_served} yrs × 2.5% = {multiplier*100:.1f}% of final monthly base pay."
            " Only available for entrants before Sep 8, 1980."
        ),
    }


# ---------------------------------------------------------------------------
# REDUX (Career Status Bonus)
# ---------------------------------------------------------------------------

def compute_redux(
    years_served: int,
    avg_high3_monthly: float,
    took_csb: bool = True,
    current_age: int = 40,
) -> dict:
    """
    REDUX: reduced multiplier + optional $30K Career Status Bonus at 15 YOS.

    Reduced multiplier: 2.5% per year but with 1% reduction per year below 30.
    COLA: reduced by 1% per year relative to CPI until age 62, then restored.

    Args:
        years_served:       years at retirement
        avg_high3_monthly:  avg of 3 highest years' monthly base pay
        took_csb:           True if $30K Career Status Bonus was taken at 15 YOS
        current_age:        for estimating COLA restoration timeline

    Returns dict with REDUX-specific breakdown.
    """
    years_below_30 = max(0, 30 - years_served)
    # REDUX multiplier = max(0, 2.5% * years - 1% * years_below_30)
    gross_multiplier = 0.025 * years_served
    redux_reduction = 0.01 * years_below_30
    multiplier = max(0.0, gross_multiplier - redux_reduction)

    monthly_retired = multiplier * avg_high3_monthly
    annual_retired = monthly_retired * 12

    years_to_62 = max(0, 62 - current_age)

    return {
        "system": "REDUX",
        "multiplier": multiplier,
        "gross_multiplier": gross_multiplier,
        "redux_reduction": redux_reduction,
        "monthly_retired_pay": round(monthly_retired, 2),
        "annual_retired_pay": round(annual_retired, 2),
        "csb_received": 30_000 if took_csb else 0,
        "years_to_cola_restoration": years_to_62,
        "notes": (
            f"REDUX: {gross_multiplier*100:.1f}% - {redux_reduction*100:.1f}% reduction"
            f" = {multiplier*100:.1f}%. "
            f"{'$30K CSB received. ' if took_csb else ''}"
            f"Full COLA restores at age 62 ({years_to_62} yrs)."
        ),
    }


# ---------------------------------------------------------------------------
# Survivor Benefit Plan (SBP)
# ---------------------------------------------------------------------------

def compute_sbp(
    annual_retired_pay: float,
    base_amount: float | None = None,
) -> dict:
    """
    SBP: 6.5% of base amount; provides 55% of base amount to survivor.

    base_amount defaults to annual_retired_pay if not specified.
    """
    base = base_amount if base_amount is not None else annual_retired_pay
    premium_annual = base * 0.065
    survivor_benefit_annual = base * 0.55
    return {
        "sbp_base": round(base, 2),
        "premium_annual": round(premium_annual, 2),
        "premium_monthly": round(premium_annual / 12, 2),
        "survivor_benefit_annual": round(survivor_benefit_annual, 2),
        "survivor_benefit_monthly": round(survivor_benefit_annual / 12, 2),
    }


# ---------------------------------------------------------------------------
# Chapter 61 Disability Retirement
# ---------------------------------------------------------------------------

def compute_disability_retirement(
    disability_pct: float,
    years_served: float,
    avg_high3_monthly: float,
) -> dict:
    """
    Chapter 61 disability retirement (10 USC §1201 / §1204).

    DoD disability pay = max(
        disability_pct × avg_high3_monthly,       # disability method
        2.5% × years × avg_high3_monthly          # longevity method (High-3)
    )
    Cap: 75% of avg high-3.

    Fully non-taxable under IRC §104(a)(4).
    Available to service members separated for unfitting disability (any YOS).

    For members with < 20 YOS: VA compensation offsets DoD disability pay
    dollar-for-dollar (no CRDP available). CRSC can restore the offset if
    the disability is combat-related.

    Args:
        disability_pct:     DoD combined disability rating (0-100 scale OR 0.0-1.0)
        years_served:       actual years of service at retirement
        avg_high3_monthly:  average of 3 highest years' monthly basic pay
    """
    if disability_pct > 1.0:
        disability_pct = disability_pct / 100.0
    disability_pct = min(disability_pct, 0.75)  # statutory 75% cap

    disability_monthly = disability_pct * avg_high3_monthly

    longevity_pct = min(0.025 * years_served, 0.75)
    longevity_monthly = longevity_pct * avg_high3_monthly

    use_method = "disability" if disability_monthly >= longevity_monthly else "longevity"
    monthly_retired = max(disability_monthly, longevity_monthly)
    annual_retired = monthly_retired * 12

    return {
        "system": "Disability (Ch. 61)",
        "disability_pct": disability_pct,
        "longevity_pct": longevity_pct,
        "method_used": use_method,
        "disability_monthly": round(disability_monthly, 2),
        "longevity_monthly": round(longevity_monthly, 2),
        "monthly_retired_pay": round(monthly_retired, 2),
        "annual_retired_pay": round(annual_retired, 2),
        "is_taxable": False,
        "notes": (
            f"Disability method: {disability_pct*100:.0f}% x high-3 = "
            f"${disability_monthly:,.2f}/mo. "
            f"Longevity method: {longevity_pct*100:.1f}% x high-3 = "
            f"${longevity_monthly:,.2f}/mo. "
            f"Using {use_method} method. Non-taxable: IRC §104(a)(4)."
        ),
    }


# ---------------------------------------------------------------------------
# Concurrent Receipt: CRDP vs CRSC
# ---------------------------------------------------------------------------

def compute_concurrent_receipt(
    annual_retired_pay: float,
    va_monthly_compensation: float,
    va_rating: int,
    is_combat_related: bool = False,
    years_served: float = 0,
    is_disability_retirement: bool = False,
) -> dict:
    """
    Compute concurrent receipt options.

    CRDP (Concurrent Retirement and Disability Pay):
      - Requires 20+ years of service AND VA rating ≥ 50%.
      - Restores retired pay that was previously offset dollar-for-dollar by VA pay.
      - Under CRDP, veteran receives BOTH full military retirement AND full VA compensation.

    CRSC (Combat-Related Special Compensation):
      - Alternative to CRDP for combat-related disabilities.
      - Non-taxable (VA compensation rates, not taxable like retired pay).
      - Available to < 20-year disability retirees with combat-related disability.

    For Chapter 61 (< 20 YOS) disability retirees without CRSC:
      - VA offsets DoD disability pay dollar-for-dollar.
      - Effective total income = higher of (DoD disability pay, VA pay).

    Returns comparison of both options.
    """
    va_annual = va_monthly_compensation * 12
    eligible_crdp = years_served >= 20 and va_rating >= 50

    if eligible_crdp:
        crdp_total = annual_retired_pay + va_annual
        crdp_notes = (
            "CRDP: full military retired pay (taxable) + full VA disability (non-taxable). "
            "No offset."
        )
    else:
        if years_served < 20:
            crdp_total = max(annual_retired_pay, va_annual)
            crdp_notes = (
                "CRDP requires 20+ years of service. "
                "VA offsets DoD disability pay dollar-for-dollar — "
                "effective total = higher of the two."
            )
        else:
            crdp_total = annual_retired_pay
            crdp_notes = "CRDP requires VA rating ≥ 50%."

    if is_combat_related and va_rating >= 10:
        crsc_annual = va_annual
        crsc_total = annual_retired_pay + crsc_annual
        crsc_notes = (
            "CRSC restores VA offset as non-taxable compensation. "
            "Total = full DoD pay + full VA pay. "
            "Typically better for < 20-year disability retirees."
        )
    else:
        crsc_total = annual_retired_pay
        crsc_notes = "CRSC requires combat-related disability determination."

    return {
        "eligible_crdp": eligible_crdp,
        "crdp_annual_total": round(crdp_total, 2),
        "crdp_notes": crdp_notes,
        "eligible_crsc": is_combat_related and va_rating >= 10,
        "crsc_annual_total": round(crsc_total, 2),
        "crsc_notes": crsc_notes,
        "va_annual": round(va_annual, 2),
        "years_served": years_served,
    }
