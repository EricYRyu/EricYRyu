"""Monthly spending forecaster using Holt-Winters exponential smoothing.

Falls back gracefully to a trailing-average estimate when there's insufficient
data for a seasonal model (<3 months of history).
"""

import warnings

import numpy as np
import pandas as pd
from statsmodels.tsa.holtwinters import ExponentialSmoothing


def forecast_spending(
    monthly_expenses: pd.Series,
    periods: int = 3,
) -> tuple[pd.Series, pd.Series, pd.Series]:
    """Forecast the next `periods` months of total spending.

    Uses Holt-Winters additive exponential smoothing (trend only for <12 months
    of history; trend + seasonal for ≥12 months).

    Parameters
    ----------
    monthly_expenses : pd.Series
        Monthly expense totals as positive floats, ordered chronologically.
    periods : int
        Number of future months to forecast (default 3).

    Returns
    -------
    forecast : pd.Series  — point estimates
    lower_ci : pd.Series  — lower 80 % confidence bound
    upper_ci : pd.Series  — upper 80 % confidence bound
    """
    n = len(monthly_expenses)

    if n < 3:
        avg = float(monthly_expenses.mean()) if n > 0 else 0.0
        std = float(monthly_expenses.std()) if n > 1 else avg * 0.1
        idx = pd.RangeIndex(periods)
        fc = pd.Series([avg] * periods, index=idx)
        return fc, (fc - std).clip(lower=0), fc + std

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        use_seasonal = n >= 12
        model = ExponentialSmoothing(
            monthly_expenses.values,
            trend="add",
            seasonal="add" if use_seasonal else None,
            seasonal_periods=3 if use_seasonal else None,
            initialization_method="estimated",
        )
        fit = model.fit(optimized=True)

    fc_values = fit.forecast(periods)

    # Approximate 80 % CI from in-sample residual standard error
    residuals = monthly_expenses.values - fit.fittedvalues
    std_err = float(np.std(residuals)) * 1.28  # z-score for ~80 %

    fc = pd.Series(fc_values, index=pd.RangeIndex(periods))
    lower = (fc - std_err).clip(lower=0)
    upper = fc + std_err

    return fc, lower, upper
