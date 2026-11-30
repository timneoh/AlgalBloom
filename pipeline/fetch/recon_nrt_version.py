"""Compare the daily OLCI chlorophyll feed between Copernicus versions 202207 and 202611.

Why: the pinned version 202207 retires on 2027-01-12 (13:00 UTC). Our baselines and calibration
come from an older history, which 202207 matches; a feed that reads lower would under-forecast.

For every Tasmanian harvest area and South Australian zone, on the days both versions hold:
  1. is the grid the same, and are the land flags the same?
  2. do the daily medians agree (both with >= MIN_PIXELS valid pixels, as in design note D014)?
  3. is the cloud-free coverage the same?
  4. do the probabilities and tiers agree (the frozen models, one issue date)?

The pass rule below was written before any result was seen. It is a screening rule: a pass on
two weeks is not proof for other seasons, so re-run it before switching.

Nothing is published and the archive is not touched.
Run:  uv run python -m pipeline.fetch.recon_nrt_version
Output: data/raw/copernicus/nrt_version_check/<first>_<last>_<region>.parquet (git-ignored)
"""

from collections.abc import Callable
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

from pipeline.config import RAW_DIR
from pipeline.forecast import archive, area_pixels, inputs, sa, score
from pipeline.forecast.daily import CHL_FETCH_DAYS, hobart_today
from pipeline.model import deploy

OLD, NEW = "202207", "202611"
OUT_DIR = RAW_DIR / "copernicus" / "nrt_version_check"
MIN_PIXELS = 5
# Pass rule (per state)
MAX_MEDIAN_OFFSET = 0.02  # median area-day ratio within 1 +/- this
MAX_SPREAD_LOG10 = 0.05  # p10 and p90 of log10 ratio within +/- this (about 12%)
MAX_COVERAGE_CHANGE = 0.05  # relative change in the number of usable area-days
MIN_TIER_AGREEMENT = 0.95


def fetch(version: str, areas: area_pixels.AreaSet, region: str) -> list[Path]:
    """Download the whole rolling window for every box of a region, one version."""
    end = hobart_today()
    start = end - pd.Timedelta(days=CHL_FETCH_DAYS)
    return [
        inputs._subset(inputs.CHL_DATASET, version, ["CHL", "flags"], box,
                       f"{start:%Y-%m-%d}", f"{end:%Y-%m-%d}", OUT_DIR / version,
                       f"{region}_{box.name}.nc")
        for box in areas.boxes
    ]  # fmt: skip


def stats(paths: list[Path], areas: area_pixels.AreaSet) -> pd.DataFrame:
    """Per-area daily stats, exactly as the daily job computes them."""
    df = pd.concat([area_pixels.extract(p, areas) for p in paths], ignore_index=True)
    return df.sort_values("n_valid").drop_duplicates(["area_id", "date"], keep="last")


def grid_check(old: list[Path], new: list[Path]) -> tuple[bool, bool, np.ndarray]:
    """(same grid?, same land flags?, log10 ratios of every pixel valid in both versions)."""
    same_grid = same_land = True
    ratios = []
    for a, b in zip(old, new, strict=True):
        with xr.open_dataset(a) as x, xr.open_dataset(b) as y:
            if x.CHL.shape[1:] != y.CHL.shape[1:] or not (
                np.allclose(x.latitude, y.latitude, atol=1e-4)
                and np.allclose(x.longitude, y.longitude, atol=1e-4)
            ):
                same_grid = False
                continue
            land = [(d.flags.values == 1).any(axis=0) for d in (x, y)]
            same_land &= bool((land[0] == land[1]).all())
            days = np.intersect1d(x.time.values, y.time.values)
            v, w = x.CHL.sel(time=days).values, y.CHL.sel(time=days).values
            ok = np.isfinite(v) & np.isfinite(w) & (v > 0) & (w > 0)
            ratios.append(np.log10(w[ok] / v[ok]))
    return same_grid, same_land, np.concatenate(ratios) if ratios else np.array([])


def tiers(
    chl: pd.DataFrame, prefix: str, dep: score.Deployment, ids: list[str], issue: pd.Timestamp
) -> pd.DataFrame:
    """Outlook on `issue` when `chl` replaces the archive's values on the compared days."""
    chl = chl.assign(source="check", retrieved_utc="check")
    merged = archive.upsert_chl(archive.load_chl(prefix), chl)
    return score.run(merged, dep, ids, issue)[0].set_index("area_id")[["p", "tier", "stale_chl"]]


def compare(
    region: str, areas: area_pixels.AreaSet, model_path: Path, prefix: str
) -> dict[str, float | bool]:
    """Run every check for one state, print the results and return the pass/fail items."""
    old_files, new_files = fetch(OLD, areas, region), fetch(NEW, areas, region)
    same_grid, same_land, px = grid_check(old_files, new_files)
    a, b = stats(old_files, areas), stats(new_files, areas)
    days = sorted(set(a["date"]) & set(b["date"]))
    a, b = a[a["date"].isin(days)], b[b["date"].isin(days)]
    m = a.merge(b, on=["area_id", "date"], suffixes=("_old", "_new"))
    m["log_ratio"] = np.log10(m["chl_new"] / m["chl_old"])
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    m.to_parquet(OUT_DIR / f"{days[0]:%Y%m%d}_{days[-1]:%Y%m%d}_{region}.parquet", index=False)

    use_old, use_new = m["n_valid_old"] >= MIN_PIXELS, m["n_valid_new"] >= MIN_PIXELS
    both = m[use_old & use_new]
    lr = both["log_ratio"]
    dep = score.Deployment.load(model_path)
    issue = days[-1] + pd.Timedelta(days=2)  # so the score window ends on the last common day
    t_old = tiers(a, prefix, dep, areas.area_ids, issue)
    t_new = tiers(b, prefix, dep, areas.area_ids, issue)
    dp = t_new["p"] - t_old["p"]
    same = t_old["tier"] == t_new["tier"]

    print(f"\n== {region}: {len(days)} common days {days[0]:%d %b} to {days[-1]:%d %b}")
    print(f"same grid {same_grid}; same land flags {same_land}")
    if px.size:
        q = np.round(10 ** np.quantile(px, [0.1, 0.5, 0.9]), 3)
        print(f"pixels valid in both {px.size:,}; ratio new/old p10, median, p90 {q}; "
              f"identical {(np.abs(px) < 1e-4).mean():.1%}")  # fmt: skip
    print(f"usable area-days: old {use_old.sum()}, new {use_new.sum()}, both {len(both)} "
          f"({both.area_id.nunique()} areas, {both.date.nunique()} days)")  # fmt: skip
    print(f"area-day ratio new/old p10, median, p90 {np.round(10 ** lr.quantile([0.1, 0.5, 0.9]).values, 3)}; "  # noqa: E501
          f"identical {(lr.abs() < 1e-4).mean():.1%}")  # fmt: skip
    print(
        "median ratio by day:", (10 ** both.groupby("date").log_ratio.median()).round(3).to_dict()
    )  # noqa: E501
    by_area = 10 ** both.groupby("area_id").log_ratio.median()
    print(f"median ratio by area: min {by_area.min():.3f}, max {by_area.max():.3f}")
    print(f"issue {issue:%d %b}: same tier {same.sum()}/{len(same)}; p change mean {dp.mean():+.4f}, "  # noqa: E501
          f"largest {dp.abs().max():.4f}; stale old {t_old.stale_chl.sum()}, "
          f"new {t_new.stale_chl.sum()}")  # fmt: skip
    print(pd.crosstab(t_old["tier"], t_new["tier"], rownames=["old"], colnames=["new"]).to_string())

    q10, q90 = lr.quantile(0.1), lr.quantile(0.9)
    checks = {
        "same grid": same_grid,
        "median offset": abs(10 ** lr.median() - 1) <= MAX_MEDIAN_OFFSET,
        "spread": max(abs(q10), abs(q90)) <= MAX_SPREAD_LOG10,
        "coverage": abs(use_new.sum() / use_old.sum() - 1) <= MAX_COVERAGE_CHANGE,
        "tiers": same.mean() >= MIN_TIER_AGREEMENT,
    }
    print({k: "pass" if v else "FAIL" for k, v in checks.items()})
    return checks


def main() -> None:
    """Compare both states and print the overall verdict."""
    jobs: list[tuple[str, Callable[[], area_pixels.AreaSet], Path, str]] = [
        ("tas", area_pixels.load, deploy.OUT_PATH, ""),
        ("sa", lambda: sa.load_areas()[0], sa.MODEL_PATH, sa.ARCHIVE_PREFIX),
    ]
    ok = all([all(compare(r, load(), path, prefix).values()) for r, load, path, prefix in jobs])
    print("\nVERDICT:", "PASS (screening)" if ok else "DO NOT SWITCH YET: see FAIL items")


if __name__ == "__main__":
    main()
