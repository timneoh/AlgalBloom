# Algal Bloom Outlook

**A free 7-day satellite chlorophyll-a outlook for 57 Tasmanian shellfish harvest areas and 49 South Australian aquaculture zones, updated daily.**

**Live site:** https://timneoh.github.io/AlgalBloom/ · [![ci](https://github.com/timneoh/AlgalBloom/actions/workflows/ci.yml/badge.svg)](https://github.com/timneoh/AlgalBloom/actions/workflows/ci.yml) [![daily_forecast](https://github.com/timneoh/AlgalBloom/actions/workflows/daily_forecast.yml/badge.svg)](https://github.com/timneoh/AlgalBloom/actions/workflows/daily_forecast.yml)

> **Experimental research tool.** Indicates chlorophyll-a (algal biomass), not toxins or harmful species. Not a substitute for official harvest decisions by ShellMAP (Tasmania) or SASQAP (South Australia).

![Tour: search a town, open an area, switch on the chlorophyll layer](docs/img/readme/tour.gif)

**[Non-technical summary](docs/summary.md)**

## Why this exists

Algal blooms close shellfish harvest areas and can kill farmed stock. The 2025 *Karenia* bloom in South Australia showed how quickly conditions can change. The official programs (ShellMAP, SASQAP) test water and flesh, and publish the **current** harvest status. They do not publish an outlook. Meanwhile, satellites measure chlorophyll-a over every lease almost daily, for free. This project asks a narrow question: **how much can a free, transparent, honestly evaluated satellite outlook add, at zero running cost?**

## What it shows

- **A tier for each of 57 Tasmanian harvest areas and 49 South Australian aquaculture zones** (High / Moderate / Low): the probability that the area's chlorophyll-a will exceed its own monthly 90th percentile over the next 7 days.
- **Evidence for each area:** chlorophyll relative to its monthly median, the trend, cloud-free days, the official status (Tasmania), and a 90-day record.
- **Map layers:** 7-day chlorophyll-a and sea surface temperature (SST) anomaly, for Tasmania and South Australia.
- **Town search:** for example, "Devonport" lists the harvest areas within 25 km.
- **[Verification](https://timneoh.github.io/AlgalBloom/verification.html):** each published outlook is compared with what the satellite later observed, with official status changes, and with the weekly Biotoxin News results.

It is **not** a toxin forecast. Some toxic species, such as *Alexandrium* and *Dinophysis*, cause problems at low biomass without raising chlorophyll.

## How it works

1. **Every day**, a scheduled GitHub Actions job downloads the newest Copernicus Sentinel-3 OLCI chlorophyll-a at 300 m resolution, about 2 days behind real time.
2. For each area plus a 2 km buffer, it takes the **median of the cloud-free pixels**.
3. It compares the result with the area's **2016–2022 median for that month**, and averages the last 14 days, giving partly cloudy days less weight.
4. A **calibrated logistic model** turns that score into a probability. The tier cut-offs are chosen so that, in the data used to set them, about 20% of normal weeks are flagged Moderate or above and 5% High. Each state has its own calibration and cut-offs.
5. The job publishes **small static files** (GeoJSON, JSON, PNG) to GitHub Pages. The website reads them directly: there is no server and no running cost.

```mermaid
flowchart LR
  subgraph Daily["GitHub Actions (daily, free)"]
    A["archive_status<br/>ShellMAP status + Biotoxin News"] --> L[("labels/<br/>status archive")]
    F["daily_forecast"] --> M["score + calibrate<br/>(persistence model)"]
    M --> P["publish<br/>GeoJSON · JSON · PNG"]
    M --> R[("archive/<br/>chl + issued outlooks")]
    L --> V["Verification page"]
    R --> V
  end
  C["Copernicus Marine<br/>OLCI chl-a · OSTIA SST"] --> F
  P --> G["gh-pages branch"] --> W["GitHub Pages<br/>static site (MapLibre)"]
  V --> G
  U(("User's browser")) --> W
```

## Results (honest version)

### Tasmania

These scores are for **model version 1.0**: baselines from 2016–2022, calibration and tier cut-offs from 2023, scored once on 2024–2026 after everything was frozen. PR-AUC is the score to compare, and random guessing scores the bloom-week rate.

**The live site runs version 1.1.** It uses the same score, but its calibration and tier cut-offs were refit on January 2023 to October 2026, which includes the test years. It therefore has no independent test score. Its live record is on the [Verification](https://timneoh.github.io/AlgalBloom/verification.html) page.

| Method | PR-AUC | Brier |
|---|---|---|
| **Persistence of recent chlorophyll (chosen method, v1.0)** | **0.555** | **0.126** |
| Seasonal climatology | 0.171 | 0.155 |
| Copernicus BGC model (given perfect hindsight) | 0.152 | 0.150 |
| Gradient boosting with weather, SST and currents | 0.370 | 0.136 |
| *Random guessing (bloom-week rate)* | *0.181* | – |

- **Persistence beats every baseline in each test year**, but its skill is modest in ordinary years (2024: 0.17 vs a rate of 0.12; 2025: 0.16 vs 0.09). A long high-chlorophyll period in 2026 lifts the pooled score.
- **Adding weather, SST and currents did not help.** In year-by-year tests, the boosted model was worse than persistence in 2 years, tied in 3 and better in 1, so the simpler method shipped.
- **Harmful species, Maria Island:** Moderate or High was flagged before **64%** of visits with a harmful-species alert, **and before 64% of visits without one**. So there is no discrimination: chlorophyll is a biomass proxy.
- **South Australian *Karenia* case study:** Tasmania's model, applied unchanged to Gulf St Vincent, was **Low** at the 1 May 2025 sample (*Karenia* already present, 50 cells/L), reached High on 22 June, and was High at the 3 July sample (113,000 cells/L). Nothing was sampled between those dates, so **this does not show early warning**. It is one bloom at one station.

### South Australia (aquaculture zones)

Baselines from 2016–2022, calibration and cut-offs from 2023 only. A go/no-go rule was fixed in advance and passed on held-out months of 2023. The model was then frozen and scored once on 2024–2026. This is the live model.

| Method | PR-AUC | Brier |
|---|---|---|
| **Outlook (persistence)** | **0.488** | **0.129** |
| Seasonal climatology | 0.187 | 0.160 |
| Copernicus BGC model (perfect hindsight) | 0.174 | 0.160 |
| *Bloom-week rate* | *0.188* | – |

- It beat every baseline in each year (PR-AUC 0.43, 0.45 and 0.56) and in all four sub-regions (0.34 to 0.55).
- High weeks exceeded the threshold 52% of the time, Moderate 24% and Low 9%. **High was over-used:** 9.4% of normal weeks, against the 5% intended.
- The test was not fully untouched: three South Australian stations were examined earlier for the case study above.

Full detail: [model card](docs/model_card.md).

## Limitations

- **A proxy, not a toxin forecast.** Low does not mean the absence of harmful species.
- **It reacts; it doesn't predict onsets.** It says "conditions have been unusual and are likely to stay so".
- **Coastal satellite chlorophyll is optically contaminated.** Sediment and tannins after rain can read as chlorophyll.
- **About one-third of area-days are cloud-free.** After 14 cloudy days, an area shows its seasonal baseline probability.
- **Tasmanian areas are shown as points.** The boundary polygons are not published until theLIST confirms their licence. Each area links to its official ShellMAP map instead.
- **South Australian areas are aquaculture zones, not SASQAP harvest areas.** Some are for tuna, finfish or algae, and no official status is recorded for them.

## Screenshots

| Area panel | Town search | Chlorophyll layer |
|---|---|---|
| ![Area panel](docs/img/readme/panel.png) | ![Town search](docs/img/readme/search.png) | ![Chlorophyll layer](docs/img/readme/chlorophyll.png) |

| Verification | Phone |
|---|---|
| ![Verification page](docs/img/readme/verification.png) | ![Phone view](docs/img/readme/mobile.png) |

Screenshots captured from the live site on 24 Nov 2026 with `tools/screenshots.mjs`.

## Run it yourself

Requirements: [uv](https://docs.astral.sh/uv/), a free [Copernicus Marine](https://marine.copernicus.eu/) account, and Node.js (optional, for the JavaScript checks and screenshots).

```bash
uv sync                                   # Python 3.12 environment, exact pinned versions
# Create a file named .env (git-ignored, never commit it) with your Copernicus Marine login:
#   COPERNICUSMARINE_SERVICE_USERNAME=...
#   COPERNICUSMARINE_SERVICE_PASSWORD=...
uv run pytest -q && uv run ruff check .   # tests and lint

# One forecast, written to _site/ (no archive update), then preview it
uv run python -m pipeline.forecast.daily --site _site
uv run python -m http.server -d _site 8000
```

- The daily job needs each area's satellite pixels. Build them once from the theLIST polygons with `uv run python -m pipeline.forecast.area_pixels --export`.
- **GitHub Actions secrets:** `COPERNICUSMARINE_SERVICE_USERNAME`, `COPERNICUSMARINE_SERVICE_PASSWORD`, and `TAS_AREA_PIXELS` (the exported pixel list).
- Rebuilding the training history and model: each step's command and inputs are in the module docstrings of `pipeline/fetch`, `pipeline/features` and `pipeline/model`.

## Repository layout

| Path | Contents |
|---|---|
| `pipeline/` | Python package: `fetch/`, `features/`, `labels/`, `model/`, `forecast/` (daily job), `publish/` (site files) |
| `web/` | Static site: HTML, CSS, vanilla JS modules; MapLibre, uPlot and Inter vendored |
| `labels/` | Committed archive of official status snapshots, Biotoxin News issues, harmful-species events |
| `archive/` | Committed daily chlorophyll stats and every published outlook |
| `models/` | Deployed calibration, baselines, thresholds, SST climatology, evaluation results |
| `docs/` | Data sources and licences, model card, About page, non-technical summary |
| `tools/` | Screenshot and GIF scripts for this README |
| `.github/workflows/` | `ci`, `archive_status`, `daily_forecast`, `publish_web` |

## Data sources

- **Copernicus Marine Service:** "Generated using E.U. Copernicus Marine Service Information". OLCI chlorophyll ([10.48670/moi-00278](https://doi.org/10.48670/moi-00278), [moi-00280](https://doi.org/10.48670/moi-00280)) and OSTIA SST ([moi-00165](https://doi.org/10.48670/moi-00165), [moi-00168](https://doi.org/10.48670/moi-00168)).
- **NRE Tasmania (ShellMAP):** harvest status, Biotoxin News and management plans, © State of Tasmania, non-commercial use.
- **theLIST:** harvest-area locations derived from it, © State of Tasmania.
- **theLIST:** Tasmanian marine farm leases, © State of Tasmania, CC BY 3.0 AU (shapes simplified; not harvest areas).
- **PIRSA:** South Australian [aquaculture zones](https://data.sa.gov.au/data/dataset/aquaculture-zones), CC BY 3.0 AU (shapes repaired and simplified).
- **IMOS:** phytoplankton counts (evaluation), CC BY 4.0.
- **Open-Meteo:** ERA5 weather (model testing only), CC BY 4.0.
- **OpenStreetMap:** basemap via OpenFreeMap, and place names (ODbL).

Full licence notes: [`docs/data_sources.md`](docs/data_sources.md).

## Next steps

- **South Australia:** replace the aquaculture zones with SASQAP harvest areas once PIRSA provides them.
- **Species-aware outlook:** request ShellMAP's historical phytoplankton monitoring data, and test Copernicus's dinoflagellate product when it can be subset.
- **Rolling recalibration and retraining** on the archive of published outlooks, once it holds a year of data.
- **Alerts:** optional email or RSS when an area changes tier. That needs a free delivery option first.
- **More states.**

## Licence

**No licence is granted.** The code and content are © the author, all rights reserved: you may view them here, but not reuse them without permission. Data remain under their providers' licences listed above.
