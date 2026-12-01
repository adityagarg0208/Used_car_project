# CarTruth — ML Price Model Evaluation Report

- **Generated:** 2026-12-01 19:14:29
- **Selected Model (by Validation RMSE):** `HistGradientBoosting Regressor`
- **Dataset:** `data/indian_used_cars_benchmark.csv` (Calibrated Indian Market Benchmark Dataset (Offline Reproducible))
- **Cleaning Summary:** 23,446 raw → 23,100 clean rows (346 exact/near duplicates removed before split; 0 extreme price-ratio outliers removed)
- **Splits:** Train = 15,140 | Holdout Test = 3,786 | Temporal Holdout (Oct–Nov 2026) = 4,174

## 1. Model Comparison (Measured Validation Results)

| Model | 5-Fold CV MAE (₹) | Test MAE (₹) | Test RMSE (₹) | Test R² | Test MAPE (%) | Temporal MAE (₹) | Temporal R² | Train Time (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| HistGradientBoosting Regressor | ₹53,041 | ₹52,869 | ₹88,910 | 0.9830 | 6.45% | ₹51,279 | 0.9843 | 3.00 |
| Gradient Boosting Regressor | ₹54,229 | ₹53,738 | ₹89,050 | 0.9830 | 6.77% | ₹51,983 | 0.9844 | 11.51 |
| Random Forest Regressor | ₹74,654 | ₹73,123 | ₹122,011 | 0.9680 | 8.78% | ₹71,214 | 0.9710 | 4.21 |
| Linear Regression (Ridge) | ₹159,339 | ₹155,561 | ₹258,103 | 0.8570 | 33.72% | ₹156,097 | 0.8501 | 1.13 |

## 2. Top Feature Drivers (Permutation Importance on Holdout Test Set)

| Feature | Mean MAE Increase When Permuted (₹) | Std (₹) |
|---|---:|---:|
| `variant` | ₹313,847 | ±₹4,214 |
| `manufacturing_year` | ₹218,155 | ±₹1,625 |
| `ex_showroom_new` | ₹112,487 | ±₹1,811 |
| `km_driven` | ₹31,919 | ±₹1,025 |
| `model_key` | ₹30,164 | ±₹534 |
| `vehicle_age` | ₹23,714 | ±₹231 |
| `accidents` | ₹20,020 | ±₹810 |
| `condition_score` | ₹17,215 | ±₹708 |
| `seller_type` | ₹14,394 | ±₹1,508 |
| `city` | ₹14,385 | ±₹730 |

## 3. Error Analysis by Price Segment

| Price Segment | Samples | MAE (₹) | MAPE (%) | R² |
|---|---:|---:|---:|---:|
| Budget (< ₹5L) | 1,307 | ₹19,707 | 7.32% | 0.9531 |
| Luxury (> ₹25L) | 120 | ₹250,186 | 7.44% | 0.7627 |
| Mid-Range (₹5L–₹12L) | 1,687 | ₹47,108 | 5.89% | 0.8995 |
| Premium (₹12L–₹25L) | 672 | ₹96,596 | 5.95% | 0.8497 |

## 4. Error Analysis by Vehicle Age Group

| Age Group | Samples | MAE (₹) | MAPE (%) | R² |
|---|---:|---:|---:|---:|
| 0–3 years | 1,529 | ₹72,451 | 5.65% | 0.9782 |
| 4–7 years | 1,555 | ₹44,875 | 6.00% | 0.9772 |
| 8+ years | 702 | ₹27,927 | 9.18% | 0.9702 |

## 5. Known Limitations & Responsible Disclosures

1. **Asking Price vs. Completed Transaction Price:** Training labels reflect asking prices, which typically include a 4%–9% negotiation buffer above final sale prices.
2. **Benchmark Calibration:** The offline bundled dataset is calibrated to Indian market depreciation curves for reproducible hackathon evaluation; swap in external licensed datasets via `--dataset` when deploying with live partner feeds.
3. **Regional & Rare-Trim Bias:** Tier-2/3 cities and low-volume luxury variants exhibit higher residual variance and wider uncertainty intervals.
4. **Out-of-Distribution Guardrail:** Models or years outside training coverage return `INSUFFICIENT_DATA` or `LOW` confidence rather than extrapolating blindly.