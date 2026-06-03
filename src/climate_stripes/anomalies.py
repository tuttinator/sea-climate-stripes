"""Baseline + anomaly maths shared across notebooks."""

from __future__ import annotations

import pandas as pd

Baseline = tuple[int, int]

DEFAULT_BASELINES: dict[str, Baseline] = {
    "1961-2010": (1961, 2010),
    "1981-2010": (1981, 2010),
    "1991-2020": (1991, 2020),
}


def annual_mean(monthly: pd.DataFrame, min_months: int = 10) -> pd.Series:
    """Aggregate monthly values to an annual mean, requiring ``min_months`` valid months.

    ``monthly`` must have columns ``year``, ``month``, ``value``.
    """
    counts = monthly.groupby("year")["value"].count()
    means = monthly.groupby("year")["value"].mean()
    means[counts < min_months] = pd.NA
    return means.astype("Float64")


def baseline_mean(annual: pd.Series, baseline: Baseline, min_years: int = 20) -> float:
    start, end = baseline
    window = annual.loc[(annual.index >= start) & (annual.index <= end)]
    if window.notna().sum() < min_years:
        raise ValueError(
            f"Baseline {baseline} has only {window.notna().sum()} valid years (need ≥ {min_years})."
        )
    return float(window.mean())


def anomaly_series(
    annual: pd.Series, baseline: Baseline, min_baseline_years: int = 20
) -> pd.Series:
    """Compute anomaly relative to ``baseline``. Returns an all-NaN series if the
    baseline window has fewer than ``min_baseline_years`` valid observations,
    rather than raising — lets callers cope with shorter station records.
    """
    try:
        base = baseline_mean(annual, baseline, min_years=min_baseline_years)
    except ValueError:
        return pd.Series(pd.NA, index=annual.index, dtype="Float64")
    return (annual - base).astype("Float64")


def trim_to_contiguous(annual: pd.Series) -> pd.Series:
    """Trim the head of ``annual`` so the result is gap-free up to the last value.

    Walks back from the latest year that has a value; stops at the first NaN.
    Empty input or a fully-NaN tail returns the original series.
    """
    if annual.empty:
        return annual
    last_valid = annual.last_valid_index()
    if last_valid is None:
        return annual
    keep_from: int | None = None
    for year in range(int(last_valid), int(annual.index.min()) - 1, -1):
        if year not in annual.index or pd.isna(annual.loc[year]):
            break
        keep_from = year
    if keep_from is None:
        return annual
    return annual.loc[keep_from:].astype("Float64")
