"""SA aquaculture-zone outlook: freeze the model, then score 2024+ once (design note D019).

  --freeze  fits the calibration and tier cut-offs on 2023 and writes models/forecast_sa_zones.json
            in the same layout as the Tasmanian deployment file (plus the label thresholds)
  --test    scores 2024 onwards ONCE with the frozen file; refuses to run a second time

Baselines, as for Tasmania: seasonal climatology and the Copernicus BGC model hindcast (a "perfect
forecast", Platt-calibrated on 2023). The constant 2016-2022 rate is added as a floor. The test
is not fully untouched: three SA station circles were examined in Phase 3 (D012).

Run:  uv run python -m pipeline.model.sa_zones_test --freeze   (commit)   then   --test
Output: models/forecast_sa_zones.json, models/sa_zones_evaluation.json
"""

import argparse
import json
import subprocess
from datetime import UTC, datetime

import numpy as np
import pandas as pd
import xarray as xr

from pipeline.config import REPO_ROOT
from pipeline.features import bgc
from pipeline.features import target as T
from pipeline.features.chl import HISTORY_DIR
from pipeline.features.sa_zones import OUT_PATH as CHL_PATH
from pipeline.features.sa_zones import load_zones
from pipeline.model.calibrate import Calibrator
from pipeline.model.data import week_blocks
from pipeline.model.metrics import reliability, score_table
from pipeline.model.persistence import SCORE
from pipeline.model.sa_zones import TRAIN_LAST, VAL, climatology, labelled, with_fallback
from pipeline.model.tiers import assign, choose_cutoffs, tier_report

MODEL_PATH = REPO_ROOT / "models" / "forecast_sa_zones.json"
EVAL_PATH = REPO_ROOT / "models" / "sa_zones_evaluation.json"
TEST_START = pd.Timestamp("2024-01-01")
MODEL_VERSION = "persistence-sa-1.0"
REGION_BOXES = ("west_coast_bays", "lower_eyre", "spencer_gulf", "gsv_yorke_ki", "coorong")


def commit_id() -> str:
    """The current git commit."""
    r = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=REPO_ROOT)
    return r.stdout.strip()


def freeze() -> None:
    """Fit on 2023 only and write the deployment file. Uses no data after 2023."""
    df = climatology(labelled())
    val = df[df["date"].between(*VAL)]
    cal = Calibrator.fit_platt(val[SCORE].to_numpy(), val["y"].to_numpy())
    p = with_fallback(val[SCORE], cal, val["clim"])
    cuts = choose_cutoffs(val["y"].to_numpy(), p)
    chl = pd.read_parquet(CHL_PATH)
    chl = chl[chl["date"] <= T.TRAIN_END]
    base = T.fixed_baseline(T.add_log_chl(T.complete_daily_index(chl)))
    tr = df[df["date"] <= TRAIN_LAST]
    clim = tr.groupby(["area_id", "month"])["y"].mean().rename("clim_rate").reset_index()
    thr = df[["area_id", "month", "threshold"]].dropna().drop_duplicates(["area_id", "month"])
    out = {
        "model_version": MODEL_VERSION,
        "method": "calibrated chlorophyll persistence, SA aquaculture zones (D019)",
        "frozen_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "score": SCORE,
        "fit_window": [str(VAL[0].date()), str(VAL[1].date())],
        "min_valid_pixels": T.MIN_VALID_PIXELS,
        "calibrator": {"x": [round(v, 6) for v in cal.x], "y": [round(v, 6) for v in cal.y]},
        "tier_cutoffs": {k: round(v, 6) for k, v in cuts.items()},
        "train_rate": float(tr["y"].mean()),
        "baseline": base.dropna().round(6).to_dict("records"),
        "climatology_fallback": clim.round(6).to_dict("records"),
        "thresholds": thr.round(6).to_dict("records"),
    }
    MODEL_PATH.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print("frozen:", out["tier_cutoffs"], len(out["baseline"]), "baselines")


def zone_regions() -> dict[str, str]:
    """Each zone's sub-region: the download box that contains its centre."""
    pts = load_zones().set_index("area_id").representative_point()
    out: dict[str, str] = {}
    for name in REGION_BOXES:
        with xr.open_dataset(HISTORY_DIR / f"sa_{name}_2025.nc") as d:
            lat, lon = d.latitude.values, d.longitude.values
        for a, pt in pts.items():
            if lat.min() <= pt.y <= lat.max() and lon.min() <= pt.x <= lon.max():
                out.setdefault(a, name)
    return out


def test() -> None:
    """The one-time 2024+ evaluation."""
    if EVAL_PATH.exists():
        raise SystemExit("already scored once; the test set is not re-used (D019)")
    m = json.loads(MODEL_PATH.read_text(encoding="utf-8"))
    cal = Calibrator(**m["calibrator"])
    df = climatology(labelled(end="2099-12-31"))
    zones = load_zones()
    zones = zones[zones["area_id"].isin(df["area_id"])]
    b = bgc.build(zones, "sa_zones")[["area_id", "date", "bgc_fwd_anom"]]
    df = df.merge(b, on=["area_id", "date"], how="left")
    val, te = df[df["date"].between(*VAL)], df[df["date"] >= TEST_START].copy()
    bgc_cal = Calibrator.fit_platt(val["bgc_fwd_anom"].to_numpy(), val["y"].to_numpy())
    te["persistence"] = with_fallback(te[SCORE], cal, te["clim"])
    te["bgc"] = bgc_cal.predict(te["bgc_fwd_anom"].to_numpy())
    te["constant_rate"] = m["train_rate"]
    te["region"] = te["area_id"].map(zone_regions())
    te["year"] = te["date"].dt.year
    te["tier"] = assign(te["persistence"].to_numpy(), m["tier_cutoffs"])
    common = te[te["bgc"].notna()]

    def table(g: pd.DataFrame, cols=("persistence", "clim", "bgc", "constant_rate")) -> dict:
        y = g["y"].to_numpy()
        s = score_table(y, {c: g[c].to_numpy() for c in cols}, week_blocks(g["date"]))
        return {"rate": float(y.mean()), "n": len(g), "methods": s.to_dict("index")}

    y = te["y"].to_numpy()
    res = {
        "run_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "code_commit": commit_id(),
        "model_version": m["model_version"],
        "zones": int(te["area_id"].nunique()),
        "bgc_zones": int(common["area_id"].nunique()),
        "common_period": [str(common["date"].min().date()), str(common["date"].max().date())],
        "overall": table(common),
        "by_year": {int(k): table(g) for k, g in common.groupby("year")},
        "by_region": {k: table(g) for k, g in common.groupby("region")},
        "all_rows": table(te, ("persistence", "clim", "constant_rate")),
        "tiers": tier_report(y, te["persistence"].to_numpy(), m["tier_cutoffs"]).to_dict("index"),
        "tiers_by_year": {
            int(k): g.groupby("tier")["y"].agg(["size", "mean"]).to_dict("index")
            for k, g in te.groupby("year")
        },
        "reliability": reliability(y, te["persistence"].to_numpy()).to_dict("list"),
    }
    EVAL_PATH.write_text(json.dumps(res, indent=1, default=float), encoding="utf-8")
    show(res)


def show(res: dict) -> None:
    """Print a compact summary."""
    parts = [("overall", res["overall"]), ("all rows", res["all_rows"])]
    parts += [(str(k), v) for k, v in {**res["by_year"], **res["by_region"]}.items()]
    for name, t in parts:
        ms = {
            k: f"AP {v['pr_auc']:.3f} [{v['pr_auc_lo']:.2f},{v['pr_auc_hi']:.2f}] "
            f"B {v['brier']:.4f} [{v['brier_lo']:.3f},{v['brier_hi']:.3f}]"
            for k, v in t["methods"].items()
        }
        print(f"{name}: n {t['n']} rate {t['rate']:.3f}", json.dumps(ms, indent=1))
    print(pd.DataFrame(res["tiers"]).T.round(3).to_string())
    print(json.dumps(res["tiers_by_year"], default=lambda v: round(float(v), 3)))
    r = res["reliability"]
    print("reliability", np.round(r["p_mean"], 3).tolist(), np.round(r["y_rate"], 3).tolist())


def main() -> None:
    """Freeze or test."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--freeze", action="store_true")
    ap.add_argument("--test", action="store_true")
    args = ap.parse_args()
    if args.freeze:
        freeze()
    if args.test:
        test()


if __name__ == "__main__":
    main()
