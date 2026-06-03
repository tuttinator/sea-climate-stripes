# Tests

No automated tests in this directory yet. The CI workflow runs `ruff check` +
`ruff format --check` + `uv lock --check` on every PR; the notebooks themselves
aren't exercised in CI because several download multi-GB datasets.

Contributions of cheap, fixture-driven tests are welcome — likely candidates:

- `test_anomalies.py` — `baseline_mean` / `anomaly_series` / `trim_to_contiguous`
  against synthetic Series.
- `test_export.py` — round-trip `temperature_series_payload` /
  `rainfall_series_payload` through `write_json`.
- `test_noaa_gsod.py` — parse a tiny cached GSOD CSV fixture, assert the
  Fahrenheit→Celsius conversion and missing-value handling.

See `CONTRIBUTING.md` for setup.
