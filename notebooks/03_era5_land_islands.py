"""Aggregate gridded temperature to Indonesian island masks.

Default source is the Berkeley Earth 1° land-only gridded NetCDF
(``Complete_TAVG_LatLong1.nc``) — public on S3, no auth needed. This file holds
monthly anomalies vs BE's 1951–1980 baseline; we re-baseline to our chosen
window after aggregation.

To swap in ERA5-Land later (≈ 0.1° resolution, more current), wire ``cdsapi`` into
``fetch_era5_land()`` and point ``GRIDDED_NC`` at the resulting NetCDF — the rest of
the pipeline is unchanged.

Run: ``uv run python notebooks/03_era5_land_islands.py``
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

    import geopandas as gpd
    import numpy as np
    import pandas as pd
    import regionmask
    import xarray as xr

    from climate_stripes.anomalies import (
        DEFAULT_BASELINES,
        anomaly_series,
        trim_to_contiguous,
    )
    from climate_stripes.export import temperature_series_payload, write_json
    from climate_stripes.geometries import ISLAND_LABELS

    return (
        DEFAULT_BASELINES,
        ISLAND_LABELS,
        Path,
        REPO,
        anomaly_series,
        gpd,
        np,
        pd,
        regionmask,
        temperature_series_payload,
        trim_to_contiguous,
        write_json,
        xr,
    )


@app.cell
def _(REPO):
    GRIDDED_NC = REPO / "data" / "raw" / "berkeley_earth_gridded" / "Complete_TAVG_LatLong1.nc"
    ISLANDS_GEOJSON = REPO / "data" / "geo" / "indonesia_islands.geojson"
    PROCESSED = REPO / "data" / "processed"
    PRIMARY_BASELINE = "1961-2010"
    return GRIDDED_NC, ISLANDS_GEOJSON, PRIMARY_BASELINE, PROCESSED


@app.cell
def _(GRIDDED_NC, xr):
    if not GRIDDED_NC.exists():
        raise FileNotFoundError(
            f"{GRIDDED_NC} not found. Download with:\n"
            f"  curl -L -o {GRIDDED_NC} "
            f"https://berkeley-earth-temperature.s3.us-west-1.amazonaws.com/Global/Gridded/Complete_TAVG_LatLong1.nc"
        )
    ds = xr.open_dataset(GRIDDED_NC, decode_times=False)
    print(ds)
    return (ds,)


@app.cell
def _(ds, np, xr):
    """Slice Indonesia bbox and convert BE's decimal-year time axis to a real index."""
    indo = ds.sel(latitude=slice(-12, 7), longitude=slice(94, 142))
    years = np.floor(indo["time"].values).astype(int)
    months = np.round((indo["time"].values - years) * 12 + 0.5).astype(int)
    months = np.clip(months, 1, 12)
    indo = indo.assign_coords(
        year=("time", years),
        month=("time", months),
        time=xr.cftime_range(
            start=f"{years[0]}-{months[0]:02d}-15",
            periods=len(years),
            freq="MS",
        ),
    )
    return (indo,)


@app.cell
def _(ISLANDS_GEOJSON, gpd, indo, regionmask):
    islands = gpd.read_file(ISLANDS_GEOJSON).reset_index(drop=True)
    islands["number"] = islands.index
    masks = regionmask.from_geopandas(islands, names="label", abbrevs="island", numbers="number")
    mask = masks.mask(indo["longitude"], indo["latitude"])
    return islands, mask, masks


@app.cell
def _(indo, islands, mask, np, pd):
    """For each island, area-weighted (cos-lat) monthly mean → annual mean."""
    lat_vals = indo["latitude"].values
    cos_lat = np.cos(np.deg2rad(lat_vals))
    # 2-D weights shaped (lat, lon)
    sample_field = indo["temperature"].isel(time=0).values  # (lat, lon)
    weight_2d = np.broadcast_to(cos_lat[:, None], sample_field.shape)
    mask_vals = mask.values  # (lat, lon)

    rows = []
    temp = indo["temperature"].values  # (time, lat, lon)
    valid = ~np.isnan(temp)

    for i, isl in islands.iterrows():
        sel = mask_vals == i
        w = sel * weight_2d
        if w.sum() == 0:
            continue
        w_full = np.broadcast_to(w, temp.shape) * valid
        ws = (np.where(valid, temp, 0) * w_full).sum(axis=(1, 2))
        wn = w_full.sum(axis=(1, 2))
        with np.errstate(invalid="ignore", divide="ignore"):
            monthly_mean = np.where(wn > 0, ws / wn, np.nan)
        df = pd.DataFrame(
            {
                "year": indo["year"].values,
                "month": indo["month"].values,
                "value": monthly_mean,
            }
        )
        annual = df.groupby("year")["value"].agg(["count", "mean"])
        annual["mean"] = annual["mean"].where(annual["count"] >= 10)
        for y, row in annual.iterrows():
            rows.append(
                {
                    "island": isl["island"],
                    "label": isl["label"],
                    "year": int(y),
                    "value": row["mean"],
                }
            )

    long_df = pd.DataFrame(rows)
    return (long_df,)


@app.cell
def _(DEFAULT_BASELINES, anomaly_series, long_df, trim_to_contiguous):
    """Re-baseline each island; trim each series to the longest contiguous run."""
    by_island = {}
    for (island, label), grp in long_df.groupby(["island", "label"]):
        series = grp.set_index("year")["value"].astype("Float64")
        baselines = {
            name: trim_to_contiguous(anomaly_series(series, window))
            for name, window in DEFAULT_BASELINES.items()
        }
        by_island[island] = {"label": label, "annual": series, "baselines": baselines}
    return (by_island,)


@app.cell
def _(PRIMARY_BASELINE, PROCESSED, by_island, temperature_series_payload, write_json):
    for baseline in ("1961-2010", "1981-2010", "1991-2020"):
        payload = {
            "baseline": baseline,
            "dataset": "Berkeley Earth (gridded, 1°)",
            "metric": "annual_mean_temperature_anomaly",
            "unit": "degC",
            "note": "Area-weighted monthly anomaly over each island mask, re-baselined.",
            "locations": [
                temperature_series_payload(
                    location_id=island,
                    location_name=info["label"],
                    country="Indonesia",
                    dataset="Berkeley Earth (gridded)",
                    baseline=baseline,
                    series=info["baselines"][baseline],
                )
                for island, info in by_island.items()
            ],
        }
        out = write_json(PROCESSED / f"islands_temperature__{baseline}.json", payload)
        print(f"Wrote {out}")
        if baseline == PRIMARY_BASELINE:
            write_json(PROCESSED / "islands_temperature.json", payload)
    return


if __name__ == "__main__":
    app.run()
