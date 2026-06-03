"""NOAA Global Summary of the Day (GSOD) — the public mirror of WMO station data.

For Indonesian stations the records come from BMKG via the WMO data exchange.
This module fetches per-year CSVs from NCEI, converts the Fahrenheit fields to
Celsius, and aggregates to monthly/annual means.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import requests

GSOD_URL = "https://www.ncei.noaa.gov/data/global-summary-of-the-day/access/{year}/{station}.csv"

# Sentinel values used by GSOD for "missing"
MISSING = (9999.9, 999.9, 99.99)


def fetch_year(station: str, year: int, cache_dir: Path) -> pd.DataFrame | None:
    """Fetch one year of GSOD for ``station``. Returns ``None`` if the file is empty
    or absent.
    """
    cache_dir.mkdir(parents=True, exist_ok=True)
    cached = cache_dir / f"{station}_{year}.csv"
    if not cached.exists() or cached.stat().st_size == 0:
        url = GSOD_URL.format(year=year, station=station)
        r = requests.get(url, timeout=60)
        if r.status_code != 200 or not r.text.strip():
            return None
        cached.write_text(r.text)
    if cached.stat().st_size < 200:  # tiny file → almost no records
        return None
    return _parse(cached)


def fetch_station(station: str, year_start: int, year_end: int, cache_dir: Path) -> pd.DataFrame:
    frames = []
    for y in range(year_start, year_end + 1):
        df = fetch_year(station, y, cache_dir)
        if df is not None and not df.empty:
            frames.append(df)
    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)


def _parse(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    df.columns = [c.strip() for c in df.columns]
    df["DATE"] = pd.to_datetime(df["DATE"], errors="coerce")
    for col in ("TEMP", "MAX", "MIN"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
        df.loc[df[col].isin(MISSING), col] = pd.NA
        # Fahrenheit → Celsius
        df[col] = (df[col] - 32.0) * 5.0 / 9.0
    return df[["STATION", "DATE", "NAME", "TEMP", "MAX", "MIN"]].rename(
        columns={"TEMP": "tmean", "MAX": "tmax", "MIN": "tmin"}
    )


def daily_to_annual(df: pd.DataFrame, min_days: int = 300) -> pd.DataFrame:
    if df.empty:
        return df
    by_year = df.groupby(df["DATE"].dt.year)
    counts = by_year[["tmin", "tmax", "tmean"]].count()
    means = by_year[["tmin", "tmax", "tmean"]].mean()
    masked = means.where(counts >= min_days)
    masked.index.name = "year"
    return masked
