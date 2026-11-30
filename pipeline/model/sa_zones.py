"""SA aquaculture-zone outlook: the 2023 go/no-go check (design note D019).

The rule was fixed before any SA result was computed. Publish only if, on 2023 issue dates, the
chosen calibration has a lower Brier score than BOTH seasonal climatology and the constant ACTUAL
2023 rate, and outcome rates order High > Moderate > Low.

The SA calibration is judged on held-out months: for each month of 2023 the calibration and tier
cut-offs are fitted on the other months, without issue dates within 21 days of the held-out month
(14-day score window + 7-day label). The alternative is the Tasmanian v1.0 calibration, unchanged.
This script never reads outcomes from 2024 onwards.

Run:  uv run python -m pipeline.model.sa_zones
Output: models/sa_zones_gonogo.json
"""

import json

import numpy as np
import pandas as pd

from pipeline.config import REPO_ROOT
from pipeline.features import target as T
from pipeline.features.chl_features import build_chl_features
from pipeline.features.sa_zones import OUT_PATH as CHL_PATH
from pipeline.model.calibrate import Calibrator
from pipeline.model.data import week_blocks
from pipeline.model.metrics import brier, pr_auc
from pipeline.model.persistence import OUT_PATH as TAS_V1_PATH
from pipeline.model.persistence import SCORE
from pipeline.model.tiers import TIERS, assign, choose_cutoffs

OUT_PATH = REPO_ROOT / "models" / "sa_zones_gonogo.json"
GAP_DAYS = 21
TRAIN_LAST = pd.Timestamp("2022-12-24")
VAL = (pd.Timestamp("2023-01-01"), pd.Timestamp("2023-12-24"))


def labelled(end: str = "2023-12-31") -> pd.DataFrame:
    """Score and label per zone and issue date, built only from data up to `end`."""
    chl = pd.read_parquet(CHL_PATH)
    chl = chl[chl["date"] <= pd.Timestamp(end)]
    base = T.add_log_chl(T.complete_daily_index(chl))
    tgt = T.add_target(T.add_anomaly(base, T.fixed_baseline(base)))
    feats = build_chl_features(tgt[["area_id", "date", "anomaly", "log_chl", "weight"]])
    df = tgt.merge(feats[["area_id", "date", SCORE]], on=["area_id", "date"])
    return df[df["y"].notna()].reset_index(drop=True)


def climatology(df: pd.DataFrame) -> pd.DataFrame:
    """Add the training-years outcome rate per zone and month (overall rate if unseen)."""
    tr = df[df["date"] <= TRAIN_LAST]
    rate = tr.groupby(["area_id", "month"])["y"].mean().rename("clim").reset_index()
    out = df.merge(rate, on=["area_id", "month"], how="left")
    return out.assign(clim=out["clim"].fillna(tr["y"].mean()))


def with_fallback(score: pd.Series, cal: Calibrator, clim: pd.Series) -> np.ndarray:
    """Calibrated probability, or climatology where there was no clear view."""
    p = cal.predict(score.to_numpy())
    return np.where(np.isfinite(p), p, clim.to_numpy())


def held_out(val: pd.DataFrame) -> pd.DataFrame:
    """Month-by-month held-out probabilities and tiers for the SA calibration."""
    parts = []
    for m, g in val.groupby(val["date"].dt.month):
        first = pd.Timestamp(2023, m, 1) - pd.Timedelta(days=GAP_DAYS)
        last = pd.Timestamp(2023, m, 1) + pd.offsets.MonthEnd(0) + pd.Timedelta(days=GAP_DAYS)
        tr = val[(val["date"] < first) | (val["date"] > last)]
        cal = Calibrator.fit_platt(tr[SCORE].to_numpy(), tr["y"].to_numpy())
        cuts = choose_cutoffs(tr["y"].to_numpy(), with_fallback(tr[SCORE], cal, tr["clim"]))
        p = with_fallback(g[SCORE], cal, g["clim"])
        parts.append(pd.DataFrame({"p": p, "tier": assign(p, cuts)}, index=g.index))
    return pd.concat(parts).loc[val.index]


def tier_rates(y: np.ndarray, tier: np.ndarray) -> dict[str, dict]:
    """Rows and outcome rate per tier."""
    return {
        t: {"n": int((tier == t).sum()), "rate": float(y[tier == t].mean())}
        for t in TIERS
        if (tier == t).any()
    }


def skill_interval(
    y: np.ndarray, p: np.ndarray, ref: np.ndarray, blocks: np.ndarray, n: int = 1000
) -> list[float]:
    """95% interval of (reference Brier - outlook Brier), resampling whole weeks."""
    rng = np.random.default_rng(0)
    weeks = np.unique(blocks)
    gain = pd.Series((ref - y) ** 2 - (p - y) ** 2)
    d = gain.groupby(np.asarray(blocks)).agg(["sum", "size"]).loc[weeks]
    draws = rng.integers(0, len(weeks), (n, len(weeks)))
    vals = d["sum"].to_numpy()[draws].sum(1) / d["size"].to_numpy()[draws].sum(1)
    return [float(x) for x in np.percentile(vals, [2.5, 97.5])]


def main() -> None:
    """Run the pre-registered check and save it."""
    df = climatology(labelled())
    val = df[df["date"].between(*VAL)].reset_index(drop=True)
    y, blocks = val["y"].to_numpy(), week_blocks(val["date"])
    tas = json.loads(TAS_V1_PATH.read_text())
    sa = held_out(val)
    p_tas = with_fallback(val[SCORE], Calibrator(**tas["calibrator"]), val["clim"])
    cand = {
        "sa_2023_held_out": (sa["p"].to_numpy(), sa["tier"].to_numpy()),
        "tas_v1_unchanged": (p_tas, assign(p_tas, tas["tier_cutoffs"])),
    }
    refs = {"climatology": val["clim"].to_numpy(), "actual_2023_rate": np.full(len(y), y.mean())}
    res: dict = {
        "zones": int(val["area_id"].nunique()),
        "rows": len(val),
        "rate_2023": float(y.mean()),
        "rate_train": float(df.loc[df["date"] <= TRAIN_LAST, "y"].mean()),
        "references": {k: {"brier": brier(y, r)} for k, r in refs.items()},
        "candidates": {},
    }
    for name, (p, tier) in cand.items():
        res["candidates"][name] = {
            "brier": brier(y, p),
            "pr_auc": pr_auc(y, p),
            "tiers": tier_rates(y, tier),
            "brier_gain_95ci": {k: skill_interval(y, p, r, blocks) for k, r in refs.items()},
        }
    best = min(res["candidates"], key=lambda k: res["candidates"][k]["brier"])
    c = res["candidates"][best]
    rates = [c["tiers"].get(t, {}).get("rate", np.nan) for t in ("High", "Moderate", "Low")]
    res["chosen"] = best
    res["beats_references"] = {k: c["brier"] < v["brier"] for k, v in res["references"].items()}
    res["tiers_ordered"] = bool(rates[0] > rates[1] > rates[2])
    res["go"] = bool(all(res["beats_references"].values()) and res["tiers_ordered"])
    OUT_PATH.write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
