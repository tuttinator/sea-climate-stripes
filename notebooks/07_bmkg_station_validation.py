"""BMKG / WMO station validation: Jakarta (Tanjung Priok) vs gridded products.

Source paths:

1. **Station (BMKG → WMO → GSOD)**: NOAA's Global Summary of the Day mirrors the
   WMO daily exchange. For Indonesian airports + observatories that means the
   BMKG-operated station. Jakarta/Tanjung Priok (96741099999) has continuous data
   from 1973-01-04 to present; we use that.

2. **Gridded (Berkeley Earth, 1°)**: the same NetCDF used by notebooks 01 and 03,
   sampled at Jakarta's centroid.

3. **Reanalysis (Open-Meteo, ERA5)**: ERA5 daily Tmean cached from notebook 04.

The three series should agree on the long-term trend (climate-change signal)
but diverge on shorter wiggles where station drift, urbanisation, and reanalysis
smoothing diverge.

You can drop manually-downloaded BMKG Data Online CSVs into
``data/raw/bmkg/<station>/`` and notebook 07b will splice them in for further
years — but for the v1 story, GSOD is the cleanest auth-free path.

Run: ``uv run python notebooks/07_bmkg_station_validation.py``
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
        anomaly_series,
        trim_to_contiguous,
    )
    from climate_stripes.export import temperature_series_payload, write_json
    from climate_stripes.noaa_gsod import daily_to_annual as gsod_annual
    from climate_stripes.noaa_gsod import fetch_station
    from climate_stripes.open_meteo import daily_to_annual as om_annual
    from climate_stripes.open_meteo import fetch_daily

    return (
        DEFAULT_BASELINES,
        Path,
        REPO,
        anomaly_series,
        fetch_daily,
        fetch_station,
        gsod_annual,
        np,
        om_annual,
        pd,
        temperature_series_payload,
        trim_to_contiguous,
        write_json,
        xr,
    )


@app.cell
def _(REPO):
    PROCESSED = REPO / "data" / "processed"
    GRIDDED_NC = REPO / "data" / "raw" / "berkeley_earth_gridded" / "Complete_TAVG_LatLong1.nc"
    GSOD_CACHE = REPO / "data" / "raw" / "noaa_gsod"
    OM_CACHE = REPO / "data" / "raw" / "open_meteo"
    JAKARTA = {"lat": -6.21, "lon": 106.85}
    STATION = {
        "wmo": "96741099999",
        "name": "Jakarta — Tanjung Priok (BMKG via NOAA GSOD)",
        "year_start": 1973,
        "year_end": 2024,
    }
    BASELINE_NAME = "1961-2010"
    return BASELINE_NAME, GRIDDED_NC, GSOD_CACHE, JAKARTA, OM_CACHE, PROCESSED, STATION


@app.cell
def _(GSOD_CACHE, STATION, fetch_station, gsod_annual):
    """Download + aggregate the GSOD station."""
    gsod_daily = fetch_station(
        STATION["wmo"], STATION["year_start"], STATION["year_end"], GSOD_CACHE
    )
    print(
        f"  GSOD: {len(gsod_daily)} daily rows, {gsod_daily['DATE'].min()} → {gsod_daily['DATE'].max()}"
    )
    station_annual = gsod_annual(gsod_daily, min_days=300)
    print(station_annual.dropna().tail(5))
    return (station_annual,)


@app.cell
def _(GRIDDED_NC, JAKARTA, np, pd, xr):
    """Sample BE gridded at Jakarta."""
    _ds = xr.open_dataset(GRIDDED_NC, decode_times=False)
    _years = np.floor(_ds["time"].values).astype(int)
    _months = np.round((_ds["time"].values - _years) * 12 + 0.5).astype(int)
    _months = np.clip(_months, 1, 12)
    _cell = _ds["temperature"].sel(
        latitude=JAKARTA["lat"], longitude=JAKARTA["lon"], method="nearest"
    )
    _df = pd.DataFrame(
        {
            "year": _years,
            "month": _months,
            "value": _cell.values,
        }
    )
    _counts = _df.groupby("year")["value"].count()
    _means = _df.groupby("year")["value"].mean()
    _means[_counts < 10] = pd.NA
    be_annual = _means.astype("Float64")
    print(be_annual.dropna().tail(5))
    return (be_annual,)


@app.cell
def _(JAKARTA, OM_CACHE, fetch_daily, om_annual):
    """Reuse the Open-Meteo cache from notebook 04 if it exists."""
    om_daily = fetch_daily(
        lat=JAKARTA["lat"],
        lon=JAKARTA["lon"],
        start="1940-01-01",
        end="2025-12-31",
        timezone="GMT",
        cache_dir=OM_CACHE,
        cache_key="jakarta",
    )
    om_annual_df = om_annual(om_daily, min_days=320)
    print(om_annual_df.dropna().tail(5))
    return (om_annual_df,)


@app.cell
def _(
    BASELINE_NAME,
    DEFAULT_BASELINES,
    PROCESSED,
    STATION,
    anomaly_series,
    be_annual,
    om_annual_df,
    station_annual,
    trim_to_contiguous,
    write_json,
):
    """Re-baseline + emit comparison JSON."""
    window = DEFAULT_BASELINES[BASELINE_NAME]

    # GSOD station only has 1973+, so we can't compute the 1961-2010 baseline from
    # its own data. Use BE's baseline at Jakarta to align the station — i.e. shift
    # the station so its 1991-2020 mean equals BE's 1991-2020 mean. (Cross-baselining.)
    align_window = (1991, 2020)
    station_align = station_annual["tmean"].astype("Float64")
    be_aligned_mean = be_annual.loc[
        (be_annual.index >= align_window[0]) & (be_annual.index <= align_window[1])
    ].mean()
    st_aligned_mean = station_align.loc[
        (station_align.index >= align_window[0]) & (station_align.index <= align_window[1])
    ].mean()
    shift = (
        be_aligned_mean - st_aligned_mean
    )  # added to station to bring it onto BE's anomaly scale
    station_as_anom = (station_align + shift) - be_annual.loc[
        (be_annual.index >= window[0]) & (be_annual.index <= window[1])
    ].mean()

    be_anom = anomaly_series(be_annual, window)
    om_anom = anomaly_series(om_annual_df["tmean"].astype("Float64"), window)

    payload = {
        "location_id": "jakarta",
        "location_name": "Jakarta",
        "baseline": BASELINE_NAME,
        "unit": "degC",
        "alignment_note": (
            "GSOD station doesn't reach the 1961-2010 baseline window, so it is "
            "shifted so its 1991-2020 mean matches the BE gridded 1991-2020 mean, "
            "then expressed as anomalies on the same baseline."
        ),
        "series": [
            {
                "id": "station",
                "label": STATION["name"],
                "metric": "annual_mean_temperature_anomaly",
                "data": [
                    {"year": int(y), "value": round(float(v), 3)}
                    for y, v in trim_to_contiguous(station_as_anom).items()
                    if v is not None and not (isinstance(v, float) and v != v)
                ],
            },
            {
                "id": "be_gridded",
                "label": "Berkeley Earth 1° gridded (Jakarta cell)",
                "metric": "annual_mean_temperature_anomaly",
                "data": [
                    {"year": int(y), "value": round(float(v), 3)}
                    for y, v in trim_to_contiguous(be_anom).items()
                    if v is not None and not (isinstance(v, float) and v != v)
                ],
            },
            {
                "id": "era5",
                "label": "ERA5 reanalysis (Open-Meteo, Jakarta cell)",
                "metric": "annual_mean_temperature_anomaly",
                "data": [
                    {"year": int(y), "value": round(float(v), 3)}
                    for y, v in trim_to_contiguous(om_anom).items()
                    if v is not None and not (isinstance(v, float) and v != v)
                ],
            },
        ],
    }
    out = write_json(PROCESSED / "bmkg_validation.json", payload)
    print(f"Wrote {out}")
    return


if __name__ == "__main__":
    app.run()
