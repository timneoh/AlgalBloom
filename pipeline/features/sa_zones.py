"""South Australian prediction areas: PIRSA aquaculture zones (design note D019).

These are NOT SASQAP harvest areas: PIRSA's harvest-area boundaries are not available yet, so the
openly licensed aquaculture zones stand in (Aquaculture Zones, data.sa.gov.au; the licence file
inside the download says CC BY 3.0 AU). The zip is downloaded by hand in a browser, because the
file host's robots.txt asks automated clients to stay away.

Same extraction rule as Tasmania: OLCI 300 m pixels inside each polygon plus a 2 km buffer.

Run:  uv run python -m pipeline.features.sa_zones
Output: data/interim/chl_sa_zones_v202211.parquet
"""

import glob
import io
import re
import zipfile
from pathlib import Path

import geopandas as gpd
import pandas as pd

from pipeline.config import DATA_DIR, RAW_DIR
from pipeline.features.chl import HISTORY_DIR, extract_file

ZIP_PATH = RAW_DIR / "AquacultureZones_geojson.zip"
OUT_PATH = DATA_DIR / "interim" / "chl_sa_zones_v202211.parquet"
METRIC_CRS = 28353  # GDA94 / MGA zone 53 (metres)
BUFFER_KM = 2.0


def slug(text: str) -> str:
    """'Boston Bay aquaculture zone' -> 'boston_bay_aquaculture_zone'."""
    return re.sub(r"[^a-z0-9]+", "_", str(text).lower()).strip("_")


def load_zones(path: Path = ZIP_PATH) -> gpd.GeoDataFrame:
    """Active farming zones (no exclusion zones), one row per zone and sector, in EPSG:4326."""
    with zipfile.ZipFile(path) as z:
        name = next(n for n in z.namelist() if n.endswith("GDA2020.geojson"))
        g = gpd.read_file(io.BytesIO(z.read(name))).to_crs(4326)
    g = g[g["zone_type"] == "Aquaculture Zone"]
    g = g[~g["notes"].fillna("").str.contains("not currently active")].copy()
    g["geometry"] = g.geometry.make_valid()
    for c in ("zone_name", "sector_name", "class_permitted", "policy"):
        g[c] = g[c].fillna("").str.strip()
    g["area_id"] = [
        f"sa:{slug(z)}:{slug(s) or 'all'}" for z, s in zip(g.zone_name, g.sector_name, strict=True)
    ]
    if g["area_id"].duplicated().any():
        raise ValueError(f"duplicate zones: {g.area_id[g.area_id.duplicated()].tolist()}")
    cols = ["area_id", "zone_name", "sector_name", "class_permitted", "policy", "geometry"]
    return g[cols].sort_values("area_id").reset_index(drop=True)


def buffered(zones: gpd.GeoDataFrame, km: float = BUFFER_KM) -> gpd.GeoDataFrame:
    """The zones grown by `km` kilometres."""
    out = zones.copy()
    out["geometry"] = zones.to_crs(METRIC_CRS).buffer(km * 1000).to_crs(4326)
    return out


def main() -> None:
    """Extract per-zone daily chlorophyll for every zone inside a downloaded SA box."""
    zones = load_zones()
    areas = buffered(zones)
    parts = []
    for f in sorted(glob.glob(str(HISTORY_DIR / "sa_*.nc"))):
        if "kai_station" not in f:  # a small station box, not a farming area
            parts.append(extract_file(Path(f), areas))
    df = pd.concat(parts, ignore_index=True)
    # A zone can sit in two overlapping boxes: keep the copy with more valid pixels.
    df = df.sort_values("n_valid").drop_duplicates(["area_id", "date"], keep="last")
    df = df.sort_values(["area_id", "date"]).reset_index(drop=True)
    df.to_parquet(OUT_PATH, index=False)
    print(f"{len(zones)} active zones; {df.area_id.nunique()} covered; {len(df):,} rows")
    print("not covered:", sorted(set(zones.area_id) - set(df.area_id)))


if __name__ == "__main__":
    main()
