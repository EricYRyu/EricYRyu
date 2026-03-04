# 💰 SpendSight — Personal Finance Analyzer

> *Stop wondering where your money went.*

Upload any bank or credit card CSV export and instantly see:
- Spending broken down by category, with trend analysis
- Month-over-month comparisons and savings rate
- 3-month spending forecast (Holt-Winters exponential smoothing)
- Automatic anomaly detection for unusual transactions

[![Open in Streamlit](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://streamlit.io/cloud)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11+-blue?logo=python&logoColor=white)](https://www.python.org)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](../LICENSE)

---

## Screenshots

| Overview | Trends | Forecast |
|----------|--------|----------|
| Category donut + monthly bar | Line chart by category | Exponential smoothing + CI bands |

---

## Features

### 📊 Overview
- Total spending, income, and net savings for the current month
- Month-over-month change for key metrics
- Spending-by-category donut chart
- Monthly spending bar chart across your full history
- Anomaly alerts: transactions flagged by per-category z-score (≥ 2.5σ)

### 🏷️ Spending
- Category breakdown filterable by month (horizontal bar chart)
- Searchable transaction table
- Top 10 merchants by total spend

### 📈 Trends
- Monthly spending lines for each category
- Multi-select to compare categories side-by-side
- Month-over-month summary table with savings rate

### 🔮 Forecast
- 3-month spending forecast using Holt-Winters exponential smoothing
- 80% confidence interval shaded on the chart
- Transparent methodology explainer in the app

---

## Supported CSV Formats

SpendSight automatically detects your bank's export format:

| Bank | Export path |
|------|-------------|
| Chase | Account → Download → CSV |
| Bank of America | Accounts → Download → CSV Format |
| Citi | Account Details → Download → CSV |
| Capital One | Transactions → Download |
| Generic | Any CSV with `Date`, `Description`, `Amount` columns |

> **Privacy:** All processing happens locally in your session. No data is stored or sent anywhere.

---

## Run Locally

```bash
# Clone
git clone https://github.com/EricYRyu/EricYRyu.git
cd EricYRyu/spendSight

# Install dependencies
pip install -r requirements.txt

# Launch
streamlit run app.py
```

Then open http://localhost:8501 in your browser.

---

## Deploy for Free (Streamlit Community Cloud)

1. Fork this repo (or push to your own GitHub account)
2. Go to [share.streamlit.io](https://share.streamlit.io) and sign in with GitHub
3. Click **New app** → select your repo → set **Main file path** to `spendSight/app.py`
4. Click **Deploy** — your app will be live at `https://<your-app>.streamlit.app`

---

## Project Structure

```
spendSight/
├── app.py                   # Main Streamlit application (~300 lines)
├── requirements.txt         # Python dependencies
├── src/
│   ├── categorizer.py       # Keyword-based merchant → category mapping
│   ├── analyzer.py          # CSV parsing, monthly summaries, anomaly detection
│   └── forecaster.py        # Holt-Winters exponential smoothing forecast
└── data/
    └── sample_transactions.csv   # 5 months of realistic fake data for demo
```

---

## Technical Notes

**Categorization:** Rule-based keyword matching across 12 spending categories. Covers 100+ common US merchants. Returns "Other" for unknowns — easily extensible by adding entries to `CATEGORY_RULES` in `categorizer.py`.

**Anomaly Detection:** Per-category z-score on expense amounts. Transactions more than 2.5 standard deviations above their category mean are flagged. This surface one-off large purchases without false-positives from normal high-spend categories.

**Forecasting:** Holt-Winters additive exponential smoothing via `statsmodels`. Additive trend component used for all history lengths; seasonal component added automatically when ≥12 months of data are available. Confidence intervals approximated from in-sample RMSE × 1.28 (≈ 80% coverage).

---

## Roadmap

- [ ] Budget targets per category with progress bars
- [ ] Year-over-year comparison view
- [ ] CSV export of categorized transactions
- [ ] Recurring transaction detection
- [ ] ML-based categorization for unknown merchants (TF-IDF + Logistic Regression)

---

## Support

If SpendSight saved you money or time, consider buying me a coffee ☕

[![Buy Me A Coffee](https://img.shields.io/badge/Buy%20Me%20A%20Coffee-ffdd00?style=for-the-badge&logo=buy-me-a-coffee&logoColor=black)](https://buymeacoffee.com/EricYRyu)

---

## License

MIT — use it, fork it, ship it.
