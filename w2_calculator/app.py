"""
W-2 Salary Calculator
=====================
Computes net take-home pay from gross W-2 wages, accounting for:
  • Federal income tax (2025/2026 brackets, all filing statuses)
  • FICA: Social Security + Medicare (including 0.9% surtax)
  • State income tax (all 50 states + DC)
  • Retirement: Traditional & Roth 401(k) / IRA with 2026 limits
  • Military retirement: High-3, BRS, Final Pay, REDUX
  • VA disability compensation (2026 rates, scraped & cached)

Run: streamlit run app.py
"""

from __future__ import annotations

from pathlib import Path

import plotly.graph_objects as go
import streamlit as st

from src.military import (
    BRANCHES,
    compute_brs,
    compute_concurrent_receipt,
    compute_disability_retirement,
    compute_final_pay,
    compute_high3,
    compute_redux,
    compute_sbp,
    get_base_pay,
)
from src.state_tax import all_states, compute_state_tax, lookup_state_from_zip
from src.tax_engine import (
    PAY_PERIODS,
    compute_full_w2,
    max_401k_contribution,
    max_ira_contribution,
)
from src.va_scraper import get_va_rates, get_monthly_compensation

# ---------------------------------------------------------------------------
# Page config
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="W-2 Salary Calculator",
    page_icon="🧮",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.title("🧮 W-2 Salary Calculator")
st.caption(
    "Compute your federal + state taxes, FICA, retirement contributions, "
    "and military benefits for tax years 2025–2026."
)

# ---------------------------------------------------------------------------
# Helper: format currency
# ---------------------------------------------------------------------------

def _fmt(v: float, decimals: int = 0) -> str:
    fmt = f"{{:,.{decimals}f}}"
    return "$" + fmt.format(abs(v))


def _pct(v: float) -> str:
    return f"{v * 100:.2f}%"


# ---------------------------------------------------------------------------
# Section 1 — Income & Filing
# ---------------------------------------------------------------------------
st.subheader("1. Income & Filing")
col1, col2, col3, col4 = st.columns(4)

with col1:
    gross_salary = st.number_input(
        "Gross Annual Salary",
        min_value=0.0, max_value=10_000_000.0,
        value=85_000.0, step=1_000.0,
        format="%.0f",
        help="Total W-2 wages before any deductions.",
    )

with col2:
    pay_frequency = st.selectbox(
        "Pay Frequency",
        options=list(PAY_PERIODS.keys()),
        index=3,  # Biweekly
    )

with col3:
    tax_year = st.selectbox(
        "Tax Year",
        options=[2026, 2025],
        index=0,
        help="2026 is the default (all rates published). 2025 supported for comparison.",
    )

with col4:
    filing_status_display = st.selectbox(
        "Filing Status",
        options=[
            "Single",
            "Married Filing Jointly",
            "Married Filing Separately",
            "Head of Household",
        ],
        index=0,
    )

_FS_MAP = {
    "Single": "single",
    "Married Filing Jointly": "mfj",
    "Married Filing Separately": "mfs",
    "Head of Household": "hoh",
}
filing_status = _FS_MAP[filing_status_display]

# State / zip row
col_zip, col_state, col_age = st.columns([1, 2, 1])

with col_zip:
    zip_code = st.text_input(
        "Zip Code (auto-detect state)",
        placeholder="e.g. 90210",
        help="Enter your zip code to automatically select your state.",
    )

# Zip lookup (cached in session)
if zip_code:
    cache_key = f"state_for_zip_{zip_code}"
    if cache_key not in st.session_state:
        detected = lookup_state_from_zip(zip_code)
        st.session_state[cache_key] = detected
    detected_state = st.session_state[cache_key]
else:
    detected_state = None

states = all_states()  # [(code, name), ...]
state_codes = [s[0] for s in states]
state_names = [f"{s[0]} — {s[1]}" for s in states]

default_state_idx = 0
if detected_state:
    try:
        default_state_idx = state_codes.index(detected_state)
        with col_zip:
            st.caption(f"Detected: {detected_state}")
    except ValueError:
        pass

with col_state:
    selected_state_display = st.selectbox(
        "State",
        options=state_names,
        index=default_state_idx,
    )
selected_state = selected_state_display.split(" — ")[0]

with col_age:
    age = st.number_input(
        "Your Age",
        min_value=18, max_value=80,
        value=35,
        help="Used to determine 401k/IRA catch-up contribution eligibility.",
    )

# ---------------------------------------------------------------------------
# Section 2 — Retirement Contributions
# ---------------------------------------------------------------------------
st.divider()
st.subheader("2. Retirement Contributions")

_limit_401k = max_401k_contribution(age, tax_year)
_limit_ira = max_ira_contribution(age, tax_year)

col_t401, col_r401, col_tira, col_rira = st.columns(4)

with col_t401:
    traditional_401k = st.number_input(
        f"Traditional 401(k) (max {_fmt(_limit_401k)})",
        min_value=0.0, max_value=float(_limit_401k),
        value=0.0, step=100.0, format="%.0f",
        help="Pre-tax. Reduces your federal and state taxable income.",
    )

with col_r401:
    roth_401k = st.number_input(
        f"Roth 401(k) (shared limit {_fmt(_limit_401k)})",
        min_value=0.0, max_value=float(_limit_401k),
        value=0.0, step=100.0, format="%.0f",
        help="Post-tax. Does NOT reduce taxable income but grows tax-free.",
    )

with col_tira:
    traditional_ira = st.number_input(
        f"Traditional IRA (max {_fmt(_limit_ira)})",
        min_value=0.0, max_value=float(_limit_ira),
        value=0.0, step=100.0, format="%.0f",
        help="May be pre-tax depending on income and workplace plan coverage.",
    )

with col_rira:
    roth_ira = st.number_input(
        f"Roth IRA (max {_fmt(_limit_ira)})",
        min_value=0.0, max_value=float(_limit_ira),
        value=0.0, step=100.0, format="%.0f",
        help="Post-tax. Contribution eligibility phases out at higher incomes.",
    )

col_wp, col_senior = st.columns(2)
with col_wp:
    has_workplace_plan = st.checkbox(
        "Covered by a workplace retirement plan (401k/403b/TSP)?",
        value=True,
        help="Affects Traditional IRA deductibility phaseout thresholds.",
    )
with col_senior:
    num_seniors = st.number_input(
        "Taxpayers age 65+ (for 2026 senior deduction)",
        min_value=0, max_value=2 if filing_status == "mfj" else 1,
        value=1 if age >= 65 else 0,
    )

# OBBBA deductions expander (2026 only)
if tax_year == 2026:
    with st.expander("2026 OBBBA Deductions (optional)", expanded=False):
        col_ot, col_salt = st.columns(2)
        with col_ot:
            ot_limit = 25_000 if filing_status == "mfj" else 12_500
            overtime_wages = st.number_input(
                f"Overtime wages earned (max {_fmt(ot_limit)} deductible)",
                min_value=0.0, max_value=float(ot_limit),
                value=0.0, step=500.0, format="%.0f",
                help="OBBBA allows deducting up to $12,500 ($25,000 MFJ) of overtime pay.",
            )
        with col_salt:
            itemize = st.checkbox("Itemize deductions?", value=False)
            salt_paid = 0.0
            if itemize:
                salt_paid = st.number_input(
                    "SALT paid (cap $40,000 in 2026)",
                    min_value=0.0, max_value=40_000.0,
                    value=0.0, step=500.0, format="%.0f",
                )
else:
    overtime_wages = 0.0
    itemize = False
    salt_paid = 0.0

# ---------------------------------------------------------------------------
# Section 3 — Military (collapsible)
# ---------------------------------------------------------------------------
st.divider()
military_enabled = st.toggle("Include Military Retirement & VA Disability", value=False)

mil_result = None
va_monthly = 0.0
va_year = tax_year
va_note = ""
receipt = None
is_combat = False

if military_enabled:
    st.subheader("3. Military Retirement & VA")

    import datetime

    ret_system = st.radio(
        "Retirement System",
        options=["High-3", "BRS", "Final Pay", "REDUX", "Disability (Ch. 61)"],
        horizontal=True,
        help=(
            "High-3 / BRS for most modern service members. "
            "Final Pay for entrants before Sep 8, 1980. "
            "REDUX is rare (requires $30K CSB election at 15 YOS). "
            "Disability (Ch. 61) for members separated for unfitting disability (any YOS)."
        ),
    )

    grade_options = (
        [f"E-{i}" for i in range(1, 10)]
        + [f"W-{i}" for i in range(1, 6)]
        + [f"O-{i}" for i in range(1, 11)]
    )

    # Disability retirement uses date inputs for automatic YOS calculation
    if ret_system == "Disability (Ch. 61)":
        st.info(
            "Chapter 61 disability retirement: pay = max(disability% × high-3, "
            "longevity formula). Fully non-taxable under IRC §104(a)(4). "
            "VA compensation offsets DoD pay dollar-for-dollar for < 20-year retirees "
            "(CRSC restores the offset for combat-related disabilities)."
        )
        col_dos, col_dor = st.columns(2)
        with col_dos:
            dos = st.date_input(
                "Date of Service Entry (DoS)",
                value=datetime.date(2000, 1, 1),
                min_value=datetime.date(1960, 1, 1),
                max_value=datetime.date.today(),
                help="Date you entered active duty.",
            )
        with col_dor:
            dor = st.date_input(
                "Date of Retirement (DoR)",
                value=datetime.date(2010, 1, 1),
                min_value=datetime.date(1960, 1, 1),
                max_value=datetime.date.today(),
                help="Date you were separated / retired.",
            )
        years_served_raw = max(0.0, (dor - dos).days / 365.25)
        years_served = years_served_raw
        st.caption(
            f"Calculated YOS: **{years_served_raw:.2f} years** "
            f"({dos.strftime('%b %d, %Y')} → {dor.strftime('%b %d, %Y')})"
        )

        col_grade_d, col_branch_d, col_dod_pct = st.columns(3)
        with col_grade_d:
            grade = st.selectbox("Pay Grade at Retirement", grade_options,
                                 index=grade_options.index("O-3") if "O-3" in grade_options else 12)
        with col_branch_d:
            branch = st.selectbox("Branch", BRANCHES, index=0)
        with col_dod_pct:
            dod_disability_pct = st.select_slider(
                "DoD Combined Disability Rating (%)",
                options=list(range(0, 110, 10)),
                value=70,
                help="The DoD-rated combined disability percentage from IDES/LDES.",
            )

        current_monthly = get_base_pay(grade, int(years_served_raw))
        col_hp_d, col_cur_d = st.columns(2)
        with col_hp_d:
            avg_high3_monthly = st.number_input(
                "Avg Monthly Basic Pay (High-3, at retirement)",
                min_value=0.0, max_value=30_000.0,
                value=round(current_monthly, 2),
                step=50.0, format="%.2f",
                help="Average of the 3 highest years' monthly basic pay. "
                     "Auto-filled from 2026 DFAS table — adjust if your DoR was in a prior year.",
            )
        with col_cur_d:
            st.metric(
                f"2026 Table: {grade} at {int(years_served_raw)} YOS",
                _fmt(current_monthly, 2),
            )

        mil_result = compute_disability_retirement(
            disability_pct=dod_disability_pct,
            years_served=years_served_raw,
            avg_high3_monthly=avg_high3_monthly,
        )

    else:
        col_grade, col_yos, col_branch = st.columns(3)
        with col_grade:
            grade = st.selectbox("Pay Grade", grade_options, index=15)  # O-5 default

        with col_yos:
            years_served = st.number_input(
                "Years of Service", min_value=1, max_value=40, value=20
            )

        with col_branch:
            branch = st.selectbox("Branch", BRANCHES, index=0)

        current_monthly = get_base_pay(grade, years_served)
        col_hp, col_cur = st.columns(2)
        with col_hp:
            avg_high3_monthly = st.number_input(
                "Avg Monthly Basic Pay (High-3)",
                min_value=0.0, max_value=30_000.0,
                value=round(current_monthly, 2),
                step=50.0, format="%.2f",
                help=(
                    f"Auto-filled from 2026 DFAS pay table for {grade} at {years_served} YOS. "
                    "Adjust if your actual high-3 average differs."
                ),
            )
        with col_cur:
            st.metric(
                f"2026 Monthly Basic Pay ({grade}, {years_served} YOS)",
                _fmt(current_monthly, 2),
            )

        # System-specific inputs
        if ret_system == "BRS":
            col_tsp, col_cp, col_comp = st.columns(3)
            with col_tsp:
                member_tsp_pct = st.slider(
                    "TSP Contribution %", min_value=0, max_value=100, value=5,
                    help="Contribute ≥5% to get maximum government match (up to 5%).",
                )
            with col_cp:
                cont_pay_multiplier = st.number_input(
                    "Continuation Pay Multiplier (at 12 YOS)",
                    min_value=0.5, max_value=13.0, value=2.5, step=0.5,
                    help="Active duty: 2.5×–13× monthly base pay. Reserve: 0.5×–6×.",
                )
            with col_comp:
                base_at_12 = get_base_pay(grade, 12)
                st.metric("Est. Base Pay at 12 YOS", _fmt(base_at_12, 2))
                monthly_at_12_yos = st.number_input(
                    "Monthly Base Pay at 12 YOS",
                    min_value=0.0, max_value=20_000.0,
                    value=round(base_at_12, 2),
                    step=50.0, format="%.2f",
                )
            mil_result = compute_brs(
                years_served, avg_high3_monthly,
                member_tsp_pct=member_tsp_pct,
                continuation_pay_multiplier=cont_pay_multiplier,
                monthly_base_at_12_years=monthly_at_12_yos,
            )

        elif ret_system == "High-3":
            mil_result = compute_high3(years_served, avg_high3_monthly)

        elif ret_system == "Final Pay":
            final_monthly = st.number_input(
                "Final Month's Basic Pay",
                min_value=0.0, max_value=30_000.0,
                value=round(current_monthly, 2),
                step=50.0, format="%.2f",
                help="Your actual basic pay in the final month of service.",
            )
            mil_result = compute_final_pay(years_served, final_monthly)

        elif ret_system == "REDUX":
            col_csb, col_age_redux = st.columns(2)
            with col_csb:
                took_csb = st.checkbox("Elected $30K Career Status Bonus at 15 YOS", value=True)
            with col_age_redux:
                redux_age = st.number_input("Current Age", min_value=18, max_value=80, value=age)
            mil_result = compute_redux(years_served, avg_high3_monthly, took_csb, redux_age)

    # SBP
    sbp_elected = st.checkbox("Elect Survivor Benefit Plan (SBP)?", value=False,
                               help="6.5% of base amount; provides 55% of base to survivor.")
    sbp_result = None
    if sbp_elected and mil_result:
        annual_ret = mil_result.get("annual_retired_pay") or mil_result.get("annual_pension", 0)
        sbp_result = compute_sbp(annual_ret)

    # VA Disability
    st.divider()
    st.subheader("VA Disability Compensation")
    col_va_toggle, col_va_year = st.columns([3, 1])
    with col_va_toggle:
        va_enabled = st.checkbox("Include VA disability compensation?", value=False)
    with col_va_year:
        va_year = st.selectbox("VA Rate Year", options=[2026, 2025, 2027], index=0)

    if va_enabled:
        rates_dict, va_note = get_va_rates(va_year)
        if rates_dict:
            if va_year > 2026:
                st.info(f"ℹ️ {va_note}")
            col_rating, col_dep = st.columns(2)
            with col_rating:
                va_rating = st.select_slider(
                    "Combined VA Rating",
                    options=[10, 20, 30, 40, 50, 60, 70, 80, 90, 100],
                    value=50,
                )
            with col_dep:
                dep_options = {
                    "No dependents": "no_dependents",
                    "With spouse only": "with_spouse",
                    "With spouse + 1 child": "with_spouse_child",
                    "No spouse, 1 child": "no_spouse_one_child",
                    "No spouse, 2 children": "no_spouse_two_children",
                    "No spouse, 3 children": "no_spouse_three_children",
                }
                dep_label = st.selectbox("Dependency Status", list(dep_options.keys()))
                dep_key = dep_options[dep_label]

            va_monthly = get_monthly_compensation(va_rating, dep_key, va_year)
            col_va1, col_va2 = st.columns(2)
            col_va1.metric(f"Monthly VA Compensation ({va_rating}%)", _fmt(va_monthly, 2))
            col_va2.metric("Annual VA Compensation", _fmt(va_monthly * 12, 2))
            st.caption("VA disability compensation is non-taxable and not reported on W-2.")

            # CRDP / CRSC
            if mil_result:
                annual_ret = mil_result.get("annual_retired_pay") or mil_result.get("annual_pension", 0)
                is_disability_sys = mil_result.get("system") == "Disability (Ch. 61)"
                col_cc = st.columns(2)
                with col_cc[0]:
                    is_combat = st.checkbox("Disability is combat-related? (CRSC eligible)")
                receipt = compute_concurrent_receipt(
                    annual_ret, va_monthly, va_rating, is_combat,
                    years_served=years_served,
                    is_disability_retirement=is_disability_sys,
                )
                with col_cc[1]:
                    if receipt["eligible_crdp"]:
                        st.success(
                            f"CRDP eligible (20+ yrs & rating ≥ 50%). "
                            f"Total: {_fmt(receipt['crdp_annual_total'])}/yr"
                        )
                    elif years_served < 20:
                        st.info(
                            f"CRDP not available (< 20 yrs service). "
                            f"VA offsets DoD pay. Effective total: {_fmt(receipt['crdp_annual_total'])}/yr"
                        )
                    if receipt["eligible_crsc"]:
                        st.success(
                            f"CRSC eligible (combat-related). "
                            f"Est. total: {_fmt(receipt['crsc_annual_total'])}/yr (DoD + VA, non-taxable)"
                        )
        else:
            st.warning(va_note)
            va_enabled = False
    else:
        va_enabled = False

# ---------------------------------------------------------------------------
# Compute W-2 result
# ---------------------------------------------------------------------------

# First pass: compute state tax on approximate AGI
approx_agi = gross_salary - traditional_401k
state_tax = compute_state_tax(approx_agi, selected_state, filing_status, tax_year)

inputs = {
    "gross_salary": gross_salary,
    "filing_status": filing_status,
    "year": tax_year,
    "pay_frequency": pay_frequency,
    "age": age,
    "traditional_401k": traditional_401k,
    "roth_401k": roth_401k,
    "traditional_ira": traditional_ira,
    "roth_ira": roth_ira,
    "has_workplace_plan": has_workplace_plan,
    "state_tax": state_tax,
    "num_senior_taxpayers": num_seniors,
    "overtime_wages": overtime_wages,
    "itemize": itemize,
    "salt_itemized": salt_paid,
}

result = compute_full_w2(inputs)

# Re-compute state tax using actual federal taxable income as proxy for state AGI
state_tax = compute_state_tax(
    result["agi"], selected_state, filing_status, tax_year
)
result["state_tax"] = state_tax
# Adjust net with corrected state tax
result["net_annual"] = (
    gross_salary
    - result["federal_tax"]
    - result["total_fica"]
    - state_tax
    - result["traditional_401k"]
    - result["roth_401k"]
    - result["traditional_ira_contribution"]
    - result["roth_ira_contribution"]
)
periods = PAY_PERIODS[pay_frequency]
result["net_per_period"] = result["net_annual"] / periods

effective_total = (
    (result["federal_tax"] + result["total_fica"] + state_tax) / gross_salary
    if gross_salary > 0 else 0.0
)
result["effective_total_rate"] = effective_total

# ---------------------------------------------------------------------------
# Results Panel
# ---------------------------------------------------------------------------
st.divider()
st.subheader("Results")

# KPI row
k1, k2, k3, k4, k5, k6 = st.columns(6)
k1.metric("Gross Annual", _fmt(gross_salary))
k2.metric("Federal Tax", _fmt(result["federal_tax"]),
          delta=f"-{_pct(result['federal_effective_rate'])} eff.",
          delta_color="inverse")
k3.metric("State Tax", _fmt(state_tax),
          delta=selected_state, delta_color="off")
k4.metric("FICA", _fmt(result["total_fica"]),
          delta=f"SS {_fmt(result['ss_tax'])} + Med {_fmt(result['medicare_tax'])}",
          delta_color="off")
k5.metric("Net Annual", _fmt(result["net_annual"]))
k6.metric(f"Net per {pay_frequency}", _fmt(result["net_per_period"]))

# ---------------------------------------------------------------------------
# Waterfall chart
# ---------------------------------------------------------------------------
st.subheader("Pay Breakdown")

wf_labels = ["Gross Salary"]
wf_values = [gross_salary]
wf_measures = ["absolute"]

def _add_deduction(label: str, value: float) -> None:
    if value > 0:
        wf_labels.append(label)
        wf_values.append(-value)
        wf_measures.append("relative")

_add_deduction("Traditional 401(k)", result["traditional_401k"])
_add_deduction("Traditional IRA", result["traditional_ira_deductible"])
_add_deduction("Federal Income Tax", result["federal_tax"])
_add_deduction("Social Security", result["ss_tax"])
_add_deduction("Medicare", result["medicare_tax"] + result["additional_medicare_tax"])
_add_deduction(f"State Tax ({selected_state})", state_tax)
_add_deduction("Roth 401(k)", result["roth_401k"])
_add_deduction("Traditional IRA (non-ded.)",
               result["traditional_ira_contribution"] - result["traditional_ira_deductible"])
_add_deduction("Roth IRA", result["roth_ira_contribution"])

wf_labels.append("Net Take-Home")
wf_values.append(result["net_annual"])
wf_measures.append("total")

_colors = ["#1f77b4"] + ["#d62728"] * (len(wf_labels) - 2) + ["#2ca02c"]
# Color Roth deductions differently (post-tax = orange)
for i, lbl in enumerate(wf_labels):
    if "Roth" in lbl:
        _colors[i] = "#ff7f0e"
    elif lbl in ("Social Security", "Medicare"):
        _colors[i] = "#9467bd"
    elif "State" in lbl:
        _colors[i] = "#8c564b"

fig_wf = go.Figure(go.Waterfall(
    name="Pay Breakdown",
    orientation="v",
    measure=wf_measures,
    x=wf_labels,
    y=wf_values,
    connector={"line": {"color": "rgb(63,63,63)"}},
    increasing={"marker": {"color": "#2ca02c"}},
    decreasing={"marker": {"color": "#d62728"}},
    totals={"marker": {"color": "#1f77b4"}},
    textposition="outside",
    text=[_fmt(abs(v)) for v in wf_values],
))
fig_wf.update_layout(
    height=420,
    margin=dict(t=30, b=10),
    yaxis_title="Annual ($)",
    showlegend=False,
    xaxis={"tickangle": -25},
)
st.plotly_chart(fig_wf, use_container_width=True)

# ---------------------------------------------------------------------------
# Detailed breakdown table
# ---------------------------------------------------------------------------
col_left, col_right = st.columns([3, 2])

with col_left:
    st.subheader("Annual vs Per-Paycheck Breakdown")
    rows = []

    def _row(label: str, annual: float, note: str = "") -> None:
        rows.append({
            "Category": label,
            "Annual": _fmt(annual),
            f"Per {pay_frequency}": _fmt(annual / periods),
            "Note": note,
        })

    _row("Gross Wages", gross_salary)
    if result["traditional_401k"] > 0:
        _row("− Traditional 401(k)", result["traditional_401k"], "Pre-tax")
    if result["traditional_ira_deductible"] > 0:
        _row("− Traditional IRA (deductible)", result["traditional_ira_deductible"], "Pre-tax")
    if tax_year == 2026 and result.get("overtime_deduction", 0) > 0:
        _row("− Overtime Deduction (OBBBA)", result["overtime_deduction"], "Pre-tax")
    if tax_year == 2026 and result.get("senior_obbba_deduction", 0) > 0:
        _row("− Senior Deduction (OBBBA)", result["senior_obbba_deduction"], "Pre-tax")
    _row("  = Federal Taxable Income", result["federal_taxable_income"])
    _row("− Federal Income Tax", result["federal_tax"],
         f"Eff. {_pct(result['federal_effective_rate'])} / Marginal {_pct(result['federal_marginal_rate'])}")
    _row("− Social Security", result["ss_tax"], "6.2% up to wage base")
    _row("− Medicare", result["medicare_tax"],
         "1.45%" + (" + 0.9% surtax" if result["additional_medicare_tax"] > 0 else ""))
    _row(f"− State Income Tax ({selected_state})", state_tax)
    if result["roth_401k"] > 0:
        _row("− Roth 401(k)", result["roth_401k"], "Post-tax")
    non_ded_tira = result["traditional_ira_contribution"] - result["traditional_ira_deductible"]
    if non_ded_tira > 0.01:
        _row("− Traditional IRA (non-deductible)", non_ded_tira, "Post-tax")
    if result["roth_ira_contribution"] > 0:
        _row("− Roth IRA", result["roth_ira_contribution"], "Post-tax")
    _row("= Net Take-Home", result["net_annual"])

    import pandas as pd
    df_breakdown = pd.DataFrame(rows)
    st.dataframe(df_breakdown, use_container_width=True, hide_index=True)

with col_right:
    st.subheader("Tax Rate Summary")
    rate_rows = [
        {"Metric": "Effective Federal Rate", "Value": _pct(result["federal_effective_rate"])},
        {"Metric": "Marginal Federal Rate", "Value": _pct(result["federal_marginal_rate"])},
        {"Metric": "Effective FICA Rate",
         "Value": _pct(result["total_fica"] / gross_salary if gross_salary else 0)},
        {"Metric": "Effective State Rate",
         "Value": _pct(state_tax / gross_salary if gross_salary else 0)},
        {"Metric": "Total Effective Rate",
         "Value": _pct(result["effective_total_rate"])},
    ]
    df_rates = pd.DataFrame(rate_rows)
    st.dataframe(df_rates, use_container_width=True, hide_index=True)

    # Federal bracket mini-breakdown
    if result["federal_bracket_breakdown"]:
        st.caption("Federal Bracket Breakdown")
        bracket_rows = [
            {
                "Rate": _pct(b["rate"]),
                "Income in Bracket": _fmt(b["income"]),
                "Tax": _fmt(b["tax"]),
            }
            for b in result["federal_bracket_breakdown"]
        ]
        st.dataframe(pd.DataFrame(bracket_rows), use_container_width=True, hide_index=True)

    # IRA notes
    if result["traditional_ira_contribution"] > 0:
        nd = result["traditional_ira_contribution"] - result["traditional_ira_deductible"]
        if nd > 0.01:
            st.warning(
                f"⚠️ {_fmt(nd)} of your Traditional IRA is non-deductible due to "
                f"income phaseout rules."
            )
    if result["roth_ira_contribution"] < result.get("roth_ira_contribution", 0):
        st.warning("⚠️ Roth IRA contribution reduced due to income limits.")
    if result.get("roth_catchup_required"):
        st.info("ℹ️ Catch-up contributions must be Roth (prior-year FICA wages > $150K).")

# ---------------------------------------------------------------------------
# Military results
# ---------------------------------------------------------------------------
if military_enabled and mil_result:
    st.divider()
    st.subheader("Military Retirement Summary")
    sys_name = mil_result["system"]
    is_disability_sys = sys_name == "Disability (Ch. 61)"

    if sys_name == "BRS":
        col_m1, col_m2, col_m3, col_m4 = st.columns(4)
        col_m1.metric("Monthly Pension", _fmt(mil_result["monthly_pension"], 2))
        col_m2.metric("Annual Pension", _fmt(mil_result["annual_pension"]))
        col_m3.metric("Govt TSP Match/mo", _fmt(mil_result["govt_tsp_monthly"], 2))
        col_m4.metric(
            "Cont. Pay (one-time)",
            _fmt(mil_result["continuation_pay_lump_sum"]),
        )
    elif is_disability_sys:
        col_m1, col_m2, col_m3, col_m4 = st.columns(4)
        annual_ret = mil_result.get("annual_retired_pay", 0)
        monthly_ret = mil_result.get("monthly_retired_pay", 0)
        col_m1.metric(
            f"DoD Disability Pay ({mil_result['disability_pct']*100:.0f}%)",
            _fmt(mil_result["disability_monthly"], 2),
            delta="Non-taxable IRC §104(a)(4)",
            delta_color="off",
        )
        col_m2.metric("Annual DoD Disability Pay", _fmt(annual_ret))
        col_m3.metric(
            f"Method Used",
            mil_result["method_used"].capitalize(),
        )
        col_m4.metric(
            f"Disability vs Longevity",
            f"{_fmt(mil_result['disability_monthly'], 2)} / {_fmt(mil_result['longevity_monthly'], 2)}",
        )
        st.success(
            f"DoD disability retirement pay is **fully non-taxable** (IRC §104(a)(4)). "
            f"It does NOT appear on your W-2."
        )
    else:
        col_m1, col_m2 = st.columns(2)
        annual_ret = mil_result.get("annual_retired_pay", 0)
        monthly_ret = mil_result.get("monthly_retired_pay", 0)
        col_m1.metric("Monthly Retired Pay", _fmt(monthly_ret, 2))
        col_m2.metric("Annual Retired Pay", _fmt(annual_ret))
        if sys_name == "REDUX" and mil_result.get("csb_received"):
            st.info(f"$30,000 Career Status Bonus received at 15 YOS. COLA restored at age 62 "
                    f"({mil_result['years_to_cola_restoration']} years away).")

    st.caption(mil_result.get("notes", ""))

    if sbp_elected and sbp_result and not is_disability_sys:
        with st.expander("Survivor Benefit Plan (SBP) Details"):
            col_s1, col_s2, col_s3 = st.columns(3)
            col_s1.metric("Monthly Premium", _fmt(sbp_result["premium_monthly"], 2))
            col_s2.metric("Survivor Monthly Benefit", _fmt(sbp_result["survivor_benefit_monthly"], 2))
            col_s3.metric("Annual SBP Cost", _fmt(sbp_result["premium_annual"]))

    if va_enabled and va_monthly > 0:
        st.divider()
        annual_ret = mil_result.get("annual_retired_pay") or mil_result.get("annual_pension", 0)
        va_annual = va_monthly * 12

        if is_disability_sys and years_served < 20:
            # VA offsets DoD disability pay for < 20-year retirees
            # Effective receipt = max(DoD pay, VA pay) without CRSC
            effective_dod = max(0.0, annual_ret - va_annual)
            effective_total_no_crsc = effective_dod + va_annual  # = max(dod, va)

            col_t1, col_t2, col_t3 = st.columns(3)
            col_t1.metric("DoD Disability Pay (gross)", _fmt(annual_ret),
                          delta="Non-taxable", delta_color="off")
            col_t2.metric("VA Compensation", _fmt(va_annual),
                          delta="Non-taxable, offsets DoD", delta_color="off")
            col_t3.metric("Effective Total (DoD + VA, no CRSC)", _fmt(max(annual_ret, va_annual)))

            st.warning(
                f"Without CRSC: VA pay offsets DoD disability pay dollar-for-dollar. "
                f"You effectively receive the higher of the two: "
                f"**{_fmt(max(annual_ret, va_annual))}/yr** non-taxable."
            )

            if receipt is not None and receipt["eligible_crsc"]:
                crsc_total = receipt["crsc_annual_total"]
                col_c1, col_c2 = st.columns(2)
                col_c1.metric("With CRSC: DoD Pay", _fmt(annual_ret), delta="Non-taxable", delta_color="off")
                col_c2.metric("With CRSC: VA Pay (restored)", _fmt(va_annual), delta="Non-taxable", delta_color="off")
                st.success(
                    f"With CRSC (combat-related): BOTH DoD disability pay AND VA compensation received. "
                    f"Total non-taxable military income: **{_fmt(crsc_total)}/yr**"
                )
                full_total_crsc = result["net_annual"] + crsc_total
                st.success(
                    f"Grand total WITH CRSC (W-2 net + DoD + VA): **{_fmt(full_total_crsc)}/yr**"
                )

            full_total = result["net_annual"] + max(annual_ret, va_annual)
            st.info(f"Grand total WITHOUT CRSC (W-2 net + effective military): **{_fmt(full_total)}/yr**")

        else:
            # 20+ year retirees: CRDP may apply; or longevity retirement
            total_mil = annual_ret + va_annual
            col_t1, col_t2, col_t3 = st.columns(3)
            col_t1.metric("Military Retired Pay", _fmt(annual_ret))
            col_t2.metric("VA Disability (non-taxable)", _fmt(va_annual))
            col_t3.metric("Total Military Compensation", _fmt(total_mil))

            full_total = result["net_annual"] + va_annual + annual_ret
            st.success(f"Total annual income (W-2 net + retired pay + VA): **{_fmt(full_total)}**")

# ---------------------------------------------------------------------------
# Roth vs Traditional comparison
# ---------------------------------------------------------------------------
total_retirement_input = traditional_401k + roth_401k + traditional_ira + roth_ira
if total_retirement_input > 0:
    with st.expander("Roth vs Traditional Comparison", expanded=False):
        st.caption(
            "This comparison shows the immediate tax impact of different allocation strategies. "
            "Long-term growth advantages of Roth accounts are not shown here."
        )
        # Scenario A: all traditional
        inputs_all_trad = {**inputs, "traditional_401k": traditional_401k + roth_401k,
                           "roth_401k": 0.0, "traditional_ira": traditional_ira + roth_ira,
                           "roth_ira": 0.0}
        state_tax_a = compute_state_tax(
            gross_salary - inputs_all_trad["traditional_401k"],
            selected_state, filing_status, tax_year
        )
        inputs_all_trad["state_tax"] = state_tax_a
        result_a = compute_full_w2(inputs_all_trad)

        # Scenario B: all roth
        inputs_all_roth = {**inputs, "traditional_401k": 0.0,
                           "roth_401k": traditional_401k + roth_401k,
                           "traditional_ira": 0.0,
                           "roth_ira": traditional_ira + roth_ira}
        state_tax_b = compute_state_tax(
            gross_salary, selected_state, filing_status, tax_year
        )
        inputs_all_roth["state_tax"] = state_tax_b
        result_b = compute_full_w2(inputs_all_roth)

        comparison_data = {
            "Scenario": ["All Traditional", "Your Mix", "All Roth"],
            "Federal Tax": [_fmt(result_a["federal_tax"]),
                            _fmt(result["federal_tax"]),
                            _fmt(result_b["federal_tax"])],
            "State Tax": [_fmt(state_tax_a), _fmt(state_tax), _fmt(state_tax_b)],
            "Net Take-Home": [_fmt(result_a["net_annual"]),
                              _fmt(result["net_annual"]),
                              _fmt(result_b["net_annual"])],
            "Retirement Account Balance": [
                _fmt(inputs_all_trad["traditional_401k"] + inputs_all_trad["traditional_ira"]),
                _fmt(traditional_401k + roth_401k + traditional_ira + roth_ira),
                _fmt(inputs_all_roth["roth_401k"] + inputs_all_roth["roth_ira"]),
            ],
        }
        st.dataframe(pd.DataFrame(comparison_data), use_container_width=True, hide_index=True)

# ---------------------------------------------------------------------------
# Footer
# ---------------------------------------------------------------------------
st.divider()
st.caption(
    "**Disclaimer:** This calculator is for informational purposes only and does not "
    "constitute tax or financial advice. Consult a tax professional for advice specific "
    "to your situation. Federal brackets from IRS Rev. Proc. 2025-32. "
    "VA rates from VA.gov (2.8% COLA, effective Dec 1, 2025). "
    "Military pay from DFAS (3.8% raise, effective Jan 1, 2026)."
)
