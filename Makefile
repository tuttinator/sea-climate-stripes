# Convenience targets — the notebooks are the source of truth, this is just glue.

BLOG_STATIC := ../caleb-tutty.com/static/data/climate-stripes
PROCESSED   := data/processed

.PHONY: help sync-blog notebooks fetch-cities fetch-chirps fetch-era5 fetch-modis fetch-bmkg

help:
	@echo "Targets:"
	@echo "  fetch-cities  — run notebook 01 (Berkeley Earth)"
	@echo "  fetch-chirps  — run notebook 02 (CHIRPS rainfall)"
	@echo "  fetch-era5    — run notebook 03 (ERA5-Land, needs CDS_API_KEY)"
	@echo "  fetch-modis   — run notebooks 04+06 (MODIS LST + NDVI, needs Earthdata)"
	@echo "  fetch-bmkg    — run notebook 07 (BMKG station validation, manual CSV inputs)"
	@echo "  notebooks     — run all notebooks 00..09 in order"
	@echo "  sync-blog     — rsync data/processed/ → caleb-tutty.com static dir"

fetch-cities:
	uv run python notebooks/01_berkeley_earth_cities.py

fetch-chirps:
	uv run python notebooks/02_chirps_rainfall.py

fetch-era5:
	uv run python notebooks/03_era5_land_islands.py

fetch-modis:
	uv run python notebooks/04_modis_night_lst_jakarta.py
	uv run python notebooks/06_ndvi_tree_cover_jakarta.py

fetch-bmkg:
	uv run python notebooks/07_bmkg_station_validation.py

notebooks:
	for nb in notebooks/0[0-9]_*.py; do echo "→ $$nb"; uv run python "$$nb" || exit 1; done

sync-blog:
	mkdir -p $(BLOG_STATIC)
	rsync -av --delete $(PROCESSED)/ $(BLOG_STATIC)/
	@echo "Synced $(PROCESSED)/ → $(BLOG_STATIC)/"
