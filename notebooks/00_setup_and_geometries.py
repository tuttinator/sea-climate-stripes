"""Download Natural Earth admin-1 provinces, dissolve into six Indonesian island groups."""

import marimo

__generated_with = "0.10.0"
app = marimo.App(width="medium")


@app.cell
def _():
    import sys
    from pathlib import Path

    REPO = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(REPO / "src"))

    from climate_stripes.geometries import load_indonesia_islands

    return REPO, load_indonesia_islands


@app.cell
def _(REPO, load_indonesia_islands):
    GEO = REPO / "data" / "geo"
    GEO.mkdir(parents=True, exist_ok=True)
    islands = load_indonesia_islands(GEO)
    out = GEO / "indonesia_islands.geojson"
    islands.to_file(out, driver="GeoJSON")
    print(f"Wrote {out} — {len(islands)} islands")
    for _, row in islands.iterrows():
        print(f"  {row['island']:15s}  {row['label']}")
    return GEO, islands, out


if __name__ == "__main__":
    app.run()
