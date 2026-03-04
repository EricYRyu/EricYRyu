"""Core analytics functions for SpendSight transaction data.

Handles:
  - CSV parsing with automatic bank format detection
  - Monthly income/expense/savings summaries
  - Category-level spending breakdowns
  - Top merchant rankings
  - Per-category anomaly detection via z-scores
"""

import pandas as pd
import numpy as np

# ---------------------------------------------------------------------------
# CSV Parsing — supports multiple bank export formats
# ---------------------------------------------------------------------------

_COLUMN_ALIASES: dict[str, list[str]] = {
    "date": [
        "date", "transaction date", "posted date", "trans. date",
        "trans date", "posting date",
    ],
    "description": [
        "description", "desc", "merchant", "payee", "name",
        "transaction description", "memo", "narrative", "original description",
    ],
    "amount": ["amount", "transaction amount", "debit/credit", "value"],
    "debit": ["debit", "debit amount", "withdrawals", "charges"],
    "credit": ["credit", "credit amount", "deposits", "payments"],
}


def _match_column(columns: list[str], aliases: list[str]) -> str | None:
    """Return the first column name that case-insensitively matches an alias."""
    lower_map = {c.lower().strip(): c for c in columns}
    for alias in aliases:
        if alias in lower_map:
            return lower_map[alias]
    return None


def _clean_numeric(series: pd.Series) -> pd.Series:
    """Strip currency symbols and commas, then coerce to float."""
    return pd.to_numeric(
        series.astype(str).str.replace(r"[\$,()]", "", regex=True).str.strip(),
        errors="coerce",
    )


def parse_csv(source) -> pd.DataFrame:
    """Parse a bank/credit-card CSV export into a normalized DataFrame.

    Supports:
      - Generic (Date, Description, Amount)
      - Chase (Transaction Date, Description, Amount)
      - Bank of America (Date, Description, Amount, Running Bal.)
      - Citi / Capital One (separate Debit + Credit columns)

    Parameters
    ----------
    source : file-like object, path string, or BytesIO / StringIO

    Returns
    -------
    pd.DataFrame with columns: Date (datetime64), Description (str),
    Amount (float, negative = expense / positive = income).
    """
    try:
        raw = pd.read_csv(source)
    except Exception as exc:
        raise ValueError(f"Could not read CSV: {exc}") from exc

    cols = list(raw.columns)
    date_col = _match_column(cols, _COLUMN_ALIASES["date"])
    desc_col = _match_column(cols, _COLUMN_ALIASES["description"])
    amt_col = _match_column(cols, _COLUMN_ALIASES["amount"])
    debit_col = _match_column(cols, _COLUMN_ALIASES["debit"])
    credit_col = _match_column(cols, _COLUMN_ALIASES["credit"])

    if not date_col:
        raise ValueError(
            "Could not find a Date column. "
            "Expected a column named 'Date', 'Transaction Date', etc."
        )
    if not desc_col:
        raise ValueError(
            "Could not find a Description column. "
            "Expected 'Description', 'Merchant', 'Payee', etc."
        )

    df = pd.DataFrame()
    df["Date"] = pd.to_datetime(
        raw[date_col], infer_datetime_format=True, errors="coerce"
    )
    df["Description"] = raw[desc_col].fillna("Unknown").astype(str).str.strip()

    if amt_col:
        df["Amount"] = _clean_numeric(raw[amt_col])
    elif debit_col and credit_col:
        debits = _clean_numeric(raw[debit_col]).fillna(0)
        credits = _clean_numeric(raw[credit_col]).fillna(0)
        df["Amount"] = credits - debits
    else:
        raise ValueError(
            "Could not find Amount, Debit, or Credit columns. "
            "Please check your CSV headers."
        )

    df = df.dropna(subset=["Date", "Amount"])
    df["Amount"] = df["Amount"].astype(float)
    df = df.sort_values("Date").reset_index(drop=True)
    return df


# ---------------------------------------------------------------------------
# Summary statistics
# ---------------------------------------------------------------------------

def monthly_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Compute monthly Income, Expenses, Net savings, and Savings Rate.

    Returns a DataFrame indexed by calendar month (Period[M]).
    """
    tmp = df.copy()
    tmp["Month"] = tmp["Date"].dt.to_period("M")
    grouped = tmp.groupby("Month")["Amount"]

    income = grouped.apply(lambda s: s[s > 0].sum())
    expenses = grouped.apply(lambda s: s[s < 0].sum().abs())
    net = income - expenses
    savings_rate = net.div(income.replace(0, np.nan)).mul(100).round(1)

    return pd.DataFrame(
        {
            "Month": income.index,
            "Income": income.values.round(2),
            "Expenses": expenses.values.round(2),
            "Net": net.values.round(2),
            "Savings_Rate": savings_rate.values,
        }
    ).reset_index(drop=True)


def category_breakdown(
    df: pd.DataFrame,
    month: str | None = None,
) -> pd.DataFrame:
    """Return spending totals by category (expenses only).

    Parameters
    ----------
    df    : transactions DataFrame with a 'Category' column
    month : optional 'YYYY-MM' string to restrict to a single month

    Returns
    -------
    DataFrame with columns: Category, Total, Count, Avg — sorted by Total desc.
    """
    expenses = df[df["Amount"] < 0].copy()
    expenses["Amount"] = expenses["Amount"].abs()

    if month:
        expenses = expenses[
            expenses["Date"].dt.to_period("M").astype(str) == month
        ]

    if expenses.empty:
        return pd.DataFrame(columns=["Category", "Total", "Count", "Avg"])

    breakdown = (
        expenses.groupby("Category")["Amount"]
        .agg(Total="sum", Count="count", Avg="mean")
        .reset_index()
        .sort_values("Total", ascending=False)
    )
    breakdown["Total"] = breakdown["Total"].round(2)
    breakdown["Avg"] = breakdown["Avg"].round(2)
    return breakdown.reset_index(drop=True)


def top_merchants(df: pd.DataFrame, n: int = 10) -> pd.DataFrame:
    """Return the n merchants with the highest total spend (expenses only)."""
    expenses = df[df["Amount"] < 0].copy()
    expenses["Amount"] = expenses["Amount"].abs()
    return (
        expenses.groupby("Description")["Amount"]
        .agg(Total="sum", Visits="count")
        .reset_index()
        .sort_values("Total", ascending=False)
        .head(n)
        .reset_index(drop=True)
    )


def detect_anomalies(df: pd.DataFrame, z_threshold: float = 2.5) -> pd.DataFrame:
    """Flag unusually large expenses using per-category z-scores.

    A transaction is flagged when its amount is more than `z_threshold`
    standard deviations above the category mean. This surfaces one-off
    large purchases that might warrant a second look.

    Returns a subset DataFrame of flagged rows, sorted by Amount desc.
    """
    expenses = df[df["Amount"] < 0].copy()
    expenses["Amount"] = expenses["Amount"].abs()

    if expenses.empty:
        return expenses

    cat_stats = expenses.groupby("Category")["Amount"].agg(["mean", "std"])

    def _z(row: pd.Series) -> float:
        stats = cat_stats.loc[row["Category"]]
        if pd.isna(stats["std"]) or stats["std"] == 0:
            return 0.0
        return (row["Amount"] - stats["mean"]) / stats["std"]

    expenses["Z_Score"] = expenses.apply(_z, axis=1)
    return (
        expenses[expenses["Z_Score"] >= z_threshold]
        .sort_values("Amount", ascending=False)
        .reset_index(drop=True)
    )
