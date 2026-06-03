"""ECOSTRESS L2G LSTE — one-kelurahan zoom for the urban-heat case study.

ECOSTRESS rides on the ISS and overpasses Jakarta at irregular intervals; the L2G
gridded LSTE product is the right one for kelurahan-scale comparison (~70 m).

Needs NASA Earthdata. Picks the case-study kelurahan from
``KELURAHAN_OF_INTEREST`` (default: Penjaringan, North Jakarta).

Status: skeleton — credentials + bbox query are wired; rendering pipeline is a TODO.
"""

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
    RAW = REPO / "data" / "raw" / "ecostress"
    PROCESSED = REPO / "data" / "processed"
    RAW.mkdir(parents=True, exist_ok=True)
    KELURAHAN_OF_INTEREST = "Penjaringan"
    PENJARINGAN_BBOX = (106.74, -6.13, 106.81, -6.08)
    return KELURAHAN_OF_INTEREST, PENJARINGAN_BBOX, PROCESSED, RAW


@app.cell
def _(PENJARINGAN_BBOX, RAW, earthaccess):
    auth = earthaccess.login(strategy="environment", persist=True)
    if not auth.authenticated:
        raise RuntimeError("Earthdata auth failed — see .env.example.")
    granules = earthaccess.search_data(
        short_name="ECO_L2G_LSTE",
        bounding_box=PENJARINGAN_BBOX,
        temporal=("2018-07-01", "2025-12-31"),
        count=50,
    )
    print(f"Found {len(granules)} ECOSTRESS L2G granules over Penjaringan")
    # downloading is opt-in — uncomment when ready
    # files = earthaccess.download(granules, local_path=str(RAW))
    return (granules,)


@app.cell
def _(KELURAHAN_OF_INTEREST, PROCESSED):
    # TODO: open downloaded granules, extract LST band, mosaic, convert K → °C,
    # mask to kelurahan polygon, emit a small GeoJSON or per-pixel JSON for the
    # zoom inset on JakartaNightHeat.svelte.
    print(f"TODO: write {PROCESSED / 'ecostress_' + KELURAHAN_OF_INTEREST.lower() + '.json'}")
    return


if __name__ == "__main__":
    app.run()
