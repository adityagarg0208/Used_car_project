"""
CarTruth — Smart Buyer Negotiation Assistant
=============================================
Generates a practical, evidence-backed negotiation plan based on:
- ML fair market estimate & 80% uncertainty range
- Detected red flags & missing disclosures
- Projected 1st-year maintenance & immediate repairs (e.g., expired insurance, challans)
"""

from typing import Any, Dict, List


def build_negotiation_plan(
    car: Dict[str, Any],
    valuation: Dict[str, Any],
    risk_result: Dict[str, Any],
    maintenance: Dict[str, Any],
    vahan_record: Dict[str, Any] = None,
) -> Dict[str, Any]:
    asking = int(car.get("asking_price", 0))
    model_name = car.get("model", "Car")
    year = car.get("manufacturing_year") or car.get("year") or 2020
    flags = risk_result.get("flags", [])
    h1 = maintenance.get("horizons", {}).get("1_year", {})
    maint_1yr_mid = int(h1.get("midpoint_inr", 10000))

    if not valuation.get("supported"):
        return {
            "available": False,
            "reason": "Vehicle is outside CarTruth's trained valuation catalog; obtain an independent physical valuation before negotiating.",
            "questions_for_seller": [
                "Can you share authorized dealership service invoices for the last 3 years?",
                "Are there any active bank loans (hypothecation) or pending e-challans?",
            ],
            "inspection_requirements": [
                "Independent multi-point lift inspection",
                "Parivahan RC & hypothecation verification",
            ],
        }

    fair_mid = int(valuation["estimated_fair_price"])
    fair_low = int(valuation["fair_range_low"])
    fair_high = int(valuation["fair_range_high"])

    # Deduct quantifiable upcoming burdens (pending challans, expired insurance, immediate repairs)
    deduction = 0
    leverage_points: List[str] = []

    if vahan_record and vahan_record.get("pending_challans", 0) > 0:
        ch = int(vahan_record["pending_challans"])
        deduction += ch
        leverage_points.append(f"₹{ch:,} in unpaid e-challans to be cleared or deducted.")

    if str(car.get("insurance_status", "")).lower() == "expired":
        deduction += 12000
        leverage_points.append("Expired insurance (~₹10,000–₹18,000 immediate renewal + inspection cost).")

    if any(f["code"] == "MAJOR_SERVICE_MILESTONE" for f in flags):
        deduction += 20000
        leverage_points.append(
            f"Upcoming milestone wear-and-tear items (1st-year maintenance projected at ₹{h1['total_maintenance_range'][0]:,}–₹{h1['total_maintenance_range'][1]:,})."
        )
    elif maint_1yr_mid >= 25000:
        deduction += int(maint_1yr_mid * 0.35)
        leverage_points.append(f"Projected 1st-year maintenance of ₹{maint_1yr_mid:,} midpoint.")

    if str(car.get("service_history_status", "")).lower() == "missing":
        deduction += 10000
        leverage_points.append("Missing service records requiring immediate fluid/filter baseline service.")

    if not leverage_points:
        leverage_points.append(
            f"Projected 1st-year routine maintenance (₹{h1['total_maintenance_range'][0]:,}–₹{h1['total_maintenance_range'][1]:,}) and RC transfer expenses."
        )

    opening_offer = max(50000, int(round((fair_low * 0.94 - deduction * 0.6), -3)))
    target_low = max(opening_offer + 5000, int(round((fair_low - deduction * 0.4), -3)))
    target_high = max(target_low + 10000, int(round((fair_mid - deduction * 0.25), -3)))
    max_recommended = max(target_high, int(round(fair_high * 0.98 - deduction * 0.2, -3)))

    # Keep offers sensible relative to asking if car is already fairly/underpriced
    if asking > 0 and asking < fair_low:
        opening_offer = max(50000, int(round(asking * 0.92, -3)))
        target_low = max(opening_offer, int(round(asking * 0.95, -3)))
        target_high = asking

    questions = [
        "Are you the registered owner on the RC Smart Card, and is the vehicle free of any bank hypothecation (Form 35 / NOC)?",
        "Can you share the authorized service centre DMS printout or physical GST workshop bills showing odometer dates?",
        "Has the car had any insurance claims, flood exposure, or panel repainting?",
        "When were the tyres, battery, brake pads, and clutch (if manual) last replaced?",
    ]
    if any(f["code"] == "ODOMETER_IMPLAUSIBLY_LOW" for f in flags):
        questions.insert(0, "The odometer reading is quite low for the car's age—do service invoices confirm year-by-year mileage progression?")
    if vahan_record and vahan_record.get("active_loan"):
        questions.insert(0, "VAHAN records indicate an active loan—will you provide the Bank NOC and signed Form 35 before transfer?")

    inspection_reqs = [
        "Verify engine & chassis number against the physical RC Smart Card.",
        "Confirm RC, hypothecation, PUC & insurance on Parivahan / mParivahan.",
        "Complete a 15-minute cold-start + highway test drive checking clutch bite, steering alignment & AC cooling.",
    ]
    if any(f["severity_level"] in ("HIGH", "CRITICAL") for f in flags):
        inspection_reqs.insert(0, "Mandatory independent workshop lift + OBD-II diagnostic scan before paying any advance.")

    polite_msg_en = (
        f"Hello, I'm genuinely interested in your {year} {model_name}. "
        f"Based on market benchmarks for comparable {year} models and upcoming routine maintenance "
        f"(around ₹{h1['total_maintenance_range'][0]:,}–₹{h1['total_maintenance_range'][1]:,} in the first year), "
        f"my budget after inspection and document verification is around ₹{opening_offer:,}–₹{target_high:,}. "
        f"Could you share the service records and confirm RC/insurance details so we can arrange a physical inspection?"
    )

    polite_msg_hi = (
        f"नमस्ते, मुझे आपकी {year} {model_name} में वास्तविक रुचि है। "
        f"इसी मॉडल के बाज़ार मूल्य और पहले साल के संभावित रखरखाव खर्च "
        f"(लगभग ₹{h1['total_maintenance_range'][0]:,}–₹{h1['total_maintenance_range'][1]:,}) को देखते हुए, "
        f"निरीक्षण और दस्तावेज़ जांच के बाद मेरा प्रस्ताव ₹{opening_offer:,} से ₹{target_high:,} के बीच है। "
        f"क्या आप सर्विस रिकॉर्ड और RC/बीमा विवरण साझा कर सकते हैं ताकि हम टेस्ट ड्राइव तय कर सकें?"
    )

    return {
        "available": True,
        "opening_offer_inr": opening_offer,
        "suggested_range_inr": [target_low, target_high],
        "max_recommended_price_inr": max_recommended,
        "assumption_note": "Assumes clear title (no pending loan/challans) and satisfactory independent physical inspection.",
        "maintenance_leverage": leverage_points,
        "questions_for_seller": questions,
        "inspection_requirements": inspection_reqs,
        "message_to_seller_en": polite_msg_en,
        "message_to_seller_hi": polite_msg_hi,
    }
