"""Tasmanian marine farm lease outlines for the map (design note D020).

Context only: a lease is where farming is permitted, NOT a ShellMAP harvest area (those outlines
wait on theLIST's licence), and it includes finfish leases. So leases are drawn in one neutral
colour and never carry an outlook tier.

Source: theLIST, OpenDataWFS MapServer layer 31 "LIST Marine Leases"; the layer's copyright text
links CC BY 3.0 AU and credits "the LIST (c) State of Tasmania" (checked 2026-11-30). One request,
cached in the git-ignored data/ folder.

Run:  uv run python -m pipeline.fetch.tas_leases
Output: web/data/tas_leases.geojson (published)
"""

import json

import geopandas as gpd

from pipeline.config import RAW_DIR, REPO_ROOT
from pipeline.http import get

QUERY_URL = (
    "https://services.thelist.tas.gov.au/arcgis/rest/services/Public/OpenDataWFS/MapServer/31/query"
)
RAW_PATH = RAW_DIR / "tas_open" / "marine_leases.geojson"
OUT_PATH = REPO_ROOT / "web" / "data" / "tas_leases.geojson"
METRIC_CRS = 28355  # GDA94 / MGA zone 55 (metres)
SIMPLIFY_M = 5
CREDIT = "Marine farm leases: theLIST, © State of Tasmania, CC BY 3.0 AU (shapes simplified)"


def rounded(o):
    """Coordinates to 5 decimals (~1 m), recursively."""
    if isinstance(o, float):
        return round(o, 5)
    if isinstance(o, list):
        return [rounded(v) for v in o]
    return {k: rounded(v) for k, v in o.items()} if isinstance(o, dict) else o


def main() -> None:
    """Fetch once (or reuse the cached copy), simplify and write the published outlines."""
    if not RAW_PATH.exists():
        params = {"where": "1=1", "outFields": "M_LEASE_NO", "outSR": 4326, "f": "geojson"}
        RAW_PATH.parent.mkdir(parents=True, exist_ok=True)
        RAW_PATH.write_bytes(get(QUERY_URL, params=params).content)
    g = gpd.read_file(RAW_PATH)
    g = g[["M_LEASE_NO", "geometry"]].rename(columns={"M_LEASE_NO": "lease"}).to_crs(METRIC_CRS)
    g["geometry"] = g.geometry.simplify(SIMPLIFY_M, preserve_topology=True)
    gj = rounded(json.loads(g.to_crs(4326).to_json(drop_id=True)))
    OUT_PATH.write_text(
        json.dumps({"credit": CREDIT, **gj}, separators=(",", ":"), ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"{len(g)} leases, {OUT_PATH.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
