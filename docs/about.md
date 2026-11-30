# About

> **Experimental research tool.** Indicates chlorophyll-a (algal biomass), not toxins or harmful species. Not a substitute for official harvest decisions by ShellMAP (Tasmania) or SASQAP (South Australia).

## Overview

The outlook gives the probability that satellite chlorophyll-a in each area will exceed the area's 90th percentile for the calendar month (2016–2022) over the next 7 days. It indicates algal biomass. It does not forecast toxins or harmful species.

Areas are 57 ShellMAP harvest areas in Tasmania and 49 PIRSA aquaculture zones in South Australia. **The South Australian zones are not SASQAP harvest areas.**

| Tier | Tasmania | South Australia |
|---|---|---|
| **H** High | ≥ 36% | ≥ 21% |
| **M** Moderate | 19–36% | 12–21% |
| **L** Low | < 19% | < 12% |

Each state's cut-offs are set so that about 20% of normal weeks are rated Moderate or above, and 5% High, in the data used to set them. The same tier therefore means a different probability in each state. Low does not indicate the absence of harmful species.

Map layers: chlorophyll-a (7-day median) and sea surface temperature (SST) anomaly relative to 1991–2020.

## Method

1. **Input.** Copernicus Sentinel-3 OLCI chlorophyll-a, 300 m, daily, about 2 days behind real time.
2. **Area value.** The median of cloud-free pixels within each area and a 2 km buffer.
3. **Score.** The 14-day mean of the log anomaly against the area's monthly median, weighted by cloud-free fraction.
4. **Probability.** Logistic (Platt) calibration, fitted on 2023–2026 (Tasmania) or 2023 (South Australia). Tier thresholds are set at 20% and 5% false-alarm rates.

A gradient-boosted model using weather, SST, currents and seasonality did not outperform this persistence method in year-by-year testing (2018–2023). Full evaluation: [model card](model-card.html). Ongoing results: [verification](verification.html).

## Limitations

- **Proxy.** Chlorophyll-a does not measure toxins. *Alexandrium* and *Dinophysis* can be harmful at low biomass. The forecast did not discriminate harmful-species events at Maria Island (IMOS NRS).
- **Persistence.** The forecast responds to observed conditions; it does not predict bloom onset.
- **Optical contamination.** Inshore values may be inflated by sediment and dissolved organic matter, particularly after rainfall.
- **Cloud.** About one-third of area-days have usable imagery. After 14 days without imagery, the seasonal baseline probability is shown.
- **Locations.** Tasmanian harvest areas are shown as points pending boundary licensing. The outlines shown in Tasmania are marine farm leases, not harvest areas.
- **South Australian zones.** Some are for tuna, finfish or algae rather than shellfish, and no official status is recorded for them. In 2024–2026, 9.4% of normal weeks were rated High, against the 5% intended.
- **Regional skill.** Lowest in northern and north-western Tasmania.

## Data sources

- **Chlorophyll-a and SST.** Generated using E.U. Copernicus Marine Service Information.
  - OLCI: [10.48670/moi-00278](https://doi.org/10.48670/moi-00278), [10.48670/moi-00280](https://doi.org/10.48670/moi-00280)
  - OSTIA: [10.48670/moi-00165](https://doi.org/10.48670/moi-00165), [10.48670/moi-00168](https://doi.org/10.48670/moi-00168)
  - Evaluation only: [10.48670/moi-00019](https://doi.org/10.48670/moi-00019), [10.48670/moi-00021](https://doi.org/10.48670/moi-00021)
- **Harvest-area status.** © State of Tasmania (NRE Tas, ShellMAP), non-commercial use. [ShellMAP](https://nre.tas.gov.au/aquaculture/shellmap/growing-and-harvest-areas).
- **Harvest-area locations.** Derived from theLIST, © State of Tasmania.
- **Tasmanian marine farm leases.** the LIST © State of Tasmania, [CC BY 3.0 AU](https://creativecommons.org/licenses/by/3.0/au/). Shapes simplified. Leases show where farming is permitted, including finfish; they are not harvest areas.
- **South Australian aquaculture zones.** Department of Primary Industries and Regions, [CC BY 3.0 AU](http://creativecommons.org/licenses/by/3.0/au/), via [Data SA](https://data.sa.gov.au/data/dataset/aquaculture-zones). Shapes repaired and simplified.
- **Phytoplankton counts (evaluation).** Data was sourced from Australia's Integrated Marine Observing System (IMOS). IMOS is enabled by the National Collaborative Research Infrastructure Strategy (NCRIS). CC BY 4.0.
- **Weather (model testing only).** [Weather data by Open-Meteo.com](https://open-meteo.com/) (ERA5), CC BY 4.0.
- **Basemap and place names.** [OpenFreeMap](https://openfreemap.org); © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors (place names under the ODbL).
- **Software.** [MapLibre GL JS](https://maplibre.org) (BSD-3-Clause), [uPlot](https://github.com/leeoniya/uPlot) (MIT), [Inter](https://rsms.me/inter/) (SIL OFL 1.1).

## Operation

The forecast is updated daily by a scheduled GitHub Actions job and published as static files. There is no server, tracking or cost. If an update fails, the previous forecast remains visible and is marked as not updated. Source code and the decision log are in the project's public GitHub repository.
