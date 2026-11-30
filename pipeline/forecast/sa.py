"""South Australian aquaculture-zone outlook for the daily job (design note D019).

Same score as Tasmania, with SA's own baselines, calibration and tier cut-offs
(models/forecast_sa_zones.json, frozen on 2023). Kept apart from the Tasmanian job on purpose:
its own archive files, and any failure here is only reported as a problem.

Areas are PIRSA aquaculture zones (CC BY 3.0 AU), NOT SASQAP harvest areas. Because the licence
allows it, the pixel lists and simplified outlines are committed.

Build the committed files locally (needs the zones zip and the OLCI history):
    uv run python -m pipeline.forecast.sa --export
Output: models/sa_zone_pixels.json, web/data/sa_zones.geojson, archive/sa_*.csv (seed)
"""

import argparse
import json
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

from pipeline.config import REPO_ROOT
from pipeline.forecast import archive, area_pixels, inputs, score
from pipeline.publish import site

MODEL_PATH = REPO_ROOT / "models" / "forecast_sa_zones.json"
PIXELS_PATH = REPO_ROOT / "models" / "sa_zone_pixels.json"
OUTLINES_PATH = REPO_ROOT / "web" / "data" / "sa_zones.geojson"
ARCHIVE_PREFIX = "sa_"
SIMPLIFY_M = 30
REGION_LABELS = {
    "west_coast_bays": "West Coast",
    "lower_eyre": "Lower Eyre Peninsula",
    "spencer_gulf": "Spencer Gulf",
    "gsv_yorke_ki": "Yorke Peninsula and Kangaroo Island",
}
CREDIT = {
    "text": "South Australian aquaculture zones: Department of Primary Industries and Regions, "
    "CC BY 3.0 AU (shapes repaired and simplified)",
    "url": "https://data.sa.gov.au/data/dataset/aquaculture-zones",
}
# SASQAP harvesting statuses (PIRSA blocks scripts; URL from the Phase 0 search).
SASQAP_URL = (
    "https://pir.sa.gov.au/fishing-and-aquaculture/seafood-quality-and-safety/"
    "shellfish-sasqap/harvesting-statuses"
)


def load_areas() -> tuple[area_pixels.AreaSet, dict[str, str]]:
    """The committed zones, and what may be farmed in each (empty if the source doesn't say)."""
    d = json.loads(PIXELS_PATH.read_text(encoding="utf-8"))
    return area_pixels.from_dict(d), {a["area_id"]: a["class_permitted"] for a in d["areas"]}


def thresholds() -> pd.DataFrame:
    """Label thresholds (zone x month) for verification."""
    return pd.DataFrame(json.loads(MODEL_PATH.read_text(encoding="utf-8"))["thresholds"])


def features(
    today: pd.DataFrame,
    areas: area_pixels.AreaSet,
    classes: dict[str, str],
    issue: pd.Timestamp,
    dep: score.Deployment,
    sst: pd.Series | None,
) -> list[dict]:
    """GeoJSON point features, in the same layout as the Tasmanian ones."""
    gj = site.areas_geojson(today, areas.meta, issue, dep.model_version, sst)
    for f in gj["features"]:
        p = f["properties"]
        p.update(
            region="sa",
            class_permitted=classes.get(p["area_id"]) or None,
            tier_cutoffs=dep.cutoffs,
            official={"status": None, "since": None, "snapshot_date": None, "url": SASQAP_URL},
            geometry_note="PIRSA aquaculture zone, not a SASQAP harvest area.",
        )
    return gj["features"]


def run(
    issue: pd.Timestamp,
    now: datetime,
    out: Path,
    work: Path,
    max_age_days: int,
    stats,
    sst: pd.Series | None,
    history_days: int,
) -> dict:
    """Score every zone, write its time series, and return what the site and archive need.

    `stats` is the daily job's download-and-extract function.
    """
    dep = score.Deployment.load(MODEL_PATH)
    areas, classes = load_areas()
    new, latest = stats(issue, work, areas)
    age = (issue - latest).days
    if age > max_age_days:
        raise inputs.InputError(f"newest SA chlorophyll is {age} days old ({latest.date()})")
    new = new.assign(
        source=f"nrt_{inputs.CHL_VERSION}", retrieved_utc=now.isoformat(timespec="seconds")
    )
    chl = archive.upsert_chl(archive.load_chl(ARCHIVE_PREFIX), new)
    today, history = score.run(chl, dep, areas.area_ids, issue, history_days)
    fc = today.assign(
        issue_date=issue.strftime("%Y-%m-%d"),
        model_version=dep.model_version,
        score=today[score.SCORE],
        data_latest_date=latest.strftime("%Y-%m-%d"),
        run_utc=now.isoformat(timespec="seconds"),
    )
    issued = archive.upsert_forecasts(archive.load_forecasts(ARCHIVE_PREFIX), fc)
    for a in areas.area_ids:
        site.write_json(
            out / "timeseries" / site.ts_filename(a), site.timeseries(history, issued, a)
        )
    tiers = today["tier"].value_counts().to_dict()
    return {
        "features": features(today, areas, classes, issue, dep, sst),
        "chl": chl,
        "issued": issued,
        "dep": dep,
        "meta": areas.meta,
        "latest": latest,
        "thresholds": thresholds(),
        "status": {
            "model_version": dep.model_version,
            "tier_cutoffs": dep.cutoffs,
            "chl_latest_date": latest,
            "chl_age_days": age,
            "tier_counts": {t: int(tiers.get(t, 0)) for t in ("Low", "Moderate", "High")},
            "stale_chl_areas": int(today["stale_chl"].sum()),
        },
    }


def export() -> None:
    """Write the pixel lists, the simplified outlines and the archive seed (local, one-off)."""
    from pipeline.features import sa_zones
    from pipeline.features.chl import HISTORY_DIR, pixel_mask
    from pipeline.fetch.history_olci_300m import SA_BOXES
    from pipeline.model.sa_zones_test import zone_regions

    chl = pd.read_parquet(sa_zones.OUT_PATH)
    zones = sa_zones.load_zones()
    zones = zones[zones["area_id"].isin(chl["area_id"])].reset_index(drop=True)
    buf = sa_zones.buffered(zones).set_index("area_id").geometry
    pts = zones.set_index("area_id").to_crs(sa_zones.METRIC_CRS).representative_point()
    pts = pts.to_crs(4326)
    region = zone_regions()
    used = [b for b in SA_BOXES if any(b.name == f"sa_{r}" for r in REGION_LABELS)]
    areas, trained = [], chl.groupby("area_id")["n_pixels"].first()
    for z in zones.itertuples():
        with xr.open_dataset(HISTORY_DIR / f"sa_{region[z.area_id]}_2025.nc") as d:
            lat, lon = d.latitude.values, d.longitude.values
        iy, ix = np.nonzero(pixel_mask(lat, lon, buf[z.area_id]))
        if len(iy) != trained[z.area_id]:
            raise ValueError(f"{z.area_id}: {len(iy)} pixels, trained on {trained[z.area_id]}")
        ky, kx = area_pixels.lat_index(lat[iy]), area_pixels.lon_index(lon[ix])
        name = z.zone_name.replace(" aquaculture zone", "")
        label = REGION_LABELS[region[z.area_id]]
        areas.append(
            {
                "area_id": z.area_id,
                "harvest_area": name,
                "growing_area": f"{z.sector_name}, {label}" if z.sector_name else label,
                "match_key": z.area_id,
                "lon": round(pts[z.area_id].x, 4),
                "lat": round(pts[z.area_id].y, 4),
                "class_permitted": z.class_permitted,
                "ky0": int(ky.min()),
                "kx0": int(kx.min()),
                "dy": (ky - ky.min()).tolist(),
                "dx": (kx - kx.min()).tolist(),
            }
        )
    d = {"credit": CREDIT, "boxes": [b.__dict__ for b in used], "areas": areas}
    PIXELS_PATH.write_text(json.dumps(d, separators=(",", ":")), encoding="utf-8")

    g = zones[["area_id", "geometry"]].to_crs(sa_zones.METRIC_CRS)
    g["geometry"] = g.geometry.simplify(SIMPLIFY_M, preserve_topology=True)
    gj = json.loads(g.to_crs(4326).to_json(drop_id=True))
    gj = {"credit": CREDIT, **_rounded(gj)}
    OUTLINES_PATH.write_text(json.dumps(gj, separators=(",", ":")), encoding="utf-8")

    seed = chl[chl["date"] > chl["date"].max() - pd.Timedelta(days=archive.SEED_DAYS)]
    seed = seed.assign(source="my_202211", retrieved_utc="2026-11-17")
    if not archive.chl_path(ARCHIVE_PREFIX).exists():
        archive.save(
            archive.upsert_chl(archive.load_chl(ARCHIVE_PREFIX), seed),
            archive.load_forecasts(ARCHIVE_PREFIX),
            ARCHIVE_PREFIX,
        )
    for p in (PIXELS_PATH, OUTLINES_PATH, archive.chl_path(ARCHIVE_PREFIX)):
        print(p.relative_to(REPO_ROOT), f"{p.stat().st_size / 1024:.0f} KB")
    print(len(areas), "zones;", len(used), "boxes")


def _rounded(o):
    """Coordinates to 5 decimals (~1 m), recursively."""
    if isinstance(o, float):
        return round(o, 5)
    if isinstance(o, list):
        return [_rounded(v) for v in o]
    if isinstance(o, dict):
        return {k: _rounded(v) for k, v in o.items()}
    return o


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--export", action="store_true")
    if ap.parse_args().export:
        export()
