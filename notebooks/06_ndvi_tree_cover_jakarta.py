"""MOD13Q1 NDVI (250 m) → kelurahan tree-cover overlay for the night-heat map."""

import marimo

__generated_with = "0.10.0"
app = marimo.App(width="medium")


@app.cell
def _():
    import sys
    from pathlib import Path

    from dotenv import load_dotenv

    REPO = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(REPO / "src"))
    load_dotenv(REPO / ".env")

    import earthaccess

    return REPO, earthaccess


@app.cell
def _(REPO):
    RAW = REPO / "data" / "raw" / "modis_ndvi"
    PROCESSED = REPO / "data" / "processed"
    JAKARTA_BBOX = (106.65, -6.40, 107.00, -6.05)
    RAW.mkdir(parents=True, exist_ok=True)
    return JAKARTA_BBOX, PROCESSED, RAW


@app.cell
def _(JAKARTA_BBOX, RAW, earthaccess):
    auth = earthaccess.login(strategy="environment", persist=True)
    if not auth.authenticated:
        raise RuntimeError("Earthdata auth failed — see .env.example.")
    granules = earthaccess.search_data(
        short_name="MOD13Q1",
        bounding_box=JAKARTA_BBOX,
        temporal=("2020-01-01", "2024-12-31"),
        count=200,
    )
    print(f"Found {len(granules)} MOD13Q1 granules over DKI Jakarta (2020–2024)")
    # files = earthaccess.download(granules, local_path=str(RAW))
    return (granules,)


@app.cell
def _(PROCESSED):
    # TODO: aggregate NDVI to kelurahan, compute mean NDVI 2020–2024,
    # emit jakarta_ndvi.json shaped like the LST file so the map can overlay.
    print(f"TODO: write {PROCESSED / 'jakarta_ndvi.json'}")
    return


if __name__ == "__main__":
    app.run()
