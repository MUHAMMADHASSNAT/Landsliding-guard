"""Regional landslide susceptibility: Logistic Regression vs Random Forest vs XGBoost.

Data: data/interim/regional_inventory.gpkg (prepare_inventories.py) and the 30 m
feature rasters in data/features/region (build_features.py region).

Design (see MODEL_CARD.md):
  * positives  : up to 5 random pixels inside each mapped landslide polygon
  * negatives  : random pixels inside the area each inventory actually mapped
                 (convex hull + 500 m), at least 200 m from ANY known landslide,
                 3 negatives per positive
  * validation : spatial block cross-validation (5 km and 15 km blocks,
                 StratifiedGroupKFold, 5 folds) - neighbouring pixels never sit on
                 both sides of a split
  * triggers   : Kashmir 2005 (earthquake) and Kaghan (trigger not recorded) are
                 reported separately, plus transfer between them. No dated
                 rainfall-triggered inventory exists for this region, so there is
                 no rainfall-trigger result and we do not pretend otherwise.
  * features   : terrain + distance to DEM-derived stream / mapped active fault +
                 SoilGrids topsoil clay and sand (%). Land cover (WorldCover 2021)
                 is left out of the main model because 2005 landslide scars still
                 show as bare ground in 2021 (label leakage); it is tested only as
                 a flagged sensitivity run. Distance to road is left out because
                 every road segment has distance ~0 in the app.
  * Murree     : the model is NOT validated on Murree (0 human-verified sites so far).

Outputs: results/susceptibility_cv.csv, susceptibility_transfer.csv,
results/calibration_oof.csv, results/shap_importance.csv, results/figures/*.png,
models/xgb_susceptibility.json, data/features/murree/susceptibility.tif,
results/model_status.json
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
import xgboost as xgb
from rasterio.features import rasterize
from scipy import ndimage
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, f1_score, precision_score, recall_score, roc_auc_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lsg.config import FEATURES, INTERIM, MODELS, RESULTS  # noqa: E402

SEED = 42
FEATS = ["slope", "northness", "eastness", "profile_curv", "plan_curv", "relief", "twi", "elevation",
         "dist_stream", "dist_fault", "clay", "sand"]
LOG_FEATS = {"dist_stream", "dist_fault"}
# "terrain" variant: drops elevation and distance-to-fault, which mostly encode WHERE the 2005
# earthquake rupture and its valleys are, not slope physics that would transfer to rain-triggered
# failures around Murree. Chosen for deployment on that a-priori argument (no Murree data to compare).
VARIANTS = {"full": FEATS, "terrain": [f for f in FEATS if f not in ("elevation", "dist_fault")]}
ALL_FEATS = list(FEATS)
SUFFIX = ""
LC_CLASSES = [10, 20, 30, 40, 50, 60]  # tree, shrub, grass, crop, built, bare (sensitivity run only)
PX_PER_POLY, NEG_RATIO, NEG_BUFFER_M, HULL_BUFFER_M = 5, 3, 200, 500
BLOCKS_KM = [5, 15]
GROUPS = {"eq_kashmir2005": "earthquake", "kaghan_not_recorded": "not_recorded"}
FIG = RESULTS / "figures"


def read_stack(folder: Path, names: list[str]) -> tuple[dict[str, np.ndarray], dict]:
    out, meta = {}, None
    for n in names:
        with rasterio.open(folder / f"{n}.tif") as src:
            a = src.read(1).astype("float32")
            if src.nodata is not None and not np.isnan(src.nodata):
                a[a == src.nodata] = np.nan
            out[n] = a
            meta = meta or src.profile
    return out, meta


def design(stack: dict[str, np.ndarray], idx: np.ndarray, with_lc: bool) -> pd.DataFrame:
    d = {}
    for n in FEATS:
        v = stack[n].ravel()[idx]
        d[n] = np.log1p(np.maximum(v, 0)) if n in LOG_FEATS else v
    if with_lc:
        lc = stack["landcover"].ravel()[idx]
        for c in LC_CLASSES:
            d[f"lc_{c}"] = (lc == c).astype("float32")
    return pd.DataFrame(d)


def sample(inv: gpd.GeoDataFrame, stack: dict, meta: dict, rng) -> pd.DataFrame:
    H, W = meta["height"], meta["width"]
    tr = meta["transform"]
    poly_id = rasterize(((g, i + 1) for i, g in enumerate(inv.geometry)), out_shape=(H, W), transform=tr,
                        fill=0, dtype="int32", all_touched=True)
    near = ndimage.distance_transform_edt(poly_id == 0) * abs(tr.a) < NEG_BUFFER_M
    valid = np.all([np.isfinite(stack[n]) for n in ALL_FEATS], axis=0)  # same sample for every variant
    rows = []
    for grp, trig in GROUPS.items():
        sel = inv.index[inv["trigger"] == trig].to_numpy()
        flat = poly_id.ravel()
        pix = np.flatnonzero(np.isin(flat, sel + 1) & valid.ravel())
        df = pd.DataFrame({"pix": pix, "pid": flat[pix]}).sample(frac=1, random_state=SEED)
        pos = df.groupby("pid").head(PX_PER_POLY)["pix"].to_numpy()
        hull = inv.loc[sel].geometry.union_all().convex_hull.buffer(HULL_BUFFER_M)
        mapped = rasterize([(hull, 1)], out_shape=(H, W), transform=tr, fill=0, dtype="uint8").astype(bool)
        cand = np.flatnonzero(mapped.ravel() & ~near.ravel() & valid.ravel())
        neg = rng.choice(cand, size=min(len(cand), NEG_RATIO * len(pos)), replace=False)
        print(f"  {grp}: polygons {len(sel)}, positive px {len(pos)}, negative px {len(neg)} "
              f"(from {len(cand)} candidates)", flush=True)
        rows.append(pd.DataFrame({"pix": np.concatenate([pos, neg]),
                                  "y": np.r_[np.ones(len(pos)), np.zeros(len(neg))].astype(int), "group": grp}))
    s = pd.concat(rows, ignore_index=True)
    r, c = np.divmod(s["pix"].to_numpy(), W)
    s["x"] = tr.c + (c + 0.5) * tr.a
    s["y_m"] = tr.f + (r + 0.5) * tr.e
    return s


MODEL_NAMES = ["logistic_regression", "random_forest", "xgboost"]


def models(pos_weight: float) -> dict:
    return {k: v for k, v in _models(pos_weight).items() if k in MODEL_NAMES or k == "xgboost"}


def _models(pos_weight: float) -> dict:
    return {
        "logistic_regression": make_pipeline(StandardScaler(), LogisticRegression(max_iter=3000, class_weight="balanced")),
        "random_forest": RandomForestClassifier(n_estimators=300, min_samples_leaf=5, n_jobs=-1,
                                                class_weight="balanced", random_state=SEED),
        "xgboost": xgb.XGBClassifier(n_estimators=400, max_depth=6, learning_rate=0.05, subsample=0.8,
                                     colsample_bytree=0.8, tree_method="hist", scale_pos_weight=pos_weight,
                                     n_jobs=4, random_state=SEED, eval_metric="logloss"),
    }


def metrics(y, p) -> dict:
    yhat = (p >= 0.5).astype(int)
    return {"roc_auc": roc_auc_score(y, p), "pr_auc": average_precision_score(y, p), "f1": f1_score(y, yhat),
            "precision": precision_score(y, yhat, zero_division=0), "recall": recall_score(y, yhat),
            "brier": brier_score_loss(y, p), "prevalence": float(np.mean(y))}


def cv(X: pd.DataFrame, y: np.ndarray, blocks: np.ndarray, name: str, oof_store: list | None) -> list[dict]:
    out = []
    sgk = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=SEED)
    pw = (y == 0).sum() / max(1, (y == 1).sum())
    for mname in models(pw):
        oof = np.full(len(y), np.nan)
        for k, (tr, te) in enumerate(sgk.split(X, y, blocks)):
            m = models(pw)[mname]
            m.fit(X.iloc[tr], y[tr])
            p = m.predict_proba(X.iloc[te])[:, 1]
            oof[te] = p
            out.append({"experiment": name, "model": mname, "fold": k, **metrics(y[te], p)})
        if oof_store is not None:
            oof_store.append(pd.DataFrame({"experiment": name, "model": mname, "y": y, "p": oof}))
        f = pd.DataFrame([r for r in out if r["model"] == mname])
        print(f"    {name:38s} {mname:20s} ROC-AUC {f.roc_auc.mean():.3f}±{f.roc_auc.std():.3f} "
              f"PR-AUC {f.pr_auc.mean():.3f} F1 {f.f1.mean():.3f}", flush=True)
    return out


def calibration_table(oof: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for (e, m), g in oof.groupby(["experiment", "model"]):
        g = g.dropna()
        bins = np.clip((g.p * 10).astype(int), 0, 9)
        for b, gg in g.groupby(bins):
            rows.append({"experiment": e, "model": m, "bin": f"{b / 10:.1f}-{(b + 1) / 10:.1f}", "n": len(gg),
                         "mean_pred": gg.p.mean(), "observed_rate": gg.y.mean()})
    return pd.DataFrame(rows)


def plots(cv_df: pd.DataFrame, cal: pd.DataFrame, shap_imp: pd.DataFrame) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    FIG.mkdir(parents=True, exist_ok=True)
    s = cv_df[cv_df.experiment.str.contains("block5km") & ~cv_df.experiment.str.contains("landcover")]
    piv = s.groupby(["experiment", "model"]).roc_auc.mean().unstack()
    ax = piv.plot.bar(figsize=(8, 4), ylim=(0.5, 1.0), rot=0)
    ax.set_ylabel("ROC-AUC (spatial block CV, 5 km)")
    ax.set_title("Regional susceptibility models (not validated for Murree)")
    plt.tight_layout(); plt.savefig(FIG / f"susceptibility_cv_rocauc{SUFFIX}.png", dpi=150); plt.close()
    c = cal[(cal.model == "xgboost") & cal.experiment.str.contains("block5km") & ~cal.experiment.str.contains("landcover")]
    fig, ax = plt.subplots(figsize=(5, 5))
    for e, g in c.groupby("experiment"):
        ax.plot(g.mean_pred, g.observed_rate, "o-", label=e.replace("|block5km", ""))
    ax.plot([0, 1], [0, 1], "k--", lw=1)
    ax.set_xlabel("mean predicted score"); ax.set_ylabel("observed landslide fraction (sample)")
    ax.set_title("Calibration, XGBoost, out-of-fold"); ax.legend(fontsize=7)
    plt.tight_layout(); plt.savefig(FIG / f"susceptibility_calibration{SUFFIX}.png", dpi=150); plt.close()
    fig, ax = plt.subplots(figsize=(6, 4))
    shap_imp.sort_values("mean_abs_shap").plot.barh(x="feature", y="mean_abs_shap", ax=ax, legend=False)
    ax.set_xlabel("mean |SHAP| (log-odds)"); ax.set_title("XGBoost feature importance (TreeSHAP)")
    plt.tight_layout(); plt.savefig(FIG / f"susceptibility_shap{SUFFIX}.png", dpi=150); plt.close()


def predict_murree(model: xgb.XGBClassifier) -> dict | None:
    folder = FEATURES / "murree"
    missing = [n for n in FEATS if not (folder / f"{n}.tif").exists()]
    if missing:
        print("  murree features missing:", missing, "- susceptibility.tif not written")
        return None
    stack, meta = read_stack(folder, FEATS)
    valid = np.all([np.isfinite(stack[n]) for n in FEATS], axis=0)
    idx = np.flatnonzero(valid.ravel())
    out = np.full(valid.size, np.nan, dtype="float32")
    for i in range(0, len(idx), 500_000):
        part = idx[i:i + 500_000]
        out[part] = model.predict_proba(design(stack, part, False))[:, 1]
    out = out.reshape(valid.shape)
    with rasterio.open(folder / f"susceptibility{SUFFIX}.tif", "w", **{**meta, "dtype": "float32", "nodata": np.nan,
                                                               "compress": "deflate", "predictor": 3}) as dst:
        dst.write(out, 1)
    q = np.nanpercentile(out, [10, 50, 90])
    print(f"  murree susceptibility written: p10 {q[0]:.3f} median {q[1]:.3f} p90 {q[2]:.3f}")
    return {"p10": float(q[0]), "median": float(q[1]), "p90": float(q[2])}


def write_status(variant: str, deploy: bool) -> None:
    """model_status{SUFFIX}.json from the saved CV / SHAP / raster outputs; --deploy makes it the app's model."""
    import shutil
    summ = pd.read_csv(RESULTS / f"susceptibility_cv{SUFFIX}.csv")
    shap_imp = pd.read_csv(RESULTS / f"shap_importance{SUFFIX}.csv")
    with rasterio.open(FEATURES / "murree" / f"susceptibility{SUFFIX}.tif") as src:
        a = src.read(1)
    q = np.nanpercentile(a, [10, 50, 90])
    pick = summ[(summ.experiment == "all|block5km") & (summ.model == "xgboost")].iloc[0]
    status = {
        "model_name": f"xgboost-regional-v1-{variant}",
        "variant": variant,
        "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "trained_on": "USGS GFDB v4 Kashmir 2005 (Basharat 2014, 2016; Sato 2007) + BGR-GSP Kaghan/Siran inventory",
        "features": FEATS,
        "cv": {"scheme": "spatial block CV, 5 km blocks, 5 folds, 1:3 positive:negative sample",
               "roc_auc": round(float(pick.roc_auc_mean), 3), "pr_auc": round(float(pick.pr_auc_mean), 3),
               "f1": round(float(pick.f1_mean), 3)},
        "validated_on_murree": False,
        "murree_verified_sites_used": 0,
        "score_meaning": "relative susceptibility score from a 1:3 sample, not a probability of failure",
        "global_top_factors": shap_imp.head(5)[["feature", "mean_abs_shap"]].to_dict("records"),
        "murree_score_quantiles": {"p10": float(q[0]), "median": float(q[1]), "p90": float(q[2])},
        "note": "Experimental, not validated for Murree. Trained on earthquake (2005) and trigger-unknown "
                "inventories north of Murree; no dated rainfall-triggered inventory was available.",
    }
    (RESULTS / f"model_status{SUFFIX}.json").write_text(json.dumps(status, indent=2), encoding="utf-8")
    if deploy:
        shutil.copy(MODELS / f"xgb_susceptibility{SUFFIX}.json", MODELS / "xgb_susceptibility.json")
        shutil.copy(FEATURES / "murree" / f"susceptibility{SUFFIX}.tif", FEATURES / "murree" / "susceptibility.tif")
        (RESULTS / "model_status.json").write_text(json.dumps(status, indent=2), encoding="utf-8")
        print("deployed:", status["model_name"])
    print(f"model_status{SUFFIX}.json written")


def main() -> None:
    import argparse
    global FEATS, SUFFIX, MODEL_NAMES
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", choices=list(VARIANTS), default="full")
    ap.add_argument("--models", default="logistic_regression,random_forest,xgboost")
    ap.add_argument("--no-landcover", action="store_true")
    ap.add_argument("--deploy", action="store_true", help="make this the model the app uses")
    ap.add_argument("--status-only", action="store_true", help="rebuild model_status from saved outputs")
    args = ap.parse_args()
    FEATS, SUFFIX, MODEL_NAMES = VARIANTS[args.variant], f"_{args.variant}", args.models.split(",")
    if args.status_only:
        write_status(args.variant, args.deploy)
        return
    print("variant", args.variant, "features", FEATS, "models", MODEL_NAMES, flush=True)
    rng = np.random.default_rng(SEED)
    inv = gpd.read_file(INTERIM / "regional_inventory.gpkg").reset_index(drop=True)
    folder = FEATURES / "region"
    have_lc = (folder / "landcover.tif").exists()
    have_lc = have_lc and not args.no_landcover
    stack, meta = read_stack(folder, ALL_FEATS + (["landcover"] if have_lc else []))
    print("sampling", flush=True)
    s = sample(inv, stack, meta, rng)
    s.drop(columns=["pix"]).to_csv(RESULTS / f"susceptibility_samples{SUFFIX}.csv", index=False)
    rows, oof = [], []
    print("spatial block CV", flush=True)
    for grp in list(GROUPS) + ["all"]:
        d = s if grp == "all" else s[s.group == grp]
        X, y = design(stack, d["pix"].to_numpy(), False), d["y"].to_numpy()
        for bkm in BLOCKS_KM:
            b = (np.floor(d.x / (bkm * 1000)).astype(int) * 100000 + np.floor(d.y_m / (bkm * 1000)).astype(int)).to_numpy()
            rows += cv(X, y, b, f"{grp}|block{bkm}km", oof if bkm == 5 else None)
        if have_lc and grp == "all":
            Xl = design(stack, d["pix"].to_numpy(), True)
            b = (np.floor(d.x / 5000).astype(int) * 100000 + np.floor(d.y_m / 5000).astype(int)).to_numpy()
            rows += cv(Xl, y, b, "all|block5km|+landcover(LEAKAGE RISK)", None)
    cv_df = pd.DataFrame(rows)
    cv_df.to_csv(RESULTS / f"susceptibility_cv_folds{SUFFIX}.csv", index=False)
    summ = cv_df.groupby(["experiment", "model"]).agg(["mean", "std"]).drop(columns="fold").round(4)
    summ.columns = [f"{a}_{b}" for a, b in summ.columns]
    summ.reset_index().to_csv(RESULTS / f"susceptibility_cv{SUFFIX}.csv", index=False)
    oof_df = pd.concat(oof, ignore_index=True)
    cal = calibration_table(oof_df)
    cal.to_csv(RESULTS / f"calibration_oof{SUFFIX}.csv", index=False)

    print("transfer between trigger groups", flush=True)
    tr_rows = []
    for a, b in [("eq_kashmir2005", "kaghan_not_recorded"), ("kaghan_not_recorded", "eq_kashmir2005")]:
        da, db = s[s.group == a], s[s.group == b]
        Xa, ya = design(stack, da["pix"].to_numpy(), False), da["y"].to_numpy()
        Xb, yb = design(stack, db["pix"].to_numpy(), False), db["y"].to_numpy()
        for mname, m in models((ya == 0).sum() / (ya == 1).sum()).items():
            m.fit(Xa, ya)
            r = {"train": a, "test": b, "model": mname, **metrics(yb, m.predict_proba(Xb)[:, 1])}
            tr_rows.append(r)
            print(f"    {a} -> {b} {mname:20s} ROC-AUC {r['roc_auc']:.3f} PR-AUC {r['pr_auc']:.3f}", flush=True)
    pd.DataFrame(tr_rows).round(4).to_csv(RESULTS / f"susceptibility_transfer{SUFFIX}.csv", index=False)

    print("final model (XGBoost, all inventories) + TreeSHAP", flush=True)
    X, y = design(stack, s["pix"].to_numpy(), False), s["y"].to_numpy()
    final = models((y == 0).sum() / (y == 1).sum())["xgboost"]
    final.fit(X, y)
    MODELS.mkdir(parents=True, exist_ok=True)
    final.save_model(MODELS / f"xgb_susceptibility{SUFFIX}.json")
    sub = X.sample(n=min(4000, len(X)), random_state=SEED)
    contrib = final.get_booster().predict(xgb.DMatrix(sub), pred_contribs=True)[:, :-1]
    shap_imp = pd.DataFrame({"feature": X.columns, "mean_abs_shap": np.abs(contrib).mean(0),
                             "mean_shap_when_high": [contrib[sub[c] > sub[c].median(), i].mean()
                                                     for i, c in enumerate(X.columns)]})
    shap_imp = shap_imp.sort_values("mean_abs_shap", ascending=False).round(4)
    shap_imp.to_csv(RESULTS / f"shap_importance{SUFFIX}.csv", index=False)
    print(shap_imp.to_string(index=False))
    plots(cv_df, cal, shap_imp)
    predict_murree(final)
    write_status(args.variant, args.deploy)


if __name__ == "__main__":
    main()
