# Contributing

Thanks for the interest — issues and pull requests are welcome.

## Quick orientation

This repo is the data pipeline behind the [Climate stripes for Indonesia and Southeast Asia](https://caleb-tutty.com/posts/d3-warming-stripes) post. The split is:

- **Python notebooks** (`notebooks/`) fetch raw climate data and emit small JSON
  files into `data/processed/`.
- **Shared helpers** (`src/climate_stripes/`) hold the bits that more than one
  notebook reuses: anomaly maths, station QC, NOAA / Berkeley Earth / Open-Meteo
  clients, GADM admin polygons.
- **The blog repo** (separate) consumes the processed JSON and renders the
  Svelte D3 components.

If you have a richer or fresher data source, swapping in a new notebook is the
expected path. The export schema is documented in [`README.md`](README.md).

## Dev setup

```bash
mise install              # python 3.12, uv
uv sync                   # create .venv, install deps + dev extras
uv pip install pre-commit
pre-commit install        # runs ruff on every commit
```

## Before opening a PR

- `uv run ruff check .` — lint clean.
- `uv run ruff format --check .` — formatting consistent.
- If you touched a notebook, regenerate its JSON output and confirm
  `data/processed/<file>.json` parses cleanly.
- For new data sources, update the README's *Data sources* table and the
  *Licences* section if a different license applies.

CI runs ruff lint + format on PRs. Notebooks aren't executed in CI because
several download multi-GB datasets — local runs are the expectation.

## What I'd love help with

- **A working CHIRPS rainfall pipeline.** The CHC public mirror has no
  Asia-only subset and the global monthly NetCDF is 7+ GB. A windowed COG
  read or a smaller Asia-cropped product would unlock the rainfall-stripes
  section.
- **MODIS night LST aggregation to kelurahan.** Skeleton is in
  `notebooks/04_modis_night_lst_jakarta.py`; the granule → kelurahan join is the
  missing piece.
- **Better BMKG ingestion.** The current path goes via NOAA GSOD (which
  mirrors BMKG's WMO-reported data); a direct BMKG Data Online client
  would extend the long-trend record significantly.
- **Indicator drift.** The bundled BPS-style fixtures used elsewhere in the
  related [`kelurahan-analysis`](https://github.com/tuttinator/kelurahan-analysis)
  starter repo are c. 2022–2023; refreshes against live BPS tables are welcome.

## Code style

- Python 3.12, line length 100, [`ruff`](https://docs.astral.sh/ruff/) for
  lint + format with the rules in `pyproject.toml`.
- Notebooks are [marimo](https://marimo.io/) `.py` files — git-friendly,
  diffable, runnable as scripts via `uv run python notebooks/<NN>_*.py`.
- Variables that appear in multiple marimo cells must be unique across cells.
  Prefix one-shot intermediates with `_` so marimo treats them as private.

## License

By contributing you agree your contribution is licensed under the [MIT License](LICENSE).
