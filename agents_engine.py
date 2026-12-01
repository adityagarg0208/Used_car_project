"""
CarTruth — 5-Agent Verification & Reality-Check Orchestrator
=============================================================
Coordinates:
- Agent 1: Spec & Truth Gatekeeper (OEM Catalog Bounds)
- Agent 2: Authenticity & Legal (Simulated VAHAN 4.0 / NCRB Sandbox Demo)
- Agent 3: ML Fair-Price & Hybrid Red-Flag Analyst
- Agent 4: Service History Auditor (Monotonic Odometer Lock)
- Agent 5: Empathy & Buyer Advisor (Deterministic + Optional Gemini)
"""

import json
import os
import time
import urllib.error
import urllib.request
from datetime import datetime
from typing import Any, Dict, List

from maintenance_engine import calculate_maintenance_and_tco
from ml_predictor import PricePredictor
from negotiation_assistant import build_negotiation_plan
from risk_scoring import detect_red_flags_and_score

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def load_json_file(filename: str, fallback: Any = None):
    path = os.path.join(BASE_DIR, filename)
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {} if fallback is None else fallback


CAR_CATALOG: Dict[str, Any] = load_json_file("car_catalog.json", {})
VAHAN_DB: Dict[str, Any] = load_json_file("mock_vahan.json", {})
MARKET_SAMPLE: List[Dict[str, Any]] = load_json_file(os.path.join("data", "market_listings_sample.json"), [])

PRICE_PREDICTOR = PricePredictor()
CURRENT_YEAR = 2026


def calculate_component_health(car: Dict[str, Any]) -> Dict[str, int]:
    """Heuristic component wear indicators (0–99) based on age, odometer, and condition."""
    mfg_year = int(car.get("manufacturing_year") or car.get("year") or 2020)
    age = max(1, CURRENT_YEAR - mfg_year)
    km = max(0, int(car.get("odometer_km", 0)))

    ext_penalty = {"Excellent": 0, "Good": 3, "Fair": 10, "Poor": 20}.get(car.get("exterior_condition", "Good"), 5)

    engine_health = max(25, int(100 - (km / 2500) - (age * 2.2) - ext_penalty * 0.4))
    trans_health = max(30, int(100 - (km / 2800) - (age * 1.8)))
    suspension_health = max(20, int(100 - (km / 1800) - (age * 3.5) - ext_penalty * 0.3))
    brakes_health = max(20, int(100 - ((km % 30000) / 450) - (age * 1.5)))
    battery_health = max(15, int(100 - ((age % 4) * 22) - (km / 10000)))
    tires_health = max(20, int(100 - ((km % 45000) / 600) - (age * 2.0)))

    overall_score = int(
        (engine_health * 0.30)
        + (trans_health * 0.20)
        + (suspension_health * 0.15)
        + (brakes_health * 0.15)
        + (battery_health * 0.10)
        + (tires_health * 0.10)
    )

    return {
        "overall_score": max(20, min(98, overall_score)),
        "engine": max(15, min(99, engine_health)),
        "transmission": max(20, min(99, trans_health)),
        "suspension": max(15, min(99, suspension_health)),
        "brakes": max(15, min(99, brakes_health)),
        "battery": max(15, min(99, battery_health)),
        "tires": max(15, min(99, tires_health)),
    }


def agent1_gatekeeper(car: Dict[str, Any]) -> Dict[str, Any]:
    """Validates basic sanity bounds and checks OEM catalog constraints where supported."""
    logs: List[str] = []
    errors: List[str] = []
    warnings: List[str] = []

    model = str(car.get("model", "")).strip()
    mfg_year = int(car.get("manufacturing_year") or car.get("year") or 0)
    km = int(car.get("odometer_km", 0))
    asking = int(car.get("asking_price", 0))

    if km < 0:
        errors.append("Invalid odometer reading: kilometres driven cannot be negative.")
    if asking <= 0:
        errors.append("Invalid asking price: seller asking price must be greater than zero.")
    if mfg_year < 1995 or mfg_year > CURRENT_YEAR + 1:
        errors.append(f"Invalid manufacturing year: must be between 1995 and {CURRENT_YEAR + 1}.")

    if model not in CAR_CATALOG:
        if errors:
            logs.append(f"Agent 1 (Gatekeeper): BLOCKED due to {len(errors)} invalid input(s).")
            return {"passed": False, "supported_catalog": False, "errors": errors, "logs": logs}
        warnings.append(f"Model '{model}' is outside the verified CarTruth catalog; valuation will report insufficient data.")
        logs.append(f"Agent 1 (Gatekeeper): PASSED with LIMITED COVERAGE — '{model}' not in OEM catalog.")
        return {"passed": True, "supported_catalog": False, "errors": [], "warnings": warnings, "logs": logs}

    specs = CAR_CATALOG[model]
    if car.get("fuel") and car.get("fuel") not in specs["allowed_fuels"]:
        errors.append(f"Impossible specification: {model} was not offered with {car.get('fuel')} fuel.")
    if car.get("transmission") and car.get("transmission") not in specs["allowed_transmissions"]:
        errors.append(f"Impossible specification: {model} does not come with {car.get('transmission')} transmission.")

    desc_lower = str(car.get("description") or "").lower()
    for word in specs.get("banned_keywords", []):
        if word in desc_lower:
            errors.append(f"Spec contradiction: '{word.upper()}' does not exist on a factory {model}.")

    if errors:
        logs.append(f"Agent 1 (Gatekeeper): BLOCKED listing due to {len(errors)} specification violation(s).")
        return {"passed": False, "supported_catalog": True, "errors": errors, "logs": logs}

    logs.append("Agent 1 (Gatekeeper): PASSED — Factory specifications verified against OEM catalog.")
    return {"passed": True, "supported_catalog": True, "errors": [], "warnings": warnings, "logs": logs}


def agent2_legal(car: Dict[str, Any]) -> Dict[str, Any]:
    """Checks offline demo VAHAN/NCRB sample index (never claims private government API access)."""
    reg_no = str(car.get("reg_number") or "").upper().replace(" ", "").replace("-", "")
    record = VAHAN_DB.get(reg_no) if reg_no else None

    if record and record.get("stolen"):
        fir = record.get("fir_number", "NCRB-DEMO-ALERT")
        return {
            "blocked": True,
            "vahan_record": record,
            "block_reason": f"Registration {reg_no} is flagged as STOLEN in CarTruth's offline NCRB demo dataset ({fir}). Transaction halted.",
            "log": f"Agent 2 (Legal Sandbox): CRITICAL BLOCK — Stolen alert in demo dataset ({fir}).",
        }

    if record:
        log = f"Agent 2 (Legal Sandbox): Matched demo VAHAN sample for {reg_no} ({record.get('rto_location', 'RTO')})."
    elif reg_no:
        log = f"Agent 2 (Legal Sandbox): {reg_no} not in offline demo index — Parivahan check recommended."
    else:
        log = "Agent 2 (Legal Sandbox): Registration plate not supplied — legal status unverified."

    return {"blocked": False, "vahan_record": record, "log": log}


def get_comparable_listings(model_key: str, mfg_year: int, city: str = "") -> Dict[str, Any]:
    """Returns clearly labelled historical sample benchmark listings for the requested model."""
    exact = [m for m in MARKET_SAMPLE if m["model_key"] == model_key]
    if not exact and model_key in CAR_CATALOG:
        seg = CAR_CATALOG[model_key].get("segment")
        # Show same-segment reference cars if exact model isn't in sample
        exact = [
            m
            for m in MARKET_SAMPLE
            if CAR_CATALOG.get(m["model_key"], {}).get("segment") == seg
        ][:3]

    exact.sort(key=lambda m: abs(int(m["manufacturing_year"]) - mfg_year))
    return {
        "is_live_data": False,
        "data_label": "Historical Sample Benchmark Listings (Offline Reference)",
        "limitation_note": (
            "Live scraping of third-party marketplaces is intentionally avoided to respect platform terms and access controls. "
            "Prices shown below are historical asking prices (not final closed transaction prices) collected in Oct 2026 for reference."
        ),
        "listings": exact[:4],
    }


def agent5_advisor(car: Dict[str, Any], valuation: Dict[str, Any], risk_result: Dict[str, Any], maint: Dict[str, Any]) -> Dict[str, Any]:
    """Generates plain-language English & Hindi guidance grounded strictly in verified outputs."""
    flags = risk_result["flags"]
    score = risk_result["risk_score"]
    category = risk_result["risk_category"]
    year = car.get("manufacturing_year") or car.get("year")
    model = car.get("model")
    h1_range = maint["horizons"]["1_year"]["total_maintenance_range"]

    # Optional Gemini API phrasing (with strict anti-hallucination prompt & fast timeout)
    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GEMINI_KEY")
    summary_en = None
    if api_key and valuation.get("supported"):
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
            flag_titles = [f["title"] for f in flags[:4]]
            prompt = (
                "You are a cautious, honest automotive advisor helping a first-time Indian used-car buyer. "
                "Do not invent any numbers or claims. Use ONLY these verified facts: "
                f"Vehicle: {year} {model} ({car.get('fuel')}, {car.get('transmission')}, {car.get('odometer_km'):,} km). "
                f"Asking: Rs.{car.get('asking_price'):,}. Fair ML Estimate: Rs.{valuation.get('estimated_fair_price'):,} "
                f"(Range Rs.{valuation.get('fair_range_low'):,}-Rs.{valuation.get('fair_range_high'):,}). "
                f"Risk Score: {score}/100 ({category}). Flags: {flag_titles}. "
                f"Est. 1st-yr maintenance: Rs.{h1_range[0]:,}-Rs.{h1_range[1]:,}. "
                "Write 3 clear sentences explaining whether to proceed, negotiate, or inspect deeply."
            )
            req_data = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode("utf-8")
            req = urllib.request.Request(url, data=req_data, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=3.0) as resp:
                result = json.loads(resp.read().decode("utf-8"))
                summary_en = result["candidates"][0]["content"]["parts"][0]["text"].strip()
        except Exception:
            summary_en = None

    if not summary_en:
        if not valuation.get("supported"):
            summary_en = (
                f"This {year} {model} is outside CarTruth's verified pricing dataset, so we cannot estimate a reliable market price. "
                f"Rule-based checks scored {score}/100 ({category}) with {len(flags)} warning(s). "
                "Obtain an independent workshop inspection and official Parivahan RC check before paying any advance."
            )
        else:
            fair_low = valuation["fair_range_low"]
            fair_high = valuation["fair_range_high"]
            high_flags = [f for f in flags if f["severity_level"] in ("CRITICAL", "HIGH")]
            if high_flags:
                summary_en = (
                    f"Hold off on paying any advance for this {year} {model} until the {len(high_flags)} high-priority concern(s) are resolved. "
                    f"Estimated fair value sits at ₹{fair_low:,}–₹{fair_high:,} against an asking price of ₹{car['asking_price']:,}, and CarTruth Risk Score is {score}/100 ({category}). "
                    f"Budget ₹{h1_range[0]:,}–₹{h1_range[1]:,} for 1st-year maintenance and insist on verified dealership records plus Parivahan RC checks."
                )
            elif flags:
                summary_en = (
                    f"This {year} {model} scores {score}/100 ({category}) with {len(flags)} moderate/low check point(s) to verify before buying. "
                    f"Fair market value is ₹{fair_low:,}–₹{fair_high:,} vs. ₹{car['asking_price']:,} asking—use upcoming maintenance (₹{h1_range[0]:,}–₹{h1_range[1]:,} in Year 1) to negotiate. "
                    "Complete an in-person test drive, check physical RC/insurance documents, and verify chassis/engine numbers."
                )
            else:
                summary_en = (
                    f"This {year} {model} scores {score}/100 ({category}) with no major rule-based red flags detected from the provided details. "
                    f"The asking price of ₹{car['asking_price']:,} compares against our ML market range of ₹{fair_low:,}–₹{fair_high:,}, with ₹{h1_range[0]:,}–₹{h1_range[1]:,} projected for Year-1 upkeep. "
                    "Still verify original RC, insurance, PUC, and complete a physical test drive before finalizing."
                )

    # Plain-language Hindi summary
    if valuation.get("supported"):
        summary_hi = (
            f"इस {year} {model} का CarTruth जोखिम स्कोर {score}/100 ({category}) है और {len(flags)} चेतावनी बिंदु मिले हैं। "
            f"अनुमानित उचित बाज़ार मूल्य ₹{valuation['fair_range_low']:,}–₹{valuation['fair_range_high']:,} है (पूछी गई कीमत ₹{car['asking_price']:,})। "
            f"पहले साल के संभावित रखरखाव के लिए ₹{h1_range[0]:,}–₹{h1_range[1]:,} का बजट रखें और टोकन देने से पहले RC, बीमा व मैकेनिक जांच अवश्य कराएं।"
        )
    else:
        summary_hi = (
            f"यह {year} {model} हमारे प्रशिक्षित डेटासेट से बाहर है, इसलिए उचित बाज़ार कीमत का सटीक अनुमान उपलब्ध नहीं है। "
            f"नियम-आधारित जांच में स्कोर {score}/100 मिला है। खरीदने से पहले स्वतंत्र वर्कशॉप और Parivahan RC जांच अवश्य करें।"
        )

    return {
        "human_summary": summary_en,
        "human_summary_hi": summary_hi,
        "log": "Agent 5 (Advisor AI): Plain-language English & Hindi guidance generated.",
    }


def run_multi_agent_analysis(car: Dict[str, Any], annual_km: int = 12000) -> Dict[str, Any]:
    start_time = time.time()
    activity_log: List[str] = []

    # Normalize year field compatibility
    if "manufacturing_year" not in car and "year" in car:
        car["manufacturing_year"] = car["year"]
    if "year" not in car and "manufacturing_year" in car:
        car["year"] = car["manufacturing_year"]

    # Step 1: Spec & Truth Gatekeeper
    g_res = agent1_gatekeeper(car)
    activity_log.extend(g_res["logs"])
    if not g_res["passed"]:
        elapsed = int((time.time() - start_time) * 1000)
        return {
            "blocked": True,
            "block_reasons": g_res["errors"],
            "activity_log": activity_log,
            "execution_time_ms": max(5, elapsed),
        }

    # Step 2: Legal Sandbox (VAHAN / NCRB Demo)
    l_res = agent2_legal(car)
    activity_log.append(l_res["log"])
    if l_res["blocked"]:
        elapsed = int((time.time() - start_time) * 1000)
        return {
            "blocked": True,
            "block_reasons": [l_res["block_reason"]],
            "activity_log": activity_log,
            "execution_time_ms": max(5, elapsed),
        }

    catalog_entry = CAR_CATALOG.get(car.get("model", ""), {})

    # Step 3A: ML Fair-Price Valuation
    valuation = PRICE_PREDICTOR.predict(car, CAR_CATALOG)
    fair_mid = valuation.get("estimated_fair_price") or int(car.get("asking_price", 500000))
    activity_log.append(
        f"Agent 3 (ML Valuation): {valuation.get('model_used')} — Confidence: {valuation.get('confidence')}."
    )

    # Step 3B: Maintenance & TCO Projection
    maintenance = calculate_maintenance_and_tco(
        car,
        catalog_entry or {"parts_cost_index": 1.1, "avg_mileage_kmpl": 17.0, "service_interval_km": 10000},
        fair_mid,
        annual_km=annual_km,
    )
    maint_1yr_mid = maintenance["horizons"]["1_year"]["midpoint_inr"]

    # Step 3C & 4: Hybrid Red-Flag Detection + 0-100 Risk Score
    risk_result = detect_red_flags_and_score(
        car=car,
        catalog_entry=catalog_entry,
        valuation=valuation,
        vahan_record=l_res.get("vahan_record"),
        maintenance_1yr_mid=maint_1yr_mid,
    )
    activity_log.append(
        f"Agent 4 (Risk & History Auditor): Scored {risk_result['risk_score']}/100 ({risk_result['risk_category']}) with {len(risk_result['flags'])} flag(s)."
    )

    # Negotiation Plan
    negotiation = build_negotiation_plan(
        car=car,
        valuation=valuation,
        risk_result=risk_result,
        maintenance=maintenance,
        vahan_record=l_res.get("vahan_record"),
    )

    # Comparable Historical Sample Listings
    comparisons = get_comparable_listings(
        car.get("model", ""),
        int(car.get("manufacturing_year") or 2020),
        car.get("city", ""),
    )

    # Step 5: Empathy Advisor
    a_res = agent5_advisor(car, valuation, risk_result, maintenance)
    activity_log.append(a_res["log"])

    component_health = calculate_component_health(car)
    elapsed = int((time.time() - start_time) * 1000)

    fair_range = (
        [valuation["fair_range_low"], valuation["fair_range_high"]]
        if valuation.get("supported")
        else [0, 0]
    )

    return {
        "blocked": False,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "verdict": risk_result["verdict"],
        "health_score": risk_result["risk_score"],
        "risk_assessment": risk_result,
        "valuation": valuation,
        "fair_price_range": fair_range,
        "est_first_year_maintenance": maint_1yr_mid,
        "avg_mileage_kmpl": (catalog_entry or {}).get("avg_mileage_kmpl", 17.5),
        "maintenance": maintenance,
        "negotiation": negotiation,
        "market_comparisons": comparisons,
        "human_summary": a_res["human_summary"],
        "human_summary_hi": a_res["human_summary_hi"],
        "flags": risk_result["flags"],
        "component_health": component_health,
        "vahan_sandbox": {
            "is_simulated": True,
            "matched": l_res.get("vahan_record") is not None,
            "record": l_res.get("vahan_record"),
            "disclaimer": "Demo VAHAN/NCRB lookup uses offline sample data only. Always verify RC, hypothecation & challans on official parivahan.gov.in.",
        },
        "data_provenance": {
            "observed_inputs": {
                "model": car.get("model"),
                "variant": car.get("variant") or "Not specified",
                "manufacturing_year": car.get("manufacturing_year"),
                "registration_year": car.get("registration_year") or car.get("manufacturing_year"),
                "odometer_km": car.get("odometer_km"),
                "asking_price": car.get("asking_price"),
                "city": car.get("city") or "Delhi",
            },
            "ml_prediction": valuation.get("model_used"),
            "rule_engine": "13-check deterministic automotive audit + 7-pillar heuristic scoring",
            "unknown_information": risk_result["unknown_factors"],
        },
        "activity_log": activity_log,
        "execution_time_ms": max(8, elapsed),
    }
