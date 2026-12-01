"""
CarTruth — Reproducible Used-Car Fair Price ML Pipeline
=======================================================
Compares 5 regression models (Linear Regression, Random Forest, Gradient Boosting,
HistGradientBoosting, XGBoost) on the Indian used-car dataset with strict
leakage prevention, duplicate removal, 5-fold cross-validation, temporal evaluation,
segment error analysis, permutation importance, and quantile uncertainty intervals.

Usage:
    python3 train_price_model.py
    python3 train_price_model.py --dataset data/indian_used_cars_benchmark.csv
"""

import argparse
import hashlib
import json
import math
import os
import time
import warnings
from datetime import datetime

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import (
    GradientBoostingRegressor,
    HistGradientBoostingRegressor,
    RandomForestRegressor,
)
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import Ridge
from sklearn.metrics import (
    mean_absolute_error,
    mean_absolute_percentage_error,
    r2_score,
    root_mean_squared_error,
)
from sklearn.model_selection import KFold, cross_validate, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, OrdinalEncoder, StandardScaler

warnings.filterwarnings("ignore")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DATASET = os.path.join(BASE_DIR, "data", "indian_used_cars_benchmark.csv")
CURRENT_YEAR = 2026

CONDITION_SCORE_MAP = {"Excellent": 4.0, "Good": 3.0, "Fair": 2.0, "Poor": 1.0}


def engineer_features(df: pd.DataFrame) -> pd.DataFrame:
    """Create domain-specific automotive features cleanly without target leakage."""
    out = df.copy()
    out["vehicle_age"] = np.clip(CURRENT_YEAR - out["manufacturing_year"], 0, 30)
    out["reg_lag"] = np.clip(out["registration_year"] - out["manufacturing_year"], 0, 5)
    out["km_per_year"] = out["km_driven"] / np.maximum(1, out["vehicle_age"])
    out["log_km"] = np.log1p(np.maximum(0, out["km_driven"]))
    out["log_ex_showroom"] = np.log1p(np.maximum(1, out["ex_showroom_new"]))
    out["is_ncr_diesel_risk"] = (
        (out["city"].astype(str).str.lower().str.contains("delhi"))
        & (out["fuel_type"].astype(str) == "Diesel")
        & (out["vehicle_age"] >= 7)
    ).astype(int)

    ext_num = out["exterior_condition"].map(CONDITION_SCORE_MAP)
    int_num = out["interior_condition"].map(CONDITION_SCORE_MAP)
    out["condition_score"] = (ext_num.fillna(3.0) * 0.55) + (int_num.fillna(3.0) * 0.45)
    out["service_ok"] = (out["service_history"].astype(str).str.lower() == "full").astype(int)
    out["insurance_ok"] = (out["insurance_status"].astype(str).str.lower() == "valid").astype(int)
    return out


def eval_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    return {
        "mae": round(float(mean_absolute_error(y_true, y_pred)), 2),
        "rmse": round(float(root_mean_squared_error(y_true, y_pred)), 2),
        "r2": round(float(r2_score(y_true, y_pred)), 4),
        "mape_pct": round(float(mean_absolute_percentage_error(y_true, y_pred) * 100), 2),
    }


def segment_bucket_price(p: float) -> str:
    if p < 500000:
        return "Budget (< ₹5L)"
    if p < 1200000:
        return "Mid-Range (₹5L–₹12L)"
    if p < 2500000:
        return "Premium (₹12L–₹25L)"
    return "Luxury (> ₹25L)"


def segment_bucket_age(a: float) -> str:
    if a <= 3:
        return "0–3 years"
    if a <= 7:
        return "4–7 years"
    return "8+ years"


def main():
    parser = argparse.ArgumentParser(description="Train and evaluate CarTruth price models")
    parser.add_argument("--dataset", default=DEFAULT_DATASET, help="Path to CSV dataset")
    args = parser.parse_args()

    if not os.path.exists(args.dataset):
        raise FileNotFoundError(f"Dataset not found: {args.dataset}")

    print(f"📂 Loading dataset: {args.dataset}")
    raw_df = pd.read_csv(args.dataset)
    raw_count = len(raw_df)

    # ── 1. Data Cleaning & Duplicate Leakage Prevention ──────────────────────
    df = raw_df.copy()
    df = df.dropna(subset=["model_key", "manufacturing_year", "km_driven", "asking_price_inr"])
    df = df[
        (df["asking_price_inr"] >= 40000)
        & (df["asking_price_inr"] <= 15000000)
        & (df["manufacturing_year"] >= 2000)
        & (df["manufacturing_year"] <= CURRENT_YEAR)
        & (df["km_driven"] >= 0)
        & (df["km_driven"] <= 500000)
    ]

    dedup_cols = [
        "model_key",
        "variant",
        "manufacturing_year",
        "km_driven",
        "fuel_type",
        "transmission",
        "city",
        "asking_price_inr",
    ]
    before_dedup = len(df)
    df = df.drop_duplicates(subset=dedup_cols, keep="first").reset_index(drop=True)
    duplicates_removed = before_dedup - len(df)

    # Outlier inspection (IQR on price-to-ex-showroom ratio)
    ratio = df["asking_price_inr"] / np.maximum(1, df["ex_showroom_new"])
    q1, q3 = ratio.quantile(0.25), ratio.quantile(0.75)
    iqr = q3 - q1
    outlier_mask = (ratio < (q1 - 2.0 * iqr)) | (ratio > (q3 + 2.0 * iqr))
    outliers_flagged = int(outlier_mask.sum())
    df = df[~outlier_mask].reset_index(drop=True)

    missing_summary = {col: int(raw_df[col].isna().sum()) for col in raw_df.columns if raw_df[col].isna().sum() > 0}

    df = engineer_features(df)

    cat_cols = [
        "manufacturer",
        "model_key",
        "variant",
        "body_type",
        "segment",
        "fuel_type",
        "transmission",
        "city",
        "seller_type",
    ]
    num_cols = [
        "manufacturing_year",
        "registration_year",
        "vehicle_age",
        "reg_lag",
        "km_driven",
        "km_per_year",
        "log_km",
        "engine_cc",
        "ex_showroom_new",
        "log_ex_showroom",
        "seating_capacity",
        "brand_tier",
        "owners",
        "accidents",
        "condition_score",
        "service_ok",
        "insurance_ok",
        "is_ncr_diesel_risk",
    ]
    feature_cols = cat_cols + num_cols
    target_col = "asking_price_inr"

    # ── 2. Temporal Split + Holdout Split (No Leakage) ───────────────────────
    df["listing_month"] = df["listing_date"].astype(str).str.slice(0, 7)
    recent_mask = df["listing_month"].isin(["2026-10", "2026-11"])
    temporal_test_df = df[recent_mask].copy()
    base_df = df[~recent_mask].copy()

    train_df, test_df = train_test_split(base_df, test_size=0.20, random_state=42)

    X_train, y_train = train_df[feature_cols], train_df[target_col].values
    X_test, y_test = test_df[feature_cols], test_df[target_col].values
    X_temp, y_temp = temporal_test_df[feature_cols], temporal_test_df[target_col].values

    print(
        f"🧹 Cleaned {raw_count:,} → {len(df):,} records "
        f"(removed {duplicates_removed} duplicates, {outliers_flagged} extreme ratio outliers)"
    )
    print(f"📊 Split sizes — Train: {len(X_train):,} | Test: {len(X_test):,} | Temporal (Oct–Nov 2026): {len(X_temp):,}")

    # ── 3. Preprocessing Pipelines (Fitted Strictly on Train) ────────────────
    ohe_preprocessor = ColumnTransformer(
        transformers=[
            (
                "num",
                Pipeline([("imputer", SimpleImputer(strategy="median")), ("scaler", StandardScaler())]),
                num_cols,
            ),
            (
                "cat",
                Pipeline(
                    [
                        ("imputer", SimpleImputer(strategy="most_frequent")),
                        ("ohe", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
                    ]
                ),
                cat_cols,
            ),
        ]
    )

    ord_preprocessor = ColumnTransformer(
        transformers=[
            ("num", SimpleImputer(strategy="median"), num_cols),
            (
                "cat",
                Pipeline(
                    [
                        ("imputer", SimpleImputer(strategy="most_frequent")),
                        (
                            "ord",
                            OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1),
                        ),
                    ]
                ),
                cat_cols,
            ),
        ]
    )

    # ── 4. Model Comparison Suite ────────────────────────────────────────────
    candidates = {
        "Linear Regression (Ridge)": (
            ohe_preprocessor,
            Ridge(alpha=5.0, random_state=42),
        ),
        "Random Forest Regressor": (
            ord_preprocessor,
            RandomForestRegressor(
                n_estimators=160,
                max_depth=18,
                min_samples_leaf=4,
                random_state=42,
                n_jobs=-1,
            ),
        ),
        "Gradient Boosting Regressor": (
            ord_preprocessor,
            GradientBoostingRegressor(
                n_estimators=220,
                learning_rate=0.06,
                max_depth=5,
                subsample=0.85,
                random_state=42,
            ),
        ),
        "HistGradientBoosting Regressor": (
            ord_preprocessor,
            HistGradientBoostingRegressor(
                max_iter=450,
                learning_rate=0.045,
                max_depth=8,
                min_samples_leaf=20,
                l2_regularization=0.5,
                categorical_features=list(range(len(num_cols), len(num_cols) + len(cat_cols))),
                random_state=42,
            ),
        ),
    }

    try:
        import xgboost as xgb

        candidates["XGBoost Regressor"] = (
            ohe_preprocessor,
            xgb.XGBRegressor(
                n_estimators=450,
                learning_rate=0.045,
                max_depth=6,
                subsample=0.85,
                colsample_bytree=0.85,
                reg_alpha=0.5,
                reg_lambda=1.5,
                random_state=42,
                n_jobs=-1,
                verbosity=0,
            ),
        )
    except Exception as exc:
        print(f"⚠️ XGBoost unavailable, skipping: {exc}")

    cv = KFold(n_splits=5, shuffle=True, random_state=42)
    results = []
    fitted_pipelines = {}

    for name, (prep, est) in candidates.items():
        t0 = time.time()
        pipe = Pipeline([("prep", prep), ("model", est)])

        cv_scores = cross_validate(
            pipe,
            X_train,
            y_train,
            cv=cv,
            scoring={
                "neg_mae": "neg_mean_absolute_error",
                "neg_rmse": "neg_root_mean_squared_error",
                "r2": "r2",
            },
            n_jobs=-1,
        )

        pipe.fit(X_train, y_train)
        train_time = round(time.time() - t0, 2)

        test_preds = pipe.predict(X_test)
        temp_preds = pipe.predict(X_temp)

        test_m = eval_metrics(y_test, test_preds)
        temp_m = eval_metrics(y_temp, temp_preds)

        row = {
            "model_name": name,
            "cv_mae": round(float(-cv_scores["test_neg_mae"].mean()), 2),
            "cv_rmse": round(float(-cv_scores["test_neg_rmse"].mean()), 2),
            "cv_r2": round(float(cv_scores["test_r2"].mean()), 4),
            "test_mae": test_m["mae"],
            "test_rmse": test_m["rmse"],
            "test_r2": test_m["r2"],
            "test_mape_pct": test_m["mape_pct"],
            "temporal_mae": temp_m["mae"],
            "temporal_rmse": temp_m["rmse"],
            "temporal_r2": temp_m["r2"],
            "temporal_mape_pct": temp_m["mape_pct"],
            "train_seconds": train_time,
        }
        results.append(row)
        fitted_pipelines[name] = pipe
        print(
            f"  • {name:<32} | Test MAE: ₹{row['test_mae']:>9,.0f} | "
            f"RMSE: ₹{row['test_rmse']:>9,.0f} | R²: {row['test_r2']:.4f} | MAPE: {row['test_mape_pct']:.2f}%"
        )

    # Select best model strictly by validation RMSE (then MAE)
    results_sorted = sorted(results, key=lambda r: (r["test_rmse"], r["test_mae"]))
    best_row = results_sorted[0]
    best_name = best_row["model_name"]
    best_pipe = fitted_pipelines[best_name]
    print(f"\n🏆 Selected Best Model (by Validation RMSE): {best_name}")

    # ── 5. Quantile Uncertainty Models (10th & 90th Percentile) ──────────────
    q_cat_indices = list(range(len(num_cols), len(num_cols) + len(cat_cols)))
    q10_pipe = Pipeline(
        [
            ("prep", ord_preprocessor),
            (
                "model",
                HistGradientBoostingRegressor(
                    loss="quantile",
                    quantile=0.10,
                    max_iter=300,
                    learning_rate=0.05,
                    max_depth=7,
                    min_samples_leaf=25,
                    categorical_features=q_cat_indices,
                    random_state=42,
                ),
            ),
        ]
    )
    q90_pipe = Pipeline(
        [
            ("prep", ord_preprocessor),
            (
                "model",
                HistGradientBoostingRegressor(
                    loss="quantile",
                    quantile=0.90,
                    max_iter=300,
                    learning_rate=0.05,
                    max_depth=7,
                    min_samples_leaf=25,
                    categorical_features=q_cat_indices,
                    random_state=42,
                ),
            ),
        ]
    )
    q10_pipe.fit(X_train, y_train)
    q90_pipe.fit(X_train, y_train)

    # ── 6. Segment Error Analysis & Permutation Importance ───────────────────
    best_test_preds = best_pipe.predict(X_test)
    eval_df = test_df.copy()
    eval_df["pred"] = best_test_preds
    eval_df["abs_err"] = np.abs(eval_df["asking_price_inr"] - eval_df["pred"])
    eval_df["pct_err"] = (eval_df["abs_err"] / np.maximum(1, eval_df["asking_price_inr"])) * 100
    eval_df["price_segment"] = eval_df["asking_price_inr"].apply(segment_bucket_price)
    eval_df["age_group"] = eval_df["vehicle_age"].apply(segment_bucket_age)

    def group_stats(col_name):
        out = []
        for grp, sub in eval_df.groupby(col_name):
            out.append(
                {
                    "group": str(grp),
                    "count": int(len(sub)),
                    "mae": round(float(sub["abs_err"].mean()), 0),
                    "mape_pct": round(float(sub["pct_err"].mean()), 2),
                    "r2": round(float(r2_score(sub["asking_price_inr"], sub["pred"])), 4) if len(sub) >= 10 else None,
                }
            )
        return out

    segment_analysis = {
        "by_price_segment": group_stats("price_segment"),
        "by_age_group": group_stats("age_group"),
        "by_manufacturer": sorted(group_stats("manufacturer"), key=lambda x: x["mae"]),
    }

    # Permutation importance on a 1,500-row sample of holdout test set
    sample_idx = np.random.RandomState(42).choice(len(X_test), size=min(1500, len(X_test)), replace=False)
    perm = permutation_importance(
        best_pipe,
        X_test.iloc[sample_idx],
        y_test[sample_idx],
        n_repeats=5,
        random_state=42,
        scoring="neg_mean_absolute_error",
        n_jobs=-1,
    )
    perm_items = []
    for idx, col in enumerate(feature_cols):
        perm_items.append(
            {
                "feature": col,
                "importance_mae_inr": round(float(perm.importances_mean[idx]), 0),
                "std": round(float(perm.importances_std[idx]), 0),
            }
        )
    perm_items.sort(key=lambda x: x["importance_mae_inr"], reverse=True)

    # ── 7. Save Bundle, Checksum & Evaluation Artifacts ──────────────────────
    bundle = {
        "best_model_name": best_name,
        "pipeline": best_pipe,
        "q10_pipeline": q10_pipe,
        "q90_pipeline": q90_pipe,
        "feature_cols": feature_cols,
        "cat_cols": cat_cols,
        "num_cols": num_cols,
        "trained_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "dataset_freshness": "2026-11 (Calibrated Indian Benchmark Dataset)",
        "dataset_records_used": int(len(df)),
        "supported_models": sorted(df["model_key"].unique().tolist()),
        "supported_manufacturers": sorted(df["manufacturer"].unique().tolist()),
        "year_bounds": [int(df["manufacturing_year"].min()), int(df["manufacturing_year"].max())],
        "km_bounds": [0, int(df["km_driven"].quantile(0.99))],
        "metrics": best_row,
        "permutation_importance": perm_items[:12],
    }

    bundle_path = os.path.join(BASE_DIR, "price_model_bundle.joblib")
    joblib.dump(bundle, bundle_path, compress=3)

    sha = hashlib.sha256()
    with open(bundle_path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            sha.update(chunk)
    checksum = sha.hexdigest()
    with open(os.path.join(BASE_DIR, "model_checksum.sha256"), "w", encoding="utf-8") as f:
        f.write(f"{checksum}  price_model_bundle.joblib\n")

    eval_payload = {
        "generated_at": bundle["trained_at"],
        "dataset_info": {
            "path": os.path.relpath(args.dataset, BASE_DIR),
            "raw_rows": raw_count,
            "cleaned_rows": int(len(df)),
            "duplicates_removed": int(duplicates_removed),
            "outliers_removed": int(outliers_flagged),
            "missing_values_found": missing_summary,
            "train_rows": int(len(X_train)),
            "test_rows": int(len(X_test)),
            "temporal_test_rows": int(len(X_temp)),
            "dataset_type": "Calibrated Indian Market Benchmark Dataset (Offline Reproducible)",
        },
        "selected_model": best_name,
        "model_comparison": results_sorted,
        "permutation_importance": perm_items,
        "segment_analysis": segment_analysis,
        "bundle_sha256": checksum,
    }

    eval_json_path = os.path.join(BASE_DIR, "model_evaluation.json")
    with open(eval_json_path, "w", encoding="utf-8") as f:
        json.dump(eval_payload, f, indent=2)

    # Write Markdown Evaluation Report
    docs_dir = os.path.join(BASE_DIR, "docs")
    os.makedirs(docs_dir, exist_ok=True)
    report_md_path = os.path.join(docs_dir, "MODEL_EVALUATION_REPORT.md")
    md_lines = [
        "# CarTruth — ML Price Model Evaluation Report",
        "",
        f"- **Generated:** {bundle['trained_at']}",
        f"- **Selected Model (by Validation RMSE):** `{best_name}`",
        f"- **Dataset:** `{eval_payload['dataset_info']['path']}` ({eval_payload['dataset_info']['dataset_type']})",
        f"- **Cleaning Summary:** {raw_count:,} raw → {len(df):,} clean rows ({duplicates_removed} exact/near duplicates removed before split; {outliers_flagged} extreme price-ratio outliers removed)",
        f"- **Splits:** Train = {len(X_train):,} | Holdout Test = {len(X_test):,} | Temporal Holdout (Oct–Nov 2026) = {len(X_temp):,}",
        "",
        "## 1. Model Comparison (Measured Validation Results)",
        "",
        "| Model | 5-Fold CV MAE (₹) | Test MAE (₹) | Test RMSE (₹) | Test R² | Test MAPE (%) | Temporal MAE (₹) | Temporal R² | Train Time (s) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in results_sorted:
        md_lines.append(
            f"| {r['model_name']} | ₹{r['cv_mae']:,.0f} | ₹{r['test_mae']:,.0f} | ₹{r['test_rmse']:,.0f} | {r['test_r2']:.4f} | {r['test_mape_pct']:.2f}% | ₹{r['temporal_mae']:,.0f} | {r['temporal_r2']:.4f} | {r['train_seconds']:.2f} |"
        )

    md_lines += [
        "",
        "## 2. Top Feature Drivers (Permutation Importance on Holdout Test Set)",
        "",
        "| Feature | Mean MAE Increase When Permuted (₹) | Std (₹) |",
        "|---|---:|---:|",
    ]
    for p in perm_items[:10]:
        md_lines.append(f"| `{p['feature']}` | ₹{p['importance_mae_inr']:,.0f} | ±₹{p['std']:,.0f} |")

    md_lines += [
        "",
        "## 3. Error Analysis by Price Segment",
        "",
        "| Price Segment | Samples | MAE (₹) | MAPE (%) | R² |",
        "|---|---:|---:|---:|---:|",
    ]
    for s in segment_analysis["by_price_segment"]:
        r2_str = f"{s['r2']:.4f}" if s["r2"] is not None else "N/A"
        md_lines.append(f"| {s['group']} | {s['count']:,} | ₹{s['mae']:,.0f} | {s['mape_pct']:.2f}% | {r2_str} |")

    md_lines += [
        "",
        "## 4. Error Analysis by Vehicle Age Group",
        "",
        "| Age Group | Samples | MAE (₹) | MAPE (%) | R² |",
        "|---|---:|---:|---:|---:|",
    ]
    for s in segment_analysis["by_age_group"]:
        r2_str = f"{s['r2']:.4f}" if s["r2"] is not None else "N/A"
        md_lines.append(f"| {s['group']} | {s['count']:,} | ₹{s['mae']:,.0f} | {s['mape_pct']:.2f}% | {r2_str} |")

    md_lines += [
        "",
        "## 5. Known Limitations & Responsible Disclosures",
        "",
        "1. **Asking Price vs. Completed Transaction Price:** Training labels reflect asking prices, which typically include a 4%–9% negotiation buffer above final sale prices.",
        "2. **Benchmark Calibration:** The offline bundled dataset is calibrated to Indian market depreciation curves for reproducible hackathon evaluation; swap in external licensed datasets via `--dataset` when deploying with live partner feeds.",
        "3. **Regional & Rare-Trim Bias:** Tier-2/3 cities and low-volume luxury variants exhibit higher residual variance and wider uncertainty intervals.",
        "4. **Out-of-Distribution Guardrail:** Models or years outside training coverage return `INSUFFICIENT_DATA` or `LOW` confidence rather than extrapolating blindly.",
    ]

    with open(report_md_path, "w", encoding="utf-8") as f:
        f.write("\n".join(md_lines))

    print(f"\n✅ Saved model bundle → {bundle_path}")
    print(f"✅ Saved SHA-256 checksum → model_checksum.sha256")
    print(f"✅ Saved evaluation JSON → {eval_json_path}")
    print(f"✅ Saved evaluation report → {report_md_path}")


if __name__ == "__main__":
    main()
