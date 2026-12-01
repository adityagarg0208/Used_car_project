"""
CarTruth — FastAPI Backend Server & Security Layer
===================================================
Provides REST APIs for:
- Vehicle reality-check analysis (/api/analyze)
- ML fair-price estimation (/api/predict-price)
- Maintenance & TCO simulation (/api/maintenance-tco)
- Multi-vehicle side-by-side comparison (/api/compare)
- Grounded AI buyer assistant (/api/assistant)
- Verified Garage & Monotonic Odometer Ledger (/api/cars, /api/cars/{id}/service)
- Saved reports (/api/reports)
- Catalog, model evaluation metrics & sample market benchmarks

Security controls implemented:
- Strict Pydantic v2 validation & bounds checking
- Input HTML/XSS sanitization
- Parameterized SQLite queries (zero SQL injection)
- Sliding-window IP rate limiting
- Security response headers & configurable CORS allowlist
- SHA-256 checksum verification before loading ML model bundle
"""

import html
import json
import os
import re
import time
from collections import defaultdict
from datetime import datetime
from typing import Any, Dict, List, Optional

import uvicorn
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from agents_engine import (
    CAR_CATALOG,
    PRICE_PREDICTOR,
    get_comparable_listings,
    run_multi_agent_analysis,
)
from assistant_engine import answer_buyer_question
from database import (
    append_service_record_monotonic,
    create_listing,
    get_all_listings,
    init_db,
    list_saved_reports,
    save_report,
)
from maintenance_engine import calculate_maintenance_and_tco

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")
os.makedirs(STATIC_DIR, exist_ok=True)

init_db()

app = FastAPI(
    title="CarTruth API — Know the Car Before You Buy",
    description="Explainable AI used-car valuation, red-flag detection, maintenance/TCO forecasting, and monotonic odometer ledger.",
    version="3.0.0",
)

# ── Security: Restricted CORS Allowlist ──────────────────────────────────────
raw_origins = os.getenv(
    "CARTRUTH_ALLOWED_ORIGINS",
    "http://127.0.0.1:8000,http://localhost:8000,http://127.0.0.1:3000,http://localhost:3000",
)
ALLOWED_ORIGINS = [o.strip() for o in raw_origins.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Accept"],
)

# ── Security: In-Memory Sliding Window Rate Limiter & Headers ────────────────
_RATE_WINDOW_SEC = 60
_RATE_MAX_REQUESTS = int(os.getenv("CARTRUTH_RATE_LIMIT_PER_MIN", "180"))
_rate_buckets: Dict[str, List[float]] = defaultdict(list)


@app.middleware("http")
async def security_and_rate_limit_middleware(request: Request, call_next):
    client_ip = request.client.host if request.client else "unknown"
    now = time.time()
    bucket = [t for t in _rate_buckets[client_ip] if now - t < _RATE_WINDOW_SEC]
    if len(bucket) >= _RATE_MAX_REQUESTS:
        return JSONResponse(
            status_code=429,
            content={"detail": "Rate limit exceeded. Please wait a moment before retrying."},
        )
    bucket.append(now)
    _rate_buckets[client_ip] = bucket

    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


# ── Helper Sanitization ──────────────────────────────────────────────────────
def clean_text(val: str, max_len: int = 300) -> str:
    txt = str(val or "").strip()[:max_len]
    return html.escape(txt, quote=True)


# ── Pydantic Request Schemas ─────────────────────────────────────────────────
class ServiceRecord(BaseModel):
    date: str = Field(..., min_length=4, max_length=20)
    km: int = Field(..., ge=0, le=1000000)
    work: str = Field(..., min_length=2, max_length=200)
    bill_verified: bool = False

    @field_validator("work")
    @classmethod
    def sanitize_work(cls, v: str) -> str:
        return clean_text(v, 200)


class CarInput(BaseModel):
    reg_number: str = Field(default="", max_length=20)
    model: str = Field(..., min_length=2, max_length=80)
    variant: str = Field(default="", max_length=80)
    year: int = Field(..., ge=1995, le=2027)
    registration_year: Optional[int] = Field(default=None, ge=1995, le=2027)
    fuel: str = Field(..., min_length=2, max_length=20)
    transmission: str = Field(..., min_length=2, max_length=20)
    engine_cc: Optional[int] = Field(default=None, ge=500, le=6500)
    odometer_km: int = Field(..., ge=0, le=1000000)
    owners: int = Field(..., ge=1, le=15)
    city: str = Field(default="Delhi", max_length=40)
    exterior_condition: str = Field(default="Good", max_length=20)
    interior_condition: str = Field(default="Good", max_length=20)
    accidents: Optional[int] = Field(default=0, ge=0, le=20)
    service_history_status: str = Field(default="Full", max_length=20)
    insurance_status: str = Field(default="Valid", max_length=20)
    seller_type: str = Field(default="Individual", max_length=30)
    asking_price: int = Field(..., gt=0, le=100000000)
    annual_km: int = Field(default=12000, ge=1000, le=80000)
    description: str = Field(default="", max_length=500)
    service_history: Optional[List[ServiceRecord]] = []

    @field_validator("reg_number")
    @classmethod
    def sanitize_reg(cls, v: str) -> str:
        return re.sub(r"[^A-Za-z0-9]", "", str(v or "").upper())[:16]

    @field_validator("description")
    @classmethod
    def sanitize_desc(cls, v: str) -> str:
        return clean_text(v, 500)


class PriceEstimateInput(BaseModel):
    model: str = Field(..., min_length=2, max_length=80)
    variant: str = Field(default="", max_length=80)
    year: int = Field(..., ge=1995, le=2027)
    registration_year: Optional[int] = Field(default=None, ge=1995, le=2027)
    fuel: str = Field(..., min_length=2, max_length=20)
    transmission: str = Field(..., min_length=2, max_length=20)
    odometer_km: int = Field(..., ge=0, le=1000000)
    owners: int = Field(..., ge=1, le=15)
    city: str = Field(default="Delhi", max_length=40)
    exterior_condition: str = Field(default="Good", max_length=20)
    interior_condition: str = Field(default="Good", max_length=20)
    accidents: int = Field(default=0, ge=0, le=20)
    service_ok: int = Field(default=1, ge=0, le=1)
    insurance_status: str = Field(default="Valid", max_length=20)
    seller_type: str = Field(default="Individual", max_length=30)
    asking_price: int = Field(default=0, ge=0, le=100000000)


class MaintenanceCalcInput(BaseModel):
    model: str = Field(..., min_length=2, max_length=80)
    year: int = Field(..., ge=1995, le=2027)
    fuel: str = Field(default="Petrol", max_length=20)
    transmission: str = Field(default="Manual", max_length=20)
    odometer_km: int = Field(..., ge=0, le=1000000)
    asking_price: int = Field(..., gt=0, le=100000000)
    exterior_condition: str = Field(default="Good", max_length=20)
    interior_condition: str = Field(default="Good", max_length=20)
    annual_km: int = Field(default=12000, ge=1000, le=80000)


class CompareRequest(BaseModel):
    vehicles: List[CarInput] = Field(..., min_length=2, max_length=3)
    priority: str = Field(default="balanced", max_length=30)


class AssistantRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=500)
    lang: str = Field(default="en", max_length=10)
    analysis_context: Optional[Dict[str, Any]] = None


class SaveReportRequest(BaseModel):
    report_uid: str = Field(..., min_length=3, max_length=60)
    title: str = Field(..., min_length=2, max_length=120)
    reg_number: str = Field(default="", max_length=20)
    model_key: str = Field(..., min_length=2, max_length=80)
    asking_price: int = Field(..., ge=0)
    risk_score: int = Field(..., ge=0, le=100)
    payload: Dict[str, Any]


# ── Static Frontend Serving ──────────────────────────────────────────────────
if os.path.isdir(STATIC_DIR):
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
def serve_frontend():
    index_path = os.path.join(BASE_DIR, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return JSONResponse({"status": "CarTruth API Online", "docs": "/docs"})


# ── Health & Metadata Endpoints ──────────────────────────────────────────────
@app.get("/api/health")
def get_system_health():
    listings = get_all_listings()
    return {
        "status": "HEALTHY",
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "ml_model_loaded": PRICE_PREDICTOR.bundle is not None,
        "ml_integrity_verified": PRICE_PREDICTOR.integrity_verified,
        "ml_model_name": PRICE_PREDICTOR.bundle.get("best_model_name") if PRICE_PREDICTOR.bundle else None,
        "catalog_models_count": len(CAR_CATALOG),
        "verified_listings_count": len(listings),
        "agents_online": [
            {"agent": 1, "name": "Spec & Truth Gatekeeper", "status": "ACTIVE"},
            {"agent": 2, "name": "Legal Sandbox (VAHAN Demo)", "status": "ACTIVE"},
            {"agent": 3, "name": "ML Fair-Price & Risk Analyst", "status": "ACTIVE"},
            {"agent": 4, "name": "Service History & Odometer Auditor", "status": "ACTIVE"},
            {"agent": 5, "name": "Plain-Language Empathy Advisor", "status": "ACTIVE"},
        ],
    }


@app.get("/api/catalog")
def get_catalog():
    return CAR_CATALOG


@app.get("/api/model-metrics")
def get_model_metrics():
    if not PRICE_PREDICTOR.eval_data:
        raise HTTPException(status_code=404, detail="Model evaluation report not found.")
    return PRICE_PREDICTOR.eval_data


@app.get("/api/market-comparisons")
def market_comparisons(model: str = Query(..., max_length=80), year: int = Query(2020, ge=1995, le=2027), city: str = Query("", max_length=40)):
    return get_comparable_listings(model, year, city)


# ── Core Analysis, ML Valuation, Maintenance, Comparison & Assistant ─────────
@app.post("/api/analyze")
def analyze_car(car: CarInput):
    car_dict = car.model_dump()
    car_dict["manufacturing_year"] = car.year
    car_dict["registration_year"] = car.registration_year or car.year
    return run_multi_agent_analysis(car_dict, annual_km=car.annual_km)


@app.post("/api/predict-price")
def predict_price(inp: PriceEstimateInput):
    car_dict = inp.model_dump()
    car_dict["manufacturing_year"] = inp.year
    car_dict["registration_year"] = inp.registration_year or inp.year
    car_dict["service_history_status"] = "Full" if inp.service_ok == 1 else "Missing"
    res = PRICE_PREDICTOR.predict(car_dict, CAR_CATALOG)
    # Keep legacy keys `estimated_price`, `confidence`, `model_used` for compatibility
    return {
        "estimated_price": res["estimated_fair_price"],
        **res,
    }


@app.post("/api/maintenance-tco")
def calculate_maintenance(inp: MaintenanceCalcInput):
    cat = CAR_CATALOG.get(inp.model, {"parts_cost_index": 1.1, "avg_mileage_kmpl": 17.0, "service_interval_km": 10000})
    car_dict = inp.model_dump()
    car_dict["manufacturing_year"] = inp.year
    val = PRICE_PREDICTOR.predict(car_dict, CAR_CATALOG)
    fair_mid = val.get("estimated_fair_price") or inp.asking_price
    return calculate_maintenance_and_tco(car_dict, cat, fair_mid, annual_km=inp.annual_km)


@app.post("/api/compare")
def compare_vehicles(req: CompareRequest):
    analyses = []
    for v in req.vehicles:
        d = v.model_dump()
        d["manufacturing_year"] = v.year
        d["registration_year"] = v.registration_year or v.year
        res = run_multi_agent_analysis(d, annual_km=v.annual_km)
        analyses.append({"car": d, "analysis": res})

    valid = [a for a in analyses if not a["analysis"].get("blocked") and a["analysis"].get("valuation", {}).get("supported")]
    recommendation = None
    if len(valid) == len(analyses):
        # Score based on user priority without claiming a universal winner if data is incomplete
        has_unknowns = any(len(a["analysis"]["risk_assessment"]["unknown_factors"]) > 1 for a in valid)
        pri = req.priority.lower()

        def score_fn(item):
            an = item["analysis"]
            r_score = an["risk_assessment"]["risk_score"]
            tco_3 = an["maintenance"]["tco"]["3_year"]["net_ownership_cost_inr"]
            maint_1 = an["maintenance"]["horizons"]["1_year"]["midpoint_inr"]
            price_diff_pct = an["valuation"].get("price_diff_pct") or 0
            if pri == "lowest_maintenance":
                return -maint_1 + r_score * 50
            if pri == "lowest_tco":
                return -tco_3 + r_score * 100
            if pri == "lowest_risk":
                return r_score * 10 - maint_1 * 0.001
            # balanced value for money
            return r_score * 1.5 - price_diff_pct * 1.2 - (maint_1 / 2500.0)

        best = max(valid, key=score_fn)
        recommendation = {
            "priority": req.priority,
            "best_fit_label": f"{best['car']['year']} {best['car']['model']}",
            "incomplete_data_caveat": has_unknowns,
            "explanation": (
                f"Based on your '{req.priority}' priority, {best['car']['year']} {best['car']['model']} ranks strongest "
                f"(Risk Score {best['analysis']['risk_assessment']['risk_score']}/100, "
                f"3-Yr Est. Net Ownership Cost ₹{best['analysis']['maintenance']['tco']['3_year']['net_ownership_cost_inr']:,}). "
                + ("Note: Some vehicles have unverified/unknown fields, so physical inspection could change the ranking." if has_unknowns else "")
            ),
        }
    else:
        recommendation = {
            "priority": req.priority,
            "best_fit_label": None,
            "incomplete_data_caveat": True,
            "explanation": "Cannot declare an overall recommendation because one or more vehicles failed specification checks or lack training data coverage.",
        }

    return {"vehicles": analyses, "recommendation": recommendation}


@app.post("/api/assistant")
def ai_assistant(req: AssistantRequest):
    return answer_buyer_question(req.question, req.analysis_context, lang=req.lang)


# ── Verified Garage & Append-Only Service Ledger ─────────────────────────────
@app.get("/api/cars")
def get_all_cars():
    return get_all_listings()


@app.post("/api/cars")
def publish_car(car: CarInput):
    car_dict = car.model_dump()
    car_dict["manufacturing_year"] = car.year
    car_dict["registration_year"] = car.registration_year or car.year
    report = run_multi_agent_analysis(car_dict, annual_km=car.annual_km)

    if report.get("blocked"):
        return {"published": False, "report": report}

    car_id = create_listing(car_dict, report)
    return {"published": True, "id": car_id, "report": report}


@app.post("/api/cars/{car_id}/service")
def add_service_record(car_id: int, record: ServiceRecord):
    res = append_service_record_monotonic(
        listing_id=car_id,
        service_date=record.date,
        km=record.km,
        work=record.work,
        bill_verified=record.bill_verified,
        reanalyze_fn=run_multi_agent_analysis,
    )
    if not res["found"]:
        raise HTTPException(status_code=404, detail="Car listing not found.")
    if res.get("rollback_blocked"):
        raise HTTPException(
            status_code=400,
            detail=(
                f"Odometer Rollback Violation Blocked: New reading ({record.km:,} km) "
                f"cannot be lower than previously certified reading ({res['locked_km']:,} km)."
            ),
        )
    return {"updated": True, "car_id": car_id, "new_report": res["new_report"]}


# ── Saved Buyer Reports ──────────────────────────────────────────────────────
@app.get("/api/reports")
def get_reports():
    return list_saved_reports()


@app.post("/api/reports")
def create_report(req: SaveReportRequest):
    save_report(
        report_uid=clean_text(req.report_uid, 60),
        title=clean_text(req.title, 120),
        reg_number=clean_text(req.reg_number, 20),
        model_key=clean_text(req.model_key, 80),
        asking_price=req.asking_price,
        risk_score=req.risk_score,
        payload=req.payload,
    )
    return {"saved": True, "report_uid": req.report_uid}


if __name__ == "__main__":
    print("\n" + "=" * 65)
    print("🚀 CarTruth Backend Starting on http://127.0.0.1:8000")
    print("📖 API Documentation at: http://127.0.0.1:8000/docs")
    print("=" * 65 + "\n")
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
