"""
CarTruth — ML Fair-Price Inference & Local Explainability Engine
================================================================
Loads the SHA-256-verified scikit-learn model bundle (`price_model_bundle.joblib`),
validates vehicle coverage, estimates fair market price + 80% quantile range,
computes uncertainty & confidence, and produces plain-language local drivers.
"""

import hashlib
import json
import math
import os
from typing import Any, Dict, List, Optional

import joblib
import numpy as np
import pandas as pd

from train_price_model import CONDITION_SCORE_MAP, engineer_features

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BUNDLE_PATH = os.path.join(BASE_DIR, "price_model_bundle.joblib")
CHECKSUM_PATH = os.path.join(BASE_DIR, "model_checksum.sha256")
EVAL_PATH = os.path.join(BASE_DIR, "model_evaluation.json")

CURRENT_YEAR = 2026


class PricePredictor:
    def __init__(self):
        self.bundle: Optional[Dict[str, Any]] = None
        self.eval_data: Optional[Dict[str, Any]] = None
        self.integrity_verified: bool = False
        self._load()

    def _verify_checksum(self) -> bool:
        if not os.path.exists(BUNDLE_PATH):
            return False
        if not os.path.exists(CHECKSUM_PATH):
            return False
        with open(CHECKSUM_PATH, "r", encoding="utf-8") as f:
            expected = f.read().strip().split()[0]
        sha = hashlib.sha256()
        with open(BUNDLE_PATH, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                sha.update(chunk)
        return sha.hexdigest() == expected

    def _load(self) -> None:
        if os.path.exists(EVAL_PATH):
            try:
                with open(EVAL_PATH, "r", encoding="utf-8") as f:
                    self.eval_data = json.load(f)
            except Exception:
                self.eval_data = None

        if not os.path.exists(BUNDLE_PATH):
            return

        if not self._verify_checksum():
            raise RuntimeError(
                "Security Alert: price_model_bundle.joblib failed SHA-256 integrity verification. Refusing to load untrusted model file."
            )

        self.bundle = joblib.load(BUNDLE_PATH)
        self.integrity_verified = True

    def _resolve_variant_info(self, catalog_entry: Dict[str, Any], variant_name: str, fuel: str, trans: str) -> Dict[str, Any]:
        variants = catalog_entry.get("variants", [])
        if variant_name:
            for v in variants:
                if v["name"].lower() == variant_name.lower():
                    return v
        for v in variants:
            if v["fuel"] == fuel and v["transmission"] == trans:
                return v
        return {
            "name": variant_name or "Standard",
            "ex_showroom_new": catalog_entry.get("base_price_new", 850000),
            "engine_cc": catalog_entry.get("engine_cc", 1200),
            "mileage_kmpl": catalog_entry.get("avg_mileage_kmpl", 18.0),
        }

    def predict(self, car: Dict[str, Any], catalog: Dict[str, Any]) -> Dict[str, Any]:
        model_key = str(car.get("model", "")).strip()
        catalog_entry = catalog.get(model_key)

        # Unsupported or outside training coverage check
        if not catalog_entry or (
            self.bundle and model_key not in self.bundle.get("supported_models", [])
        ):
            return {
                "supported": False,
                "confidence": "INSUFFICIENT_DATA",
                "confidence_reason": (
                    f"'{model_key or 'Unknown vehicle'}' is outside CarTruth's verified training catalog. "
                    "To avoid misleading estimates, no AI market price is asserted."
                ),
                "estimated_fair_price": None,
                "fair_range_low": None,
                "fair_range_high": None,
                "uncertainty_pct": None,
                "asking_price": int(car.get("asking_price", 0)),
                "price_diff_inr": None,
                "price_diff_pct": None,
                "pricing_verdict": "Insufficient data for reliable valuation",
                "recommended_negotiation_range": None,
                "dataset_freshness": self.bundle.get("dataset_freshness") if self.bundle else "N/A",
                "model_used": "None (Out of Coverage)",
                "price_drivers": [],
            }

        mfg_year = int(car.get("manufacturing_year") or car.get("year") or 2020)
        reg_year = int(car.get("registration_year") or mfg_year)
        km_driven = max(0, int(car.get("odometer_km", 40000)))
        fuel = car.get("fuel", "Petrol")
        trans = car.get("transmission", "Manual")
        owners = max(1, int(car.get("owners", 1)))
        city = car.get("city") or "Delhi"
        ext_cond = car.get("exterior_condition") or "Good"
        int_cond = car.get("interior_condition") or "Good"
        accidents_raw = car.get("accidents")
        accidents = max(0, int(accidents_raw)) if accidents_raw is not None else 0
        svc_status = car.get("service_history_status") or (
            "Full" if car.get("service_ok", 1) == 1 or len(car.get("service_history", []) or []) > 0 else "Missing"
        )
        ins_status = car.get("insurance_status") or "Valid"
        seller_type = car.get("seller_type") or "Individual"
        asking_price = max(0, int(car.get("asking_price", 0)))

        variant_info = self._resolve_variant_info(catalog_entry, str(car.get("variant") or ""), fuel, trans)
        engine_cc = int(car.get("engine_cc") or variant_info.get("engine_cc") or catalog_entry.get("engine_cc", 1200))
        ex_showroom = int(variant_info.get("ex_showroom_new") or catalog_entry.get("base_price_new", 850000))

        # Check coverage bounds for year & km
        y_min = catalog_entry.get("year_min", 2010)
        y_max = catalog_entry.get("year_max", 2025)
        out_of_year_range = mfg_year < y_min or mfg_year > y_max
        extreme_km = km_driven > 220000
        missing_count = sum(
            [
                1 if ext_cond == "Unknown" else 0,
                1 if int_cond == "Unknown" else 0,
                1 if accidents_raw is None else 0,
                1 if svc_status == "Unknown" else 0,
                1 if ins_status == "Unknown" else 0,
            ]
        )

        if self.bundle is None:
            # Mathematical fallback if model file missing (explicitly labelled)
            age = max(1, CURRENT_YEAR - mfg_year)
            dep = max(0.18, 0.90 * (0.88 ** (age - 1))) * math.exp(-0.0000024 * km_driven)
            est = int(round(ex_showroom * dep, -3))
            low = int(round(est * 0.90, -3))
            high = int(round(est * 1.10, -3))
            model_label = "Depreciation Formula Fallback (No ML Bundle)"
            drivers = []
        else:
            row_dict = {
                "manufacturer": catalog_entry["manufacturer"],
                "model_key": model_key,
                "variant": variant_info.get("name", "Standard"),
                "body_type": catalog_entry["body_type"],
                "segment": catalog_entry["segment"],
                "fuel_type": fuel,
                "transmission": trans,
                "city": city,
                "seller_type": seller_type,
                "manufacturing_year": mfg_year,
                "registration_year": reg_year,
                "km_driven": km_driven,
                "engine_cc": engine_cc,
                "ex_showroom_new": ex_showroom,
                "seating_capacity": catalog_entry["seating_capacity"],
                "brand_tier": catalog_entry["brand_tier"],
                "owners": owners,
                "accidents": accidents,
                "exterior_condition": ext_cond if ext_cond in CONDITION_SCORE_MAP else "Good",
                "interior_condition": int_cond if int_cond in CONDITION_SCORE_MAP else "Good",
                "service_history": "Full" if svc_status == "Full" else "Missing",
                "insurance_status": "Valid" if ins_status == "Valid" else "Expired",
            }
            df_in = engineer_features(pd.DataFrame([row_dict]))
            feat_cols = self.bundle["feature_cols"]
            pipe = self.bundle["pipeline"]

            pred_raw = float(pipe.predict(df_in[feat_cols])[0])
            q10_raw = float(self.bundle["q10_pipeline"].predict(df_in[feat_cols])[0])
            q90_raw = float(self.bundle["q90_pipeline"].predict(df_in[feat_cols])[0])

            est = max(60000, int(round(pred_raw, -3)))
            low = max(50000, int(round(min(q10_raw, est * 0.93), -3)))
            high = max(est + 10000, int(round(max(q90_raw, est * 1.07), -3)))
            metrics = self.bundle.get("metrics", {})
            model_label = (
                f"{self.bundle['best_model_name']} "
                f"(Validation R²={metrics.get('test_r2')}, MAE=₹{metrics.get('test_mae', 0):,.0f})"
            )

            # Plain-language local counterfactual explanations
            drivers = self._explain_locally(pipe, row_dict, feat_cols, est, catalog_entry)

        # Uncertainty & confidence classification
        spread = high - low
        uncertainty_pct = round((spread / max(1, est)) * 50.0, 1)  # ±% around midpoint
        if out_of_year_range or extreme_km or missing_count >= 3:
            confidence = "LOW"
            confidence_reason = (
                "Reduced confidence: manufacturing year, mileage, or missing disclosure fields sit near or outside typical training density."
            )
        elif uncertainty_pct > 14 or missing_count >= 1:
            confidence = "MEDIUM"
            confidence_reason = (
                f"Moderate uncertainty (±{uncertainty_pct}%): typical market spread for this segment and any undisclosed condition items."
            )
        else:
            confidence = "HIGH"
            confidence_reason = (
                f"High model coverage for {model_key} ({mfg_year}) with ±{uncertainty_pct}% expected market spread."
            )

        diff_inr = asking_price - est
        diff_pct = round((diff_inr / max(1, est)) * 100.0, 1)

        if asking_price <= 0:
            pricing_verdict = "No seller asking price entered"
        elif asking_price < low * 0.85:
            pricing_verdict = "Suspiciously Underpriced (Inspect for Hidden Damage/Legal Risk)"
        elif asking_price < low:
            pricing_verdict = "Below Fair Range (Potential Good Deal — Verify Documents)"
        elif asking_price <= high:
            pricing_verdict = "Fair Market Value Zone"
        elif asking_price <= high * 1.12:
            pricing_verdict = "Slightly Overpriced (Room to Negotiate)"
        else:
            pricing_verdict = "Significantly Overpriced"

        # Recommended negotiation zone (accounting for 4-8% asking-vs-transaction buffer)
        neg_low = max(50000, int(round(low * 0.96, -3)))
        neg_high = max(neg_low + 5000, int(round(est * 0.99, -3)))

        return {
            "supported": True,
            "confidence": confidence,
            "confidence_reason": confidence_reason,
            "estimated_fair_price": est,
            "fair_range_low": low,
            "fair_range_high": high,
            "uncertainty_pct": uncertainty_pct,
            "asking_price": asking_price,
            "price_diff_inr": diff_inr,
            "price_diff_pct": diff_pct,
            "pricing_verdict": pricing_verdict,
            "recommended_negotiation_range": [neg_low, neg_high],
            "dataset_freshness": self.bundle.get("dataset_freshness") if self.bundle else "Formula Fallback",
            "model_used": model_label,
            "price_drivers": drivers,
            "note_asking_vs_transaction": "Model estimates listed asking-price market value; final closed deals typically settle 3%–7% lower after inspection.",
        }

    def _explain_locally(
        self,
        pipe: Any,
        row_dict: Dict[str, Any],
        feat_cols: List[str],
        est: int,
        catalog_entry: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        """Computes counterfactual plain-language impacts relative to neutral baseline."""
        drivers: List[Dict[str, Any]] = []
        age = max(1, CURRENT_YEAR - int(row_dict["manufacturing_year"]))
        expected_km = age * (13500 if row_dict["fuel_type"] == "Diesel" else 9500)

        def delta_against(mod_fields: Dict[str, Any]) -> int:
            base = dict(row_dict)
            base.update(mod_fields)
            df_mod = engineer_features(pd.DataFrame([base]))
            alt = float(pipe.predict(df_mod[feat_cols])[0])
            return int(round((est - alt) / 1000.0) * 1000)

        # 1. Age depreciation effect from ex-showroom
        dep_amt = max(0, int(row_dict["ex_showroom_new"]) - est)
        drivers.append(
            {
                "factor": "Vehicle Age & Depreciation",
                "impact_inr": -dep_amt,
                "direction": "negative",
                "explanation": f"{age}-year age reduces value from ~₹{row_dict['ex_showroom_new']:,} ex-showroom benchmark.",
            }
        )

        # 2. Mileage relative to typical Indian usage
        km_delta = delta_against({"km_driven": expected_km})
        if abs(km_delta) >= 5000:
            diff_km = int(row_dict["km_driven"]) - expected_km
            desc = (
                f"Odometer ({row_dict['km_driven']:,} km) is {abs(diff_km):,} km "
                + ("lower" if diff_km < 0 else "higher")
                + f" than typical {expected_km:,} km for a {age}-year-old {row_dict['fuel_type']} car."
            )
            drivers.append(
                {
                    "factor": "Mileage vs. Age Benchmark",
                    "impact_inr": km_delta,
                    "direction": "positive" if km_delta > 0 else "negative",
                    "explanation": desc,
                }
            )

        # 3. Ownership count
        if row_dict["owners"] > 1:
            own_delta = delta_against({"owners": 1})
            drivers.append(
                {
                    "factor": "Multiple Previous Owners",
                    "impact_inr": own_delta,
                    "direction": "negative" if own_delta < 0 else "neutral",
                    "explanation": f"{row_dict['owners']} previous owners reduces buyer demand compared to a 1st-owner vehicle.",
                }
            )

        # 4. Condition & Service History
        if row_dict["service_history"] != "Full":
            svc_delta = delta_against({"service_history": "Full"})
            drivers.append(
                {
                    "factor": "Missing Service Records",
                    "impact_inr": svc_delta,
                    "direction": "negative",
                    "explanation": "Lack of verified service history lowers resale confidence.",
                }
            )
        if row_dict["accidents"] > 0:
            acc_delta = delta_against({"accidents": 0})
            drivers.append(
                {
                    "factor": "Declared Accident History",
                    "impact_inr": acc_delta,
                    "direction": "negative",
                    "explanation": f"{row_dict['accidents']} reported incident(s) directly reduce market resale value.",
                }
            )

        # 5. City / NCR Diesel Effect
        if "delhi" in row_dict["city"].lower() and row_dict["fuel_type"] == "Diesel" and age >= 7:
            ncr_delta = delta_against({"city": "Mumbai"})
            drivers.append(
                {
                    "factor": "Delhi NCR 10-Year Diesel Restriction",
                    "impact_inr": ncr_delta,
                    "direction": "negative",
                    "explanation": "NGT 10-year diesel de-registration rule in Delhi NCR severely compresses local resale demand.",
                }
            )

        # 6. Brand & Parts Availability
        if "Discontinued" in catalog_entry.get("parts_availability", ""):
            drivers.append(
                {
                    "factor": "Discontinued Brand Resale Drag",
                    "impact_inr": -int(est * 0.10),
                    "direction": "negative",
                    "explanation": f"{catalog_entry['manufacturer']} discontinued new-car operations in India, increasing parts wait times.",
                }
            )

        return drivers[:6]
