"""BMKG station CSV loader + completeness QC."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

MIN_DAYS_PER_MONTH = 20

# BMKG daily exports use Indonesian column headers. These are the common ones.
DATE_COLS = ("Tanggal", "TANGGAL", "Date", "tanggal")
TEMP_COLS = ("Tavg", "TAVG", "T_avg", "Suhu rata-rata", "temp_avg", "tavg")


def _find_col(cols: list[str], candidates: tuple[str, ...]) -> str | None:
    lower = {c.lower(): c for c in cols}
    for cand in candidates:
        if cand in cols:
            return cand
        if cand.lower() in lower:
            return lower[cand.lower()]
    return None


def load_bmkg_station(folder: Path) -> pd.DataFrame | None:
    """Concatenate every CSV/XLS in ``folder`` into a monthly mean DataFrame.

    Returns columns: ``year``, ``month``, ``value`` (mean Tavg in °C), or ``None``
    if no files yield usable rows.
    """
    paths = sorted(
        list(folder.glob("*.csv")) + list(folder.glob("*.xlsx")) + list(folder.glob("*.xls"))
    )
    if not paths:
        return None
    frames = []
    for p in paths:
        try:
            df = pd.read_csv(p) if p.suffix.lower() == ".csv" else pd.read_excel(p)
        except Exception as e:
            print(f"  warn: could not read {p.name}: {e}")
            continue
        date_col = _find_col(list(df.columns), DATE_COLS)
        temp_col = _find_col(list(df.columns), TEMP_COLS)
        if not date_col or not temp_col:
            print(f"  warn: missing date/tavg columns in {p.name}: cols={list(df.columns)[:6]}")
            continue
        df["_date"] = pd.to_datetime(df[date_col], dayfirst=True, errors="coerce")
        df["_value"] = pd.to_numeric(df[temp_col], errors="coerce")
        df = df.dropna(subset=["_date", "_value"])
        # BMKG uses 8888/9999 for missing/sensor faults
        df = df[~df["_value"].isin([8888, 9999, -9999])]
        df["year"] = df["_date"].dt.year
        df["month"] = df["_date"].dt.month
        frames.append(df[["year", "month", "_value"]].rename(columns={"_value": "daily"}))
    if not frames:
        return None
    daily = pd.concat(frames, ignore_index=True)
    g = daily.groupby(["year", "month"])["daily"]
    monthly = g.agg(["count", "mean"]).reset_index()
    monthly = monthly[monthly["count"] >= MIN_DAYS_PER_MONTH].copy()
    monthly = monthly.rename(columns={"mean": "value"})[["year", "month", "value"]]
    return monthly.sort_values(["year", "month"]).reset_index(drop=True)
