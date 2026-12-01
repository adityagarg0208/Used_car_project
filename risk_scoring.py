"""
CarTruth — Hybrid Red-Flag Detector & Transparent 0–100 Risk Scoring Engine
===========================================================================
Combines deterministic domain rules with ML pricing anomaly detection.

Important Integrity Rules:
1. Never present suspicious patterns as confirmed fraud or confirmed tampering.
2. Never claim to detect accidents/tampering without supporting evidence.
3. Missing information is recorded as UNCERTAINTY, not automatic fraud or safety.
4. Risk categories (85-100, 70-84, 50-69, 0-49) are transparent heuristic bands,
   not scientifically validated probabilities or safety guarantees.
"""

from typing import Any, Dict, List


SEVERITY_ORDER = {"CRITICAL": 0, "HIGH": 1, "MODERATE": 2, "LOW": 3}

# Configurable scoring weights (sum = 100)
RISK_WEIGHTS = {
    "pricing_fairness": 20,
    "mileage_plausibility": 18,
    "vehicle_condition": 16,
    "ownership_history": 12,
    "service_history": 12,
    "document_legal": 12,
    "maintenance_burden": 10,
}


def _flag(
    code: str,
    severity: str,
    title: str,
    title_hi: str,
    what_unusual: str,
    why_matters: str,
    supporting_evidence: str,
    what_to_verify: str,
    recommended_action: str,
    what_unusual_hi: str = "",
) -> Dict[str, Any]:
    # Preserve backward-compatible `severity` / `title` / `reason` keys alongside rich 5-part structure
    legacy_sev = "RED" if severity in ("CRITICAL", "HIGH") else "YELLOW"
    return {
        "code": code,
        "severity_level": severity,  # LOW | MODERATE | HIGH | CRITICAL
        "severity": legacy_sev,      # RED | YELLOW for legacy UI compatibility
        "title": title,
        "title_hi": title_hi,
        "reason": f"{what_unusual} {why_matters}",
        "what_unusual": what_unusual,
        "what_unusual_hi": what_unusual_hi or what_unusual,
        "why_matters": why_matters,
        "supporting_evidence": supporting_evidence,
        "what_to_verify": what_to_verify,
        "recommended_action": recommended_action,
    }


def detect_red_flags_and_score(
    car: Dict[str, Any],
    catalog_entry: Dict[str, Any],
    valuation: Dict[str, Any],
    vahan_record: Dict[str, Any] = None,
    maintenance_1yr_mid: int = 10000,
) -> Dict[str, Any]:
    """
    Runs 13+ explainable checks and computes the transparent 7-factor 0–100 Risk Score.
    """
    current_year = 2026
    mfg_year = int(car.get("manufacturing_year") or car.get("year") or 2020)
    reg_year = int(car.get("registration_year") or mfg_year)
    age = max(1, current_year - mfg_year)
    km = max(0, int(car.get("odometer_km", 0)))
    owners = max(1, int(car.get("owners", 1)))
    asking = max(0, int(car.get("asking_price", 0)))
    fuel = car.get("fuel", "Petrol")
    city = str(car.get("city") or "Delhi")
    ext_cond = str(car.get("exterior_condition") or "Unknown")
    int_cond = str(car.get("interior_condition") or "Unknown")
    accidents = car.get("accidents")  # May be None / unknown
    svc_status = str(car.get("service_history_status") or "Unknown")
    ins_status = str(car.get("insurance_status") or "Unknown")
    seller_type = str(car.get("seller_type") or "Unknown")
    desc = str(car.get("description") or "").lower()
    service_entries = car.get("service_history") or []
    parts_avail = catalog_entry.get("parts_availability", "Moderate") if catalog_entry else "Moderate"

    flags: List[Dict[str, Any]] = []
    unknown_factors: List[str] = []

    # ── 1 & 2. Pricing Anomalies ─────────────────────────────────────────────
    fair_mid = valuation.get("estimated_fair_price")
    fair_low = valuation.get("fair_range_low")
    fair_high = valuation.get("fair_range_high")
    pricing_pts = RISK_WEIGHTS["pricing_fairness"]

    if fair_mid and asking > 0:
        if asking < fair_low * 0.78:
            pricing_pts = 4
            flags.append(
                _flag(
                    "PRICE_SUSPICIOUSLY_LOW",
                    "HIGH",
                    "Unusually Low Asking Price (Below Typical Market Floor)",
                    "असामान्य रूप से कम कीमत",
                    f"The asking price (₹{asking:,}) is more than 22% below the lower market bound (₹{fair_low:,}–₹{fair_high:,}).",
                    "Deeply discounted listings can sometimes conceal flood exposure, major accident repairs, or unresolved title/loan issues.",
                    f"ML valuation estimate: ₹{fair_mid:,} (80% market range ₹{fair_low:,}–₹{fair_high:,}).",
                    "Inspect under-carpet floorpan, boot spare-wheel well for silt/rust, panel weld seams, and original RC hypothecation.",
                    "Do not pay a cash advance before an independent mechanic lift inspection and document verification.",
                    f"पूछी गई कीमत (₹{asking:,}) अनुमानित बाज़ार रेंज (₹{fair_low:,}–₹{fair_high:,}) से काफी कम है।",
                )
            )
        elif asking < fair_low * 0.90:
            pricing_pts = 14
            flags.append(
                _flag(
                    "PRICE_BELOW_RANGE",
                    "LOW",
                    "Below-Average Asking Price",
                    "बाज़ार मूल्य से कम कीमत",
                    f"Asking price (₹{asking:,}) sits below the typical lower bound (₹{fair_low:,}).",
                    "While it could be an urgent genuine sale, verify there are no undisclosed mechanical faults or pending dues.",
                    f"ML fair estimate: ₹{fair_mid:,}; asking is ₹{fair_mid - asking:,} below midpoint.",
                    "Ask why the seller is pricing below market and verify pending challans/insurance.",
                    "Verify paperwork and inspect thoroughly before celebrating a bargain.",
                )
            )
        elif asking > fair_high * 1.15:
            pricing_pts = 6
            flags.append(
                _flag(
                    "PRICE_EXCESSIVE",
                    "HIGH",
                    "Excessive Asking Price Above Market Range",
                    "बाज़ार मूल्य से काफी अधिक कीमत",
                    f"Asking price (₹{asking:,}) exceeds the upper market range (₹{fair_low:,}–₹{fair_high:,}) by over 15%.",
                    "Overpaying locks in immediate depreciation loss that you will not recover on resale.",
                    f"ML fair value midpoint is ₹{fair_mid:,}; premium is ₹{asking - fair_mid:,}.",
                    "Check whether genuine OEM warranty or newly replaced tyres/insurance justify any premium.",
                    f"Anchor negotiation within ₹{valuation.get('recommended_negotiation_range', [fair_low, fair_mid])[0]:,}–₹{fair_mid:,} or compare alternatives.",
                    f"पूछी गई कीमत (₹{asking:,}) उचित बाज़ार मूल्य (₹{fair_mid:,}) से काफी अधिक है।",
                )
            )
        elif asking > fair_high:
            pricing_pts = 14
            flags.append(
                _flag(
                    "PRICE_SLIGHTLY_HIGH",
                    "MODERATE",
                    "Asking Price Above Typical Upper Bound",
                    "थोड़ी अधिक कीमत",
                    f"Asking price (₹{asking:,}) sits above the upper 80% market bound (₹{fair_high:,}).",
                    "Indian used-car listings often include a 5%–10% negotiation cushion.",
                    f"Asking is {valuation.get('price_diff_pct', 0)}% above ML midpoint (₹{fair_mid:,}).",
                    "Compare comparable listings and note upcoming service expenses as leverage.",
                    "Negotiate toward the ML midpoint before finalizing.",
                )
            )
    else:
        pricing_pts = 12
        unknown_factors.append("Fair price comparison uncertain (unsupported vehicle or missing asking price).")

    # ── 3, 4 & 5. Mileage Plausibility & Odometer Consistency ────────────────
    mileage_pts = RISK_WEIGHTS["mileage_plausibility"]
    expected_annual = 13500 if fuel == "Diesel" else 9500
    expected_typical = age * expected_annual
    km_per_year = km / age

    if age >= 3 and km < expected_typical * 0.38:
        mileage_pts = 4
        flags.append(
            _flag(
                "ODOMETER_IMPLAUSIBLY_LOW",
                "HIGH",
                "Implausibly Low Mileage for Vehicle Age (Needs Verification)",
                "उम्र के हिसाब से असामान्य रूप से कम किलोमीटर",
                f"Odometer reads {km:,} km ({int(km_per_year):,} km/yr) on a {age}-year-old {fuel} vehicle.",
                "Unusually low mileage can indicate genuine sparse usage, OR possible odometer tampering—verify before relying on low-km pricing.",
                f"Comparable {age}-year-old {fuel} cars in India typically log ~{expected_typical:,} km (alert threshold < {int(expected_typical * 0.38):,} km).",
                "Request authorized dealership service history showing date-stamped km readings, and inspect pedal rubber, steering wheel wear, and tyre manufacturing date.",
                "Do not pay a low-mileage premium until service invoices corroborate steady odometer progression.",
                f"{age} साल पुरानी {fuel} कार के लिए {km:,} किमी बहुत कम है; सर्विस बिल से पुष्टि आवश्यक है।",
            )
        )
    elif km_per_year > 24000 or km > 150000:
        mileage_pts = 7
        flags.append(
            _flag(
                "ODOMETER_VERY_HIGH",
                "MODERATE",
                "Unusually High Mileage / Heavy Usage",
                "अत्यधिक उपयोग (उच्च किलोमीटर)",
                f"Vehicle has covered {km:,} km (~{int(km_per_year):,} km/year).",
                "High cumulative mileage accelerates wear on suspension, clutch/gearbox, injectors, and engine mounts—common in commercial/fleet usage.",
                f"Annual average of {int(km_per_year):,} km/yr exceeds typical private-use average (~{expected_annual:,} km/yr).",
                "Check RC fitness/permit history (private vs taxi conversion) and run a compression/diagnostic scan.",
                "Factor major wear-and-tear replacements into your budget and negotiate accordingly.",
            )
        )

    # Check odometer consistency across provided service history
    if len(service_entries) >= 2:
        sorted_by_date = sorted(service_entries, key=lambda s: str(s.get("date", "")))
        for i in range(1, len(sorted_by_date)):
            if int(sorted_by_date[i].get("km", 0)) < int(sorted_by_date[i - 1].get("km", 0)):
                mileage_pts = 0
                flags.append(
                    _flag(
                        "ODOMETER_LOG_REVERSAL",
                        "CRITICAL",
                        "Odometer Inconsistency in Service Records",
                        "सर्विस रिकॉर्ड में किलोमीटर की असंगति",
                        "A later-dated service entry shows a lower odometer reading than an earlier entry.",
                        "Decreasing odometer progression is a strong indicator of meter rollback or clerical data error.",
                        f"Earlier entry: {sorted_by_date[i-1].get('km'):,} km ({sorted_by_date[i-1].get('date')}) vs Later: {sorted_by_date[i].get('km'):,} km ({sorted_by_date[i].get('date')}).",
                        "Verify original OEM DMS workshop printout directly at an authorized service centre.",
                        "Treat reading as unverified and pause purchase until clarified with OEM records.",
                    )
                )
                break
        max_hist_km = max(int(s.get("km", 0)) for s in service_entries)
        if km < max_hist_km:
            mileage_pts = 0
            flags.append(
                _flag(
                    "ODOMETER_BELOW_RECORDED_SERVICE",
                    "CRITICAL",
                    "Current Odometer Below Historical Service Record",
                    "वर्तमान ओडोमीटर पिछले सर्विस रिकॉर्ड से कम है",
                    f"Declared odometer ({km:,} km) is lower than a historical service record ({max_hist_km:,} km).",
                    "An odometer cannot legitimately decrease unless the instrument cluster was replaced and documented.",
                    f"Service history records {max_hist_km:,} km while listing states {km:,} km.",
                    "Demand official cluster-replacement invoice or walk away.",
                    "Do not proceed without documented OEM explanation.",
                )
            )

    # ── 6. Date Consistency (Manufacturing vs Registration Year) ─────────────
    if reg_year < mfg_year:
        flags.append(
            _flag(
                "REG_BEFORE_MFG",
                "HIGH",
                "Inconsistent Manufacturing & Registration Dates",
                "निर्माण और पंजीकरण वर्ष में विरोधाभास",
                f"Registration year ({reg_year}) is earlier than manufacturing year ({mfg_year}).",
                "A car cannot legally be registered before it was manufactured; this indicates a listing error or RC discrepancy.",
                f"User input: manufacturing_year={mfg_year}, registration_year={reg_year}.",
                "Check the physical RC Smart Card and chassis VIN 10th-character manufacturing code.",
                "Clarify exact dates on the original RC before making any commitment.",
            )
        )
    elif reg_year - mfg_year >= 2:
        flags.append(
            _flag(
                "OLD_STOCK_LAG",
                "LOW",
                "Long Gap Between Manufacturing and Registration",
                "निर्माण और पंजीकरण में अंतर",
                f"Registered {reg_year - mfg_year} years after manufacture ({mfg_year} mfg vs {reg_year} reg).",
                "Vehicle may have been unsold dealer stock or a demo unit; resale value tracks manufacturing year more than registration year.",
                f"Gap of {reg_year - mfg_year} years between manufacturing and registration.",
                "Verify Form 21 sale invoice date and confirm valuation uses manufacturing year.",
                "Ensure you are not paying a premium based solely on the later registration year.",
            )
        )

    # ── 7. Vehicle Condition & Declared Accident History ─────────────────────
    cond_pts = RISK_WEIGHTS["vehicle_condition"]
    if ext_cond == "Unknown" or int_cond == "Unknown":
        cond_pts = 10
        unknown_factors.append("Exterior or interior physical condition not specified.")
    else:
        cond_map = {"Excellent": 16, "Good": 14, "Fair": 9, "Poor": 4}
        cond_pts = int(round(cond_map.get(ext_cond, 12) * 0.55 + cond_map.get(int_cond, 12) * 0.45))
        if ext_cond == "Poor" or int_cond == "Poor":
            flags.append(
                _flag(
                    "POOR_PHYSICAL_CONDITION",
                    "MODERATE",
                    "Poor Declared Exterior/Interior Condition",
                    "वाहन की बाहरी या आंतरिक स्थिति कमजोर",
                    f"Condition reported as Exterior: {ext_cond}, Interior: {int_cond}.",
                    "Poor cosmetics often correlate with deferred mechanical upkeep and expensive refurbishment.",
                    f"Declared condition inputs: exterior={ext_cond}, interior={int_cond}.",
                    "Inspect underbody rust, repaint mismatches, electrical switches, and seat/airbag integrity.",
                    "Get a repair estimate from a workshop before agreeing on price.",
                )
            )

    if accidents is None or str(accidents).lower() == "unknown":
        unknown_factors.append("Accident history is unknown / undisclosed.")
        cond_pts = min(cond_pts, 11)
    elif int(accidents) >= 2:
        cond_pts = max(2, cond_pts - 8)
        flags.append(
            _flag(
                "MULTIPLE_ACCIDENTS",
                "HIGH",
                f"Multiple Declared Accidents ({accidents})",
                f"एक से अधिक दुर्घटना इतिहास ({accidents})",
                f"Vehicle has {accidents} declared accident history entries.",
                "Repeated collisions raise the risk of chassis misalignment, airbag deployment/replacement, and lower resale demand.",
                f"User-declared accident count: {accidents}.",
                "Check insurance claim history (NCB status), apron/pillar welds, and wheel alignment report.",
                "Require a structural chassis inspection before proceeding.",
            )
        )
    elif int(accidents) == 1:
        cond_pts = max(4, cond_pts - 4)
        flags.append(
            _flag(
                "DECLARED_ACCIDENT",
                "MODERATE",
                "Declared Past Accident / Insurance Claim",
                "पिछली दुर्घटना का विवरण",
                "1 past accident or insurance claim has been declared.",
                "Minor bumper/panel repairs are common, whereas structural or airbag repairs materially affect safety and value.",
                "User-declared accident count: 1.",
                "Request workshop repair bill to verify whether damage was purely cosmetic or structural.",
                "Confirm airbag warning light self-test and straight-line tracking on test drive.",
            )
        )

    # ── 8. Ownership History ─────────────────────────────────────────────────
    owner_pts = RISK_WEIGHTS["ownership_history"]
    if owners >= 3 and age <= 5:
        owner_pts = 3
        flags.append(
            _flag(
                "HIGH_OWNER_CHURN",
                "HIGH",
                f"Frequent Ownership Changes ({owners} Owners in {age} Years)",
                f"कम समय में बार-बार मालिक बदलना ({owners} मालिक)",
                f"This {age}-year-old vehicle has already had {owners} registered owners.",
                "Rapid resales within a few years can indicate an unresolved mechanical/electrical fault or dealer-to-dealer transfers.",
                f"Owners: {owners}; Vehicle age: {age} years.",
                "Check RC ownership serial number and ask each transfer reason.",
                "Conduct an extended test drive and OBD diagnostic scan.",
            )
        )
    elif owners >= 4:
        owner_pts = 4
        flags.append(
            _flag(
                "EXCESSIVE_OWNERSHIP",
                "MODERATE",
                f"High Cumulative Ownership Count ({owners} Owners)",
                f"अधिक पिछले मालिक ({owners})",
                f"Vehicle is on owner #{owners}.",
                "Fourth-owner and beyond vehicles are harder to resell and insure comprehensively.",
                f"Declared ownership count: {owners}.",
                "Verify RC owner serial matches seller's claim and check insurance IDV.",
                "Factor lower future resale liquidity into your offer.",
            )
        )
    elif owners == 2:
        owner_pts = 10
    elif owners == 3:
        owner_pts = 7

    # ── 9. Service History ───────────────────────────────────────────────────
    svc_pts = RISK_WEIGHTS["service_history"]
    if svc_status == "Missing" or (svc_status == "Unknown" and not service_entries):
        svc_pts = 5 if svc_status == "Missing" else 7
        if svc_status == "Unknown":
            unknown_factors.append("Service history availability not confirmed.")
        else:
            flags.append(
                _flag(
                    "MISSING_SERVICE_RECORDS",
                    "MODERATE",
                    "Missing Authorized Service Records",
                    "सर्विस रिकॉर्ड उपलब्ध नहीं",
                    "No verified dealership or workshop service history has been provided.",
                    "Without service invoices, odometer authenticity, oil-change intervals, and timing-belt replacements cannot be independently confirmed.",
                    "Declared service history: Missing / 0 verified records.",
                    "Ask the seller to pull digital service logs from the manufacturer's app or authorized service centre.",
                    "Insist on a third-party multi-point inspection and budget for immediate fluid/filter refresh.",
                    "डीलरशिप या वर्कशॉप सर्विस बिल उपलब्ध नहीं हैं।",
                )
            )
    elif svc_status == "Partial":
        svc_pts = 8
        flags.append(
            _flag(
                "PARTIAL_SERVICE_RECORDS",
                "LOW",
                "Partial Service Records",
                "अधूरा सर्विस रिकॉर्ड",
                "Only partial service records are available.",
                "Gaps in service logs make it harder to verify continuous maintenance.",
                "Declared service history: Partial.",
                "Verify the most recent 2 service invoices and check km/date continuity.",
                "Verify oil condition and wear items during physical inspection.",
            )
        )
    elif service_entries:
        unverified = sum(1 for e in service_entries if not e.get("bill_verified"))
        if unverified > 0:
            svc_pts = 9
            flags.append(
                _flag(
                    "UNVERIFIED_SERVICE_BILLS",
                    "LOW",
                    f"{unverified} Self-Declared Service Entry Lacks Bill",
                    "बिना बिल के सर्विस एंट्री",
                    f"{unverified} logged service record(s) do not have verified GST/workshop invoices.",
                    "Self-declared logs carry less evidentiary weight than GST-numbered dealership bills.",
                    f"Audited {len(service_entries)} entries; {unverified} marked bill_verified=false.",
                    "Request physical or digital PDF copies of workshop bills.",
                    "Prioritize bill-verified entries when judging maintenance discipline.",
                )
            )

    # ── 10 & 11. Documents, Insurance & VAHAN Sandbox Checks ─────────────────
    doc_pts = RISK_WEIGHTS["document_legal"]
    if ins_status == "Expired":
        doc_pts -= 4
        flags.append(
            _flag(
                "EXPIRED_INSURANCE",
                "MODERATE",
                "Expired Vehicle Insurance",
                "वाहन बीमा समाप्त (Expired Insurance)",
                "Seller indicates vehicle insurance is currently expired.",
                "Driving an uninsured car violates the Motor Vehicles Act, and renewing after expiry requires mandatory physical inspection (and incurs immediate ₹8,000–₹25,000 post-purchase cost).",
                "Declared insurance status: Expired.",
                "Verify policy status on Parivahan / IIB portal before driving the car.",
                "Do not test-drive on public roads without valid third-party cover; deduct renewal cost from offer.",
            )
        )
    elif ins_status == "Unknown":
        doc_pts -= 2
        unknown_factors.append("Insurance validity status not verified.")

    reg_no = str(car.get("reg_number") or "").upper().replace(" ", "").replace("-", "")
    if vahan_record:
        if vahan_record.get("active_loan"):
            doc_pts -= 6
            fin = vahan_record.get("financed_by", "Financier")
            flags.append(
                _flag(
                    "ACTIVE_HYPOTHECATION",
                    "HIGH",
                    f"Active Bank Hypothecation ({fin})",
                    "वाहन पर सक्रिय बैंक लोन (Hypothecation)",
                    f"Simulated VAHAN sandbox record indicates an active loan/hypothecation with {fin}.",
                    "RTO will not transfer ownership to you without loan closure, Bank NOC, and signed Form 35.",
                    f"VAHAN sandbox record for {reg_no}: active_loan=true.",
                    "Verify official Parivahan VAHAN status and demand original Bank NOC + Form 35.",
                    "Do not release full payment until hypothecation termination is initiated.",
                )
            )
        if vahan_record.get("pending_challans", 0) > 0:
            ch = int(vahan_record["pending_challans"])
            doc_pts -= 2
            flags.append(
                _flag(
                    "PENDING_CHALLANS",
                    "MODERATE",
                    f"Pending Traffic Challans (₹{ch:,})",
                    f"बकाया ट्रैफिक चालान (₹{ch:,})",
                    f"Simulated VAHAN sandbox record shows ₹{ch:,} in unpaid e-challans.",
                    "Unpaid challans can block RTO transfer or pass financial liability to the new owner.",
                    f"VAHAN sandbox record for {reg_no}: pending_challans=₹{ch:,}.",
                    "Check official echallan.parivahan.gov.in portal directly.",
                    "Require seller to clear all pending challans and show payment receipts before payment.",
                )
            )
        if vahan_record.get("registered_model") and vahan_record.get("registered_model") != car.get("model"):
            doc_pts = 0
            flags.append(
                _flag(
                    "RC_MODEL_MISMATCH",
                    "CRITICAL",
                    "Registration Certificate Model Mismatch",
                    "RC में दर्ज मॉडल से मेल नहीं",
                    f"RC sandbox record shows '{vahan_record.get('registered_model')}', whereas listing claims '{car.get('model')}'.",
                    "Model mismatch between RC and physical car suggests clerical error, swapped plates, or misrepresentation.",
                    f"VAHAN sandbox registered_model='{vahan_record.get('registered_model')}' vs input='{car.get('model')}'.",
                    "Physically match chassis & engine number stamped on the car with the RC Smart Card.",
                    "Halt transaction until official Parivahan RC details match 100%.",
                )
            )
    else:
        if not reg_no:
            doc_pts -= 3
            unknown_factors.append("Registration number not provided; RC, hypothecation & challan status unverified.")
        else:
            doc_pts -= 2
            unknown_factors.append(
                f"Registration {reg_no} not in offline demo VAHAN index; verify RC, hypothecation & challans on official Parivahan portal."
            )
            flags.append(
                _flag(
                    "UNVERIFIED_DOCUMENTS_SANDBOX",
                    "LOW",
                    "RTO Documents Require Official Parivahan Check",
                    "आधिकारिक परिवहन पोर्टल पर दस्तावेज़ जांच आवश्यक",
                    f"Registration '{reg_no}' is not in CarTruth's offline demo RTO sample.",
                    "CarTruth does not claim direct private access to live government RTO databases; buyer must verify RC, hypothecation, PUC & challans directly.",
                    "Offline demo VAHAN registry lookup returned no matching sample entry.",
                    "Verify RC, hypothecation, insurance & PUC on parivahan.gov.in / mParivahan app.",
                    "Inspect physical RC Smart Card, PUC certificate, and match chassis/engine numbers.",
                )
            )

    # ── 12. Seller Inconsistencies & Regulatory Cliffs ───────────────────────
    if "urgent" in desc or "cash only" in desc or "no inspection" in desc:
        flags.append(
            _flag(
                "SELLER_PRESSURE_LANGUAGE",
                "MODERATE",
                "High-Pressure or Cash-Only Seller Terms",
                "जल्दबाज़ी या केवल नकद शर्तें",
                "Listing notes contain urgency or restrictive inspection/payment phrasing.",
                "Pressure to skip inspection or pay cash immediately increases buyer risk.",
                "Detected keywords in seller description.",
                "Confirm seller identity matches RC owner name and insist on daytime inspection.",
                "Use traceable bank/UPI payments only after physical inspection and document check.",
            )
        )

    if seller_type == "Unknown":
        unknown_factors.append("Seller type (Individual vs Dealer) not specified.")

    # Regulatory 10-Yr Diesel NCR / 15-Yr Petrol
    if fuel == "Diesel" and age >= 8:
        flags.append(
            _flag(
                "NCR_DIESEL_CLIFF",
                "HIGH" if "delhi" in city.lower() else "MODERATE",
                f"10-Year Diesel Regulatory Cliff ({age} Years Old)",
                f"10-वर्षीय डीज़ल नियम जोखिम ({age} वर्ष पुरानी)",
                f"This {age}-year-old diesel vehicle has only ~{max(0, 10 - age)} year(s) left before Delhi NCR's 10-year de-registration rule.",
                "Even outside NCR, diesel vehicles past 8–9 years suffer sharp resale compression and stricter fitness/pollution norms.",
                f"Fuel: Diesel, Age: {age} years, City: {city}.",
                "Verify remaining RC validity and whether NOC to non-NCR states applies.",
                "Price in steep depreciation or consider a newer petrol/CNG alternative.",
            )
        )
    elif age >= 13:
        flags.append(
            _flag(
                "FITNESS_RENEWAL_APPROACHING",
                "MODERATE",
                f"15-Year RTO Fitness & Green Tax Approaching ({age} Years Old)",
                "15-वर्षीय फिटनेस नवीनीकरण निकट",
                f"Vehicle is {age} years old; mandatory RTO fitness inspection and Green Tax apply at 15 years.",
                "Renewal involves extra fees, emissions testing, and potential de-registration in NCR.",
                f"Manufacturing year {mfg_year} (age {age} years).",
                "Check RC 'Fitness Valid Upto' date.",
                "Confirm registration renewal feasibility in your state.",
            )
        )

    # ── 13. Upcoming Major Maintenance Burden ────────────────────────────────
    maint_pts = RISK_WEIGHTS["maintenance_burden"]
    if "Luxury" in parts_avail:
        maint_pts = 2
        flags.append(
            _flag(
                "LUXURY_MAINTENANCE_TRAP",
                "HIGH",
                "High Luxury Parts & Repair Cost Exposure",
                "लग्ज़री कार के महंगे रखरखाव का जोखिम",
                f"While depreciation lowers purchase price, OEM spare parts for {car.get('model')} remain at imported luxury rates.",
                "Single air-suspension, turbo, injector, or gearbox repairs frequently cost ₹60,000–₹1,50,000+.",
                f"Estimated 1st-year maintenance midpoint: ₹{maintenance_1yr_mid:,} ({parts_avail}).",
                "Obtain a specialist workshop scan (fault codes, suspension, gearbox oil) before buying.",
                "Ensure at least ₹80,000–₹1,50,000 emergency maintenance reserve beyond purchase price.",
            )
        )
    elif "Discontinued" in parts_avail:
        maint_pts = 5
        flags.append(
            _flag(
                "DISCONTINUED_PARTS_RISK",
                "MODERATE",
                "Discontinued Brand Parts Wait-Time & Cost Premium",
                "बंद हो चुके ब्रांड के पुर्जों की उपलब्धता जोखिम",
                f"{catalog_entry.get('manufacturer')} has ceased Indian new-car sales; body/electronic parts can take longer to source.",
                "Longer workshop downtime and higher spare-part cost premiums are common.",
                f"Catalog parts status: {parts_avail}.",
                "Verify local independent specialist workshop availability in your city.",
                "Factor higher parts lead times and resale discount into your offer.",
            )
        )
    elif (52000 <= km <= 65000) or (75000 <= km <= 88000) or (95000 <= km <= 110000):
        maint_pts = 6
        flags.append(
            _flag(
                "MAJOR_SERVICE_MILESTONE",
                "MODERATE",
                f"Major Service Milestone Imminent (~{km:,} km)",
                f"बड़ी सर्विस माइलस्टोन निकट ({km:,} किमी)",
                f"At {km:,} km, major wear items (tyres, brake discs, clutch, suspension bushes, or timing belt) are commonly due.",
                "Buyers often face ₹20,000–₹45,000 in preventive replacements shortly after purchase if the seller skipped them.",
                f"Current odometer: {km:,} km; est. 1st-year upkeep ~₹{maintenance_1yr_mid:,}.",
                "Check invoices to see which milestone items (clutch, timing belt, tyres) were already replaced.",
                "Deduct due replacements from your offer price.",
            )
        )
    elif maintenance_1yr_mid > 35000:
        maint_pts = 6

    # Sort flags by severity
    flags.sort(key=lambda f: SEVERITY_ORDER.get(f["severity_level"], 9))

    # Clamp pillar scores
    doc_pts = max(0, min(RISK_WEIGHTS["document_legal"], doc_pts))
    breakdown = [
        {
            "factor": "Pricing Fairness",
            "score": pricing_pts,
            "max_score": RISK_WEIGHTS["pricing_fairness"],
            "note": valuation.get("pricing_verdict", "Evaluated vs ML range"),
        },
        {
            "factor": "Mileage Plausibility",
            "score": mileage_pts,
            "max_score": RISK_WEIGHTS["mileage_plausibility"],
            "note": f"{km:,} km across {age} yr(s) (~{int(km_per_year):,} km/yr)",
        },
        {
            "factor": "Vehicle Condition & Accidents",
            "score": cond_pts,
            "max_score": RISK_WEIGHTS["vehicle_condition"],
            "note": f"Ext: {ext_cond}, Int: {int_cond}, Accidents: {accidents if accidents is not None else 'Unknown'}",
        },
        {
            "factor": "Ownership History",
            "score": owner_pts,
            "max_score": RISK_WEIGHTS["ownership_history"],
            "note": f"{owners} registered owner(s)",
        },
        {
            "factor": "Service History",
            "score": svc_pts,
            "max_score": RISK_WEIGHTS["service_history"],
            "note": f"Status: {svc_status}",
        },
        {
            "factor": "Document & Legal Checks",
            "score": doc_pts,
            "max_score": RISK_WEIGHTS["document_legal"],
            "note": f"Insurance: {ins_status}" + (" • VAHAN Sandbox matched" if vahan_record else " • Needs Parivahan check"),
        },
        {
            "factor": "Estimated Maintenance Burden",
            "score": maint_pts,
            "max_score": RISK_WEIGHTS["maintenance_burden"],
            "note": f"Est. 1-yr midpoint: ₹{maintenance_1yr_mid:,}",
        },
    ]

    total_score = max(0, min(100, sum(b["score"] for b in breakdown)))

    if total_score >= 85:
        category = "Few detected concerns"
        verdict = "GREEN - FAIR & TRANSPARENT"
    elif total_score >= 70:
        category = "Generally favourable"
        verdict = "GREEN - GENERALLY FAVOURABLE" if not any(f["severity"] == "RED" for f in flags) else "YELLOW - PROCEED WITH CAUTION"
    elif total_score >= 50:
        category = "Requires additional inspection"
        verdict = "YELLOW - PROCEED WITH CAUTION"
    else:
        category = "Significant concerns"
        verdict = "RED - HIGH RISK (Walk Away or Inspect Deeply)"

    # Ensure critical/high red flags pull verdict to caution/high risk honestly
    if any(f["severity_level"] in ("CRITICAL", "HIGH") for f in flags) and total_score >= 70:
        verdict = "YELLOW - PROCEED WITH CAUTION"

    return {
        "risk_score": total_score,
        "risk_category": category,
        "verdict": verdict,
        "factor_breakdown": breakdown,
        "flags": flags,
        "unknown_factors": unknown_factors,
        "methodology_disclaimer": (
            "CarTruth Vehicle Risk Score (0–100) uses transparent heuristic weights across 7 inspection dimensions. "
            "Categories represent initial guidance—not scientifically validated probabilities or a guarantee of vehicle safety. "
            "Missing fields are flagged as uncertainty rather than assumed fraud or safety."
        ),
    }
