"""SpendSight — Personal Finance Analyzer

Upload your bank or credit card CSV and instantly see:
  • Spending by category with trend analysis
  • Month-over-month comparisons and savings rate
  • 3-month spending forecast (exponential smoothing)
  • Automatic anomaly detection for unusual transactions

Run locally:  streamlit run app.py
Deploy free:  https://streamlit.io/cloud
"""

from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.analyzer import (
    category_breakdown,
    detect_anomalies,
    monthly_summary,
    parse_csv,
    top_merchants,
)
from src.categorizer import categorize_transactions
from src.forecaster import forecast_spending

# ---------------------------------------------------------------------------
# Page config
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="SpendSight",
    page_icon="💰",
    layout="wide",
    initial_sidebar_state="expanded",
)

SAMPLE_DATA_PATH = Path(__file__).parent / "data" / "sample_transactions.csv"

# ---------------------------------------------------------------------------
# Sidebar — data loading
# ---------------------------------------------------------------------------
with st.sidebar:
    st.title("💰 SpendSight")
    st.caption("Personal Finance Analyzer")
    st.divider()

    st.subheader("Load Data")
    uploaded = st.file_uploader(
        "Upload bank / credit card CSV",
        type=["csv"],
        help=(
            "Supports exports from Chase, Bank of America, Citi, Capital One, "
            "and any CSV with Date + Description + Amount columns."
        ),
    )
    use_sample = st.button("📂 Load Sample Data", use_container_width=True)

    st.divider()
    st.caption(
        "☕ [Buy me a coffee](https://buymeacoffee.com/EricYRyu) · "
        "[GitHub](https://github.com/EricYRyu)"
    )

# ---------------------------------------------------------------------------
# Load and process data
# ---------------------------------------------------------------------------
df_raw: pd.DataFrame | None = None

if uploaded is not None:
    try:
        df_raw = parse_csv(uploaded)
    except ValueError as e:
        st.error(f"**Could not parse CSV:** {e}")
        st.stop()
elif use_sample:
    df_raw = parse_csv(SAMPLE_DATA_PATH)

if df_raw is None:
    # Landing / empty state
    st.title("💰 SpendSight")
    st.subheader("Personal Finance Clarity in Seconds")
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Categories tracked", "12")
    col2.metric("Bank formats supported", "5+")
    col3.metric("Months forecasted", "3")
    col4.metric("Setup required", "None")

    st.markdown(
        """
        ### How it works
        1. **Export** a CSV from your bank or credit card app
        2. **Upload** it using the sidebar — or click **Load Sample Data** to explore
        3. **Explore** your spending across four views: Overview, Spending, Trends, Forecast

        ### Supported bank formats
        | Bank | Export path |
        |------|-------------|
        | Chase | Account → Download → CSV |
        | Bank of America | Accounts → Download → CSV Format |
        | Citi | Account Details → Download → CSV |
        | Capital One | Transactions → Download |
        | Generic | Any CSV with Date, Description, Amount columns |

        > **Privacy:** All processing happens in your browser session. No data is stored or transmitted.
        """
    )
    st.stop()

# Categorize
df = categorize_transactions(df_raw)

# ---------------------------------------------------------------------------
# Date range filter (sidebar, appears after data is loaded)
# ---------------------------------------------------------------------------
with st.sidebar:
    st.subheader("Date Filter")
    min_date = df["Date"].min().date()
    max_date = df["Date"].max().date()
    date_range = st.date_input(
        "Select range",
        value=(min_date, max_date),
        min_value=min_date,
        max_value=max_date,
    )

if len(date_range) == 2:
    start, end = date_range
    df = df[(df["Date"].dt.date >= start) & (df["Date"].dt.date <= end)]

if df.empty:
    st.warning("No transactions found in the selected date range.")
    st.stop()

# Pre-compute aggregations used across tabs
summary = monthly_summary(df)
expenses_only = df[df["Amount"] < 0].copy()
expenses_only["Amount"] = expenses_only["Amount"].abs()

# ---------------------------------------------------------------------------
# Tabs
# ---------------------------------------------------------------------------
tab_overview, tab_spending, tab_trends, tab_forecast = st.tabs(
    ["📊 Overview", "🏷️ Spending", "📈 Trends", "🔮 Forecast"]
)

# ==========================================================================
# TAB 1 — Overview
# ==========================================================================
with tab_overview:
    st.header("Overview")

    # KPI row — current month vs previous month
    months = summary["Month"].tolist()
    latest = summary.iloc[-1]
    prev = summary.iloc[-2] if len(summary) > 1 else None

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        delta = (
            f"${latest['Expenses'] - prev['Expenses']:+,.0f} vs last month"
            if prev is not None else None
        )
        st.metric("Spending this month", f"${latest['Expenses']:,.0f}", delta=delta,
                  delta_color="inverse")
    with col2:
        st.metric(
            "Income this month",
            f"${latest['Income']:,.0f}",
        )
    with col3:
        st.metric(
            "Net savings",
            f"${latest['Net']:,.0f}",
            delta=f"{latest['Savings_Rate']:.1f}% savings rate",
        )
    with col4:
        # Top category this month
        latest_month_str = str(latest["Month"])
        cat_bd = category_breakdown(df, month=latest_month_str)
        cat_bd_exp = cat_bd[cat_bd["Category"] != "Income"]
        top_cat = cat_bd_exp.iloc[0]["Category"] if not cat_bd_exp.empty else "—"
        top_amt = cat_bd_exp.iloc[0]["Total"] if not cat_bd_exp.empty else 0
        st.metric("Top category", top_cat, delta=f"${top_amt:,.0f} this month",
                  delta_color="off")

    st.divider()

    col_left, col_right = st.columns([1, 1])

    # Donut chart — category breakdown this month
    with col_left:
        st.subheader(f"Spending by Category — {latest_month_str}")
        cat_data = category_breakdown(df, month=latest_month_str)
        cat_data = cat_data[cat_data["Category"] != "Income"]
        if not cat_data.empty:
            fig_donut = px.pie(
                cat_data,
                names="Category",
                values="Total",
                hole=0.45,
                color_discrete_sequence=px.colors.qualitative.Pastel,
            )
            fig_donut.update_traces(textposition="inside", textinfo="percent+label")
            fig_donut.update_layout(showlegend=False, margin=dict(t=10, b=10))
            st.plotly_chart(fig_donut, use_container_width=True)

    # Monthly bar chart — expenses over time
    with col_right:
        st.subheader("Monthly Spending")
        fig_bar = px.bar(
            summary,
            x=summary["Month"].astype(str),
            y="Expenses",
            color_discrete_sequence=["#636EFA"],
            labels={"x": "Month", "Expenses": "Total Expenses ($)"},
        )
        fig_bar.update_layout(margin=dict(t=10, b=10), xaxis_title="")
        st.plotly_chart(fig_bar, use_container_width=True)

    # Anomaly alerts
    anomalies = detect_anomalies(df)
    if not anomalies.empty:
        st.subheader(f"⚠️ Unusual Transactions ({len(anomalies)} flagged)")
        st.caption(
            "These expenses are significantly larger than your typical spend "
            "in the same category (z-score ≥ 2.5)."
        )
        display_anomalies = anomalies[
            ["Date", "Description", "Category", "Amount", "Z_Score"]
        ].copy()
        display_anomalies["Date"] = display_anomalies["Date"].dt.strftime("%Y-%m-%d")
        display_anomalies["Amount"] = display_anomalies["Amount"].map("${:,.2f}".format)
        display_anomalies["Z_Score"] = display_anomalies["Z_Score"].map("{:.1f}σ".format)
        st.dataframe(display_anomalies, use_container_width=True, hide_index=True)

# ==========================================================================
# TAB 2 — Spending
# ==========================================================================
with tab_spending:
    st.header("Spending Breakdown")

    available_months = ["All months"] + [
        str(m) for m in sorted(df["Date"].dt.to_period("M").unique())
    ]
    selected_month = st.selectbox("Filter by month", available_months)

    month_filter = None if selected_month == "All months" else selected_month
    cat_data = category_breakdown(df, month=month_filter)
    cat_data = cat_data[cat_data["Category"] != "Income"]

    col_chart, col_table = st.columns([3, 2])

    with col_chart:
        fig_cats = px.bar(
            cat_data,
            x="Total",
            y="Category",
            orientation="h",
            color="Category",
            color_discrete_sequence=px.colors.qualitative.Pastel,
            labels={"Total": "Total Spent ($)", "Category": ""},
            text=cat_data["Total"].map("${:,.0f}".format),
        )
        fig_cats.update_traces(textposition="outside")
        fig_cats.update_layout(showlegend=False, margin=dict(t=10))
        st.plotly_chart(fig_cats, use_container_width=True)

    with col_table:
        st.subheader("By Category")
        display_cat = cat_data.copy()
        display_cat["Total"] = display_cat["Total"].map("${:,.2f}".format)
        display_cat["Avg"] = display_cat["Avg"].map("${:,.2f}".format)
        st.dataframe(display_cat, use_container_width=True, hide_index=True)

    st.divider()

    col_txn, col_merch = st.columns([3, 2])

    with col_txn:
        st.subheader("Transactions")
        search = st.text_input("Search description", placeholder="e.g. starbucks")
        display_df = df.copy()
        if month_filter:
            display_df = display_df[
                display_df["Date"].dt.to_period("M").astype(str) == month_filter
            ]
        if search:
            display_df = display_df[
                display_df["Description"].str.contains(search, case=False, na=False)
            ]
        display_df = display_df.sort_values("Date", ascending=False).copy()
        display_df["Date"] = display_df["Date"].dt.strftime("%Y-%m-%d")
        display_df["Amount"] = display_df["Amount"].map(
            lambda x: f"${x:,.2f}" if x >= 0 else f"-${abs(x):,.2f}"
        )
        st.dataframe(
            display_df[["Date", "Description", "Category", "Amount"]],
            use_container_width=True,
            hide_index=True,
        )

    with col_merch:
        st.subheader("Top Merchants")
        merchants = top_merchants(df, n=10)
        merchants["Total"] = merchants["Total"].map("${:,.2f}".format)
        st.dataframe(merchants, use_container_width=True, hide_index=True)

# ==========================================================================
# TAB 3 — Trends
# ==========================================================================
with tab_trends:
    st.header("Spending Trends")

    # Monthly category heatmap / line chart
    tmp = df[df["Amount"] < 0].copy()
    tmp["Amount"] = tmp["Amount"].abs()
    tmp["Month"] = tmp["Date"].dt.to_period("M").astype(str)

    cat_monthly = (
        tmp.groupby(["Month", "Category"])["Amount"]
        .sum()
        .reset_index()
        .rename(columns={"Amount": "Total"})
    )

    # Exclude Income from trend charts
    cat_monthly = cat_monthly[cat_monthly["Category"] != "Income"]

    top_cats = (
        cat_monthly.groupby("Category")["Total"]
        .sum()
        .nlargest(6)
        .index.tolist()
    )

    selected_cats = st.multiselect(
        "Categories to display",
        options=sorted(cat_monthly["Category"].unique()),
        default=top_cats,
    )

    filtered = cat_monthly[cat_monthly["Category"].isin(selected_cats)]

    fig_line = px.line(
        filtered,
        x="Month",
        y="Total",
        color="Category",
        markers=True,
        labels={"Total": "Total Spent ($)", "Month": ""},
        color_discrete_sequence=px.colors.qualitative.Pastel,
    )
    fig_line.update_layout(margin=dict(t=10))
    st.plotly_chart(fig_line, use_container_width=True)

    st.subheader("Month-over-Month Summary")
    display_summary = summary.copy()
    display_summary["Month"] = display_summary["Month"].astype(str)
    for col in ["Income", "Expenses", "Net"]:
        display_summary[col] = display_summary[col].map("${:,.2f}".format)
    display_summary["Savings_Rate"] = display_summary["Savings_Rate"].map(
        lambda x: f"{x:.1f}%" if pd.notna(x) else "—"
    )
    st.dataframe(display_summary, use_container_width=True, hide_index=True)

# ==========================================================================
# TAB 4 — Forecast
# ==========================================================================
with tab_forecast:
    st.header("3-Month Spending Forecast")
    st.caption(
        "Forecast uses Holt-Winters exponential smoothing fitted to your "
        "monthly expense history. Shaded area = 80 % confidence interval."
    )

    monthly_totals = summary.set_index("Month")["Expenses"]
    fc, lower, upper = forecast_spending(monthly_totals, periods=3)

    # Build labels for forecast months
    last_period = summary["Month"].iloc[-1]
    fc_labels = [str(last_period + i) for i in range(1, 4)]

    # Historical trace
    hist_x = [str(m) for m in summary["Month"]]
    hist_y = summary["Expenses"].tolist()

    fig_fc = go.Figure()

    # Historical spending
    fig_fc.add_trace(
        go.Scatter(
            x=hist_x,
            y=hist_y,
            mode="lines+markers",
            name="Actual",
            line=dict(color="#636EFA", width=2),
        )
    )

    # Forecast point estimates
    fig_fc.add_trace(
        go.Scatter(
            x=fc_labels,
            y=fc.tolist(),
            mode="lines+markers",
            name="Forecast",
            line=dict(color="#EF553B", width=2, dash="dot"),
        )
    )

    # 80% CI band
    fig_fc.add_trace(
        go.Scatter(
            x=fc_labels + fc_labels[::-1],
            y=upper.tolist() + lower.tolist()[::-1],
            fill="toself",
            fillcolor="rgba(239,85,59,0.15)",
            line=dict(color="rgba(255,255,255,0)"),
            name="80% CI",
            showlegend=True,
        )
    )

    fig_fc.update_layout(
        xaxis_title="Month",
        yaxis_title="Total Expenses ($)",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        margin=dict(t=40),
    )
    st.plotly_chart(fig_fc, use_container_width=True)

    st.subheader("Forecast Table")
    fc_df = pd.DataFrame(
        {
            "Month": fc_labels,
            "Forecast": [f"${v:,.0f}" for v in fc.tolist()],
            "Lower (80% CI)": [f"${v:,.0f}" for v in lower.tolist()],
            "Upper (80% CI)": [f"${v:,.0f}" for v in upper.tolist()],
        }
    )
    st.dataframe(fc_df, use_container_width=True, hide_index=True)

    with st.expander("How is this forecast calculated?"):
        st.markdown(
            """
            **Method:** Holt-Winters additive exponential smoothing
            (additive trend; seasonal component added when ≥12 months of data
            are available).

            **Why this model?** Exponential smoothing weights recent months
            more heavily than older data, making it well-suited to personal
            spending patterns that shift gradually over time. It's
            interpretable, fast, and avoids overfitting on short histories.

            **Confidence interval:** Approximated from in-sample residuals
            (root-mean-squared error × 1.28 ≈ 80 % coverage).
            """
        )
