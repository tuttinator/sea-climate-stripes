"""Build the ENSO / IOD / haze overlay file used by the rainfall stripes section.

Sources:
  * NOAA CPC Oceanic Niño Index (ONI) — three-month running mean SSTA in the Niño 3.4 region.
    Threshold convention: 0.5–0.9 weak, 1.0–1.4 moderate, 1.5–1.9 strong, ≥ 2.0 very strong.
    https://origin.cpc.ncep.noaa.gov/products/analysis_monitoring/ensostuff/ONI_v5.php
  * BoM IOD index — positive IOD years drier than usual for eastern Indonesia.
  * Curated Indonesia haze-event years from public reports (peat-fire driven).
"""

import marimo

__generated_with = "0.10.0"
app = marimo.App(width="medium")


@app.cell
def _():
    import io
    import sys
    from pathlib import Path

    REPO = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(REPO / "src"))

    import pandas as pd
    import requests

    from climate_stripes.export import write_json

    return REPO, io, pd, requests, write_json


@app.cell
def _(REPO):
    PROCESSED = REPO / "data" / "processed"
    RAW = REPO / "data" / "raw" / "enso"
    RAW.mkdir(parents=True, exist_ok=True)
    return PROCESSED, RAW


@app.cell
def _(RAW, io, pd, requests):
    """Pull NOAA CPC ONI three-month running mean (fixed-width ASCII)."""
    url = "https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt"
    cached = RAW / "oni.ascii.txt"
    if not cached.exists():
        cached.write_text(requests.get(url, timeout=60).text)
    long = pd.read_csv(
        io.StringIO(cached.read_text()),
        sep=r"\s+",
        engine="python",
    )
    long.columns = [c.strip().lower() for c in long.columns]
    long = long.rename(columns={"yr": "year", "anom": "oni", "seas": "season"})
    long["year"] = long["year"].astype(int)
    long["oni"] = pd.to_numeric(long["oni"], errors="coerce")
    long = long.dropna(subset=["oni"])
    return (long,)


@app.cell
def _(long):
    """For each year, take the strongest |ONI| value across seasons; classify."""

    def classify(v: float) -> tuple[str | None, str]:
        if v >= 2.0:
            return "el_nino", "Very strong El Niño"
        if v >= 1.5:
            return "el_nino", "Strong El Niño"
        if v >= 1.0:
            return "el_nino", "Moderate El Niño"
        if v >= 0.5:
            return "el_nino", "Weak El Niño"
        if v <= -1.5:
            return "la_nina", "Strong La Niña"
        if v <= -1.0:
            return "la_nina", "Moderate La Niña"
        if v <= -0.5:
            return "la_nina", "Weak La Niña"
        return None, ""

    idx = long.groupby("year")["oni"].apply(lambda s: s.abs().idxmax())
    max_by_year = long.loc[idx.values]
    events = []
    for _, row in max_by_year.iterrows():
        ev_type, label = classify(row["oni"])
        if ev_type:
            events.append(
                {
                    "year": int(row["year"]),
                    "type": ev_type,
                    "label": label,
                    "oni": float(round(row["oni"], 2)),
                }
            )
    return (events,)


@app.cell
def _():
    # Hand-curated overlay events. IOD-positive years from BoM bulletins; haze years
    # from major recorded Indonesia peat-fire/haze episodes.
    iod_positive = [1961, 1963, 1972, 1982, 1994, 1997, 2006, 2012, 2015, 2019, 2023]
    haze_major = [1997, 2002, 2006, 2013, 2015, 2019, 2023]
    return haze_major, iod_positive


@app.cell
def _(PROCESSED, events, haze_major, iod_positive, write_json):
    overlay_events = list(events)
    for y in iod_positive:
        overlay_events.append({"year": y, "type": "iod_positive", "label": "Positive IOD"})
    for y in haze_major:
        overlay_events.append({"year": y, "type": "haze", "label": "Major Indonesia haze episode"})

    # 2026 forecast — explicitly labelled as not observed.
    overlay_events.append(
        {
            "year": 2026,
            "type": "forecast_el_nino",
            "label": "El Niño forecast (NOAA CPC May 2026 outlook: 82% MJJ, 96% DJF)",
        }
    )

    out = write_json(
        PROCESSED / "enso_events.json",
        {
            "dataset": "NOAA CPC ONI v5 + BoM IOD + curated haze list",
            "events": sorted(overlay_events, key=lambda e: (e["year"], e["type"])),
        },
    )
    print(f"Wrote {out} — {len(overlay_events)} events")
    return


if __name__ == "__main__":
    app.run()
