# Algal Bloom Outlook

**A free 7-day satellite chlorophyll-a outlook for 57 Tasmanian shellfish harvest areas and 49 South Australian aquaculture zones, updated daily.**

**Live site:** https://timneoh.github.io/AlgalBloom/ · [![ci](https://github.com/timneoh/AlgalBloom/actions/workflows/ci.yml/badge.svg)](https://github.com/timneoh/AlgalBloom/actions/workflows/ci.yml) [![daily_forecast](https://github.com/timneoh/AlgalBloom/actions/workflows/daily_forecast.yml/badge.svg)](https://github.com/timneoh/AlgalBloom/actions/workflows/daily_forecast.yml)

> **Experimental research tool.** Indicates chlorophyll-a (algal biomass), not toxins or harmful species. Not a substitute for official harvest decisions by ShellMAP (Tasmania) or SASQAP (South Australia).

![Tour: search a town, open an area, switch on the chlorophyll layer](docs/img/readme/tour.gif)

**More detail:** [Non-technical summary](docs/summary.md) · [Model card](docs/model_card.md) · [Verification](https://timneoh.github.io/AlgalBloom/verification.html)

## Why

Official programs publish the **current** harvest status, not an outlook. Satellites see chlorophyll-a over every lease almost daily, for free. The question: **how much can a free, transparent, honestly tested satellite outlook add, at zero running cost?**

## What it shows

- **High / Moderate / Low for each area:** the probability that its chlorophyll-a will exceed its own monthly 90th percentile in the next 7 days.
- **The evidence behind it:** recent chlorophyll against normal, trend, cloud-free days, the official status (Tasmania) and a 90-day record.
- **Map layers** for chlorophyll-a and sea surface temperature anomaly, and a **Verification** page that checks every published outlook against what happened.

## How it works

Every day, a free GitHub Actions job takes Copernicus Sentinel-3 chlorophyll (300 m, about 2 days old) for each area. It compares the last 14 days with the area's 2016–2022 normal for that month. A calibrated model turns that into a probability, and the job publishes small static files to GitHub Pages. There is no server.

```mermaid
flowchart LR
  C["Copernicus Marine<br/>chlorophyll · SST"] --> F["daily_forecast<br/>score + calibrate"]
  S["ShellMAP status<br/>+ Biotoxin News"] --> A["archive_status"]
  F --> P["GitHub Pages<br/>static site"]
  F --> R[("archive/")]
  A --> L[("labels/")]
  R & L --> V["Verification page"] --> P
```

## Results

Each model was frozen, then scored once on 2024–2026. PR-AUC (higher is better):

| Method | Tasmania | South Australia |
|---|---|---|
| **Outlook (persistence of recent chlorophyll)** | **0.555** | **0.488** |
| Seasonal climatology | 0.171 | 0.187 |
| Copernicus biogeochemical model (perfect hindsight) | 0.152 | 0.174 |
| *Random guessing (bloom-week rate)* | *0.181* | *0.188* |

- **It beats every baseline in every test year**, but skill is modest in ordinary years (Tasmania 2024: 0.17 against a 0.12 rate).
- **Adding weather, SST and currents didn't help** (gradient boosting: 0.370), so the simpler method shipped.
- **It does not detect harmful species:** at Maria Island it flagged 64% of visits with a harmful-species alert, and 64% without.
- **Tasmania's live version (1.1)** was recalibrated on data that includes the test years, so its only independent record is the Verification page.
- **South Australia over-uses High:** 9.4% of normal weeks, against 5% intended.

Year-by-year scores, Brier scores and the *Karenia* case study are in the [model card](docs/model_card.md).

## Limitations

- **A biomass proxy, not a toxin forecast.** Low does not mean no harmful species.
- **It reacts rather than predicting onsets.** Coastal readings can be inflated by sediment and tannins.
- **Clouds:** about a third of area-days are clear. After 14 cloudy days, an area shows its seasonal average.
- **Areas:** Tasmanian harvest areas are points until theLIST confirms the boundary licence. South Australian areas are aquaculture zones, not SASQAP harvest areas.

## Run it yourself

Needs [uv](https://docs.astral.sh/uv/) and a free [Copernicus Marine](https://marine.copernicus.eu/) account.

```bash
uv sync                                   # exact pinned versions
# .env (git-ignored): COPERNICUSMARINE_SERVICE_USERNAME=... and COPERNICUSMARINE_SERVICE_PASSWORD=...
uv run pytest -q && uv run ruff check .
uv run python -m pipeline.forecast.daily --site _site    # one forecast, no archive update
uv run python -m http.server -d _site 8000
```

The Tasmanian pixel lists come from theLIST polygons (`uv run python -m pipeline.forecast.area_pixels --export`). GitHub Actions needs the secrets `COPERNICUSMARINE_SERVICE_USERNAME`, `COPERNICUSMARINE_SERVICE_PASSWORD` and `TAS_AREA_PIXELS`. Each training step is documented in its module in `pipeline/`.

**Layout:** `pipeline/` Python package · `web/` static site (vanilla JS, MapLibre) · `labels/` and `archive/` committed records · `models/` deployed model files · `docs/` · `.github/workflows/`

## Data sources

- **Copernicus Marine Service:** "Generated using E.U. Copernicus Marine Service Information". Chlorophyll [10.48670/moi-00278](https://doi.org/10.48670/moi-00278), [moi-00280](https://doi.org/10.48670/moi-00280); SST [moi-00165](https://doi.org/10.48670/moi-00165), [moi-00168](https://doi.org/10.48670/moi-00168).
- **© State of Tasmania:** ShellMAP status, Biotoxin News and management plans (NRE Tasmania, non-commercial use); harvest-area locations and marine farm leases (theLIST; leases CC BY 3.0 AU, simplified).
- **PIRSA:** South Australian [aquaculture zones](https://data.sa.gov.au/data/dataset/aquaculture-zones), CC BY 3.0 AU (repaired and simplified).
- **IMOS** phytoplankton counts (CC BY 4.0) · **Open-Meteo** ERA5 weather (CC BY 4.0) · **OpenStreetMap** basemap via OpenFreeMap, and place names (ODbL).

Full licence notes: [`docs/data_sources.md`](docs/data_sources.md).

## Next steps

SASQAP harvest areas once PIRSA provides them · species-aware outlooks · retraining on a year of published outlooks · optional tier-change alerts.

## Licence

**No licence is granted.** Code and content © the author, all rights reserved. Data remain under their providers' licences.
