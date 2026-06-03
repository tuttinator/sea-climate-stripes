"""Per-city temperature stripes by sampling the BE 1° gridded NetCDF.

Why gridded rather than BE's per-city S3 files? Two reasons:
  * BE's curated city list only covers ~100 world cities — Bandung, Medan, Auckland,
    Wellington and many SEA cities aren't on it.
  * The curated city files were last refreshed in early 2021; the gridded file is
    the Jan-2025 analysis and runs through Dec 2024.

For each city centroid we take the single 1° grid cell containing it (nearest-neighbour
sel on lat/lon). Annual mean requires ≥ 10 valid months; trimmed to the longest
contiguous run ending at the latest year so the stripes don't have leading gaps.

Run: ``uv run python notebooks/01_berkeley_earth_cities.py``
"""

import marimo

__generated_with = "0.10.0"
app = marimo.App(width="medium")


@app.cell
def _():
    import sys
    from pathlib import Path

    REPO = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(REPO / "src"))

    import numpy as np
    import pandas as pd
    import xarray as xr

    from climate_stripes.anomalies import (
        DEFAULT_BASELINES,
        annual_mean,
        anomaly_series,
        trim_to_contiguous,
    )
    from climate_stripes.berkeley_earth import (
        CITY_CENTROIDS,
        COUNTRY_SLUGS,
        country_url,
        fetch,
        parse_tavg_trend,
    )
    from climate_stripes.export import temperature_series_payload, write_json

    return (
        CITY_CENTROIDS,
        COUNTRY_SLUGS,
        DEFAULT_BASELINES,
        Path,
        REPO,
        annual_mean,
        anomaly_series,
        country_url,
        fetch,
        np,
        parse_tavg_trend,
        pd,
        temperature_series_payload,
        trim_to_contiguous,
        write_json,
        xr,
    )


@app.cell
def _(REPO):
    GRIDDED_NC = REPO / "data" / "raw" / "berkeley_earth_gridded" / "Complete_TAVG_LatLong1.nc"
    RAW = REPO / "data" / "raw" / "berkeley_earth"
    PROCESSED = REPO / "data" / "processed"
    PRIMARY_BASELINE = "1961-2010"
    if not GRIDDED_NC.exists():
        raise FileNotFoundError(
            f"{GRIDDED_NC} not found. Run notebook 03 first (or curl it directly)."
        )
    return GRIDDED_NC, PRIMARY_BASELINE, PROCESSED, RAW


@app.cell
def _(GRIDDED_NC, np, xr):
    """Open the global BE gridded file and convert decimal-year time to a real index."""
    _ds = xr.open_dataset(GRIDDED_NC, decode_times=False)
    _years = np.floor(_ds["time"].values).astype(int)
    _months = np.round((_ds["time"].values - _years) * 12 + 0.5).astype(int)
    _months = np.clip(_months, 1, 12)
    ds = _ds.assign_coords(
        year=("time", _years),
        month=("time", _months),
    )
    return (ds,)


@app.cell
def _(CITY_CENTROIDS, annual_mean, ds, pd):
    """Sample the nearest grid cell for each city; aggregate to an annual series."""
    city_annual: dict[str, pd.Series] = {}
    for _c in CITY_CENTROIDS:
        _cell = ds["temperature"].sel(latitude=_c.lat, longitude=_c.lon, method="nearest")
        _df = pd.DataFrame(
            {
                "year": ds["year"].values,
                "month": ds["month"].values,
                "value": _cell.values,
            }
        )
        city_annual[_c.id] = annual_mean(_df, min_months=10)
    return (city_annual,)


@app.cell
def _(
    CITY_CENTROIDS,
    DEFAULT_BASELINES,
    PRIMARY_BASELINE,
    PROCESSED,
    anomaly_series,
    city_annual,
    temperature_series_payload,
    trim_to_contiguous,
    write_json,
):
    """Write per-baseline + primary city JSON."""
    for _bname, _bwin in DEFAULT_BASELINES.items():
        _payload = {
            "baseline": _bname,
            "dataset": "Berkeley Earth (1° gridded, sampled at city centroid)",
            "metric": "annual_mean_temperature_anomaly",
            "unit": "degC",
            "note": (
                "Each city's series is the nearest 1° BE grid cell, re-baselined and "
                "trimmed to the longest contiguous run ending at the latest year."
            ),
            "locations": [
                temperature_series_payload(
                    location_id=c.id,
                    location_name=c.name,
                    country=c.country,
                    dataset="Berkeley Earth (gridded)",
                    baseline=_bname,
                    series=trim_to_contiguous(anomaly_series(city_annual[c.id], _bwin)),
                )
                for c in CITY_CENTROIDS
            ],
        }
        _out = write_json(PROCESSED / f"cities_temperature__{_bname}.json", _payload)
        print(f"Wrote {_out}")
        if _bname == PRIMARY_BASELINE:
            write_json(PROCESSED / "cities_temperature.json", _payload)
    return


@app.cell
def _(COUNTRY_SLUGS, RAW, country_url, fetch, parse_tavg_trend):
    """Country regional files are still pulled directly from BE's S3 regional dir."""
    country_monthly: dict[str, pd.DataFrame] = {}
    for _slug in COUNTRY_SLUGS:
        _text = fetch(country_url(_slug), RAW / "countries")
        country_monthly[_slug] = parse_tavg_trend(_text)
    return (country_monthly,)


@app.cell
def _(
    COUNTRY_SLUGS,
    DEFAULT_BASELINES,
    PRIMARY_BASELINE,
    PROCESSED,
    annual_mean,
    anomaly_series,
    country_monthly,
    temperature_series_payload,
    trim_to_contiguous,
    write_json,
):
    """Country series — re-baseline + trim."""
    for _bname, _bwin in DEFAULT_BASELINES.items():
        _payload = {
            "baseline": _bname,
            "dataset": "Berkeley Earth (regional)",
            "metric": "annual_mean_temperature_anomaly",
            "unit": "degC",
            "locations": [
                temperature_series_payload(
                    location_id=slug,
                    location_name=name,
                    country=name,
                    dataset="Berkeley Earth",
                    baseline=_bname,
                    series=trim_to_contiguous(
                        anomaly_series(annual_mean(country_monthly[slug]), _bwin)
                    ),
                )
                for slug, name in COUNTRY_SLUGS.items()
            ],
        }
        _out = write_json(PROCESSED / f"countries_temperature__{_bname}.json", _payload)
        print(f"Wrote {_out}")
        if _bname == PRIMARY_BASELINE:
            write_json(PROCESSED / "countries_temperature.json", _payload)
    return


if __name__ == "__main__":
    app.run()
