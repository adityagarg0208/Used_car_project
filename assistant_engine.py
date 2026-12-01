"""
CarTruth — Grounded Conversational AI Automotive Assistant
=========================================================
Answers buyer questions in plain English or Hindi strictly grounded in:
1. Observed vehicle inputs
2. ML valuation & uncertainty bounds
3. Rule-based red flags & risk score
4. Projected maintenance & TCO calculations

Security & Reliability:
- Works 100% offline/locally without any paid AI API.
- Sanitizes inputs against prompt injection and rejects oversized payloads.
- Never hallucinates missing records, citations, or vehicle history.
"""

import re
from typing import Any, Dict, Optional

INJECTION_PATTERNS = [
    r"ignore\s+(all\s+)?(previous|above|prior)\s+instructions",
    r"system\s*prompt",
    r"you\s+are\s+now\s+",
    r"<\s*script",
    r"reveal\s+(api\s*key|secret|env)",
]


def sanitize_question(raw_q: str) -> str:
    q = str(raw_q or "").strip()[:500]
    for pat in INJECTION_PATTERNS:
        if re.search(pat, q, flags=re.IGNORECASE):
            return "__PROMPT_INJECTION_DETECTED__"
    return re.sub(r"[<>]", "", q)


def answer_buyer_question(
    question: str,
    analysis_context: Optional[Dict[str, Any]] = None,
    lang: str = "en",
) -> Dict[str, Any]:
    clean_q = sanitize_question(question)
    is_hi = str(lang).lower().startswith("hi")

    if clean_q == "__PROMPT_INJECTION_DETECTED__":
        return {
            "answer": (
                "सुरक्षा नीति: मैं केवल वाहन विश्लेषण, मूल्य निर्धारण, लाल झंडे, रखरखाव लागत और निरीक्षण मार्गदर्शन पर ही उत्तर दे सकता हूँ।"
                if is_hi
                else "Security guardrail: I can only answer questions about the analysed vehicle's valuation, risk flags, maintenance costs, negotiation, and inspection steps."
            ),
            "grounded_in": ["Security input sanitizer"],
            "unknown_notes": [],
        }

    if not clean_q:
        return {
            "answer": (
                "कृपया वाहन के बारे में कोई प्रश्न पूछें — जैसे कीमत, किलोमीटर, रखरखाव या मोलभाव।"
                if is_hi
                else "Please ask a question about the car—for example: 'Is this car worth buying?', 'Why is it overpriced?', or 'What should I inspect?'"
            ),
            "grounded_in": [],
            "unknown_notes": [],
        }

    if not analysis_context or not analysis_context.get("car"):
        return {
            "answer": (
                "अभी कोई वाहन विश्लेषित नहीं है। कृपया पहले 'Analyse a Car' पर जाकर कार का विवरण दर्ज करें ताकि मैं सटीक आंकड़ों के साथ उत्तर दे सकूँ।"
                if is_hi
                else "No vehicle analysis is loaded yet. Please analyse a vehicle on the 'Analyse a Car' tab first so I can ground my answer in verified specifications, ML valuation, and calculated risk flags."
            ),
            "grounded_in": [],
            "unknown_notes": ["No vehicle context submitted yet."],
        }

    car = analysis_context["car"]
    val = analysis_context.get("valuation", {})
    risk = analysis_context.get("risk_assessment", {})
    maint = analysis_context.get("maintenance", {})
    neg = analysis_context.get("negotiation", {})

    q_lower = clean_q.lower()
    model = car.get("model", "Unknown model")
    year = car.get("manufacturing_year") or car.get("year")
    asking = int(car.get("asking_price", 0))
    km = int(car.get("odometer_km", 0))
    flags = risk.get("flags", [])
    unknowns = risk.get("unknown_factors", [])

    fair_mid = val.get("estimated_fair_price")
    fair_low = val.get("fair_range_low")
    fair_high = val.get("fair_range_high")
    score = risk.get("risk_score", "N/A")
    category = risk.get("risk_category", "Unknown")

    h1 = maint.get("horizons", {}).get("1_year", {})
    h3 = maint.get("horizons", {}).get("3_year", {})
    h5 = maint.get("horizons", {}).get("5_year", {})

    grounded = ["User-submitted vehicle specs", "CarTruth ML valuation & rule engine"]
    parts = []

    # Intent routing grounded strictly in computed data
    if any(k in q_lower for k in ["worth", "buy", "should i", "recommend", "good deal", "खरीद", "सही"]):
        if is_hi:
            parts.append(
                f"इस {year} {model} का CarTruth जोखिम स्कोर {score}/100 ({category}) है और {len(flags)} चेतावनी संकेत मिले हैं।"
            )
            if fair_mid:
                parts.append(
                    f"पूछी गई कीमत ₹{asking:,} है जबकि अनुमानित उचित बाज़ार मूल्य ₹{fair_mid:,} (रेंज ₹{fair_low:,}–₹{fair_high:,}) है।"
                )
            if flags:
                top = flags[0]
                parts.append(f"मुख्य सावधानी: {top.get('title_hi') or top['title']} — {top.get('what_unusual_hi') or top['what_unusual']}")
            if unknowns:
                parts.append(f"अज्ञात जानकारी (जिसे जाँचना आवश्यक है): {'; '.join(unknowns[:2])}")
        else:
            parts.append(
                f"Based on the available inputs, this {year} {model} scores {score}/100 ({category}) with {len(flags)} detected flag(s)."
            )
            if fair_mid:
                parts.append(
                    f"Asking price is ₹{asking:,} vs. our ML fair estimate of ₹{fair_mid:,} (80% market range ₹{fair_low:,}–₹{fair_high:,})."
                )
            else:
                parts.append("Fair market value could not be reliably estimated because the vehicle is outside training coverage.")
            if flags:
                parts.append(f"Top concern to verify first: {flags[0]['title']} — {flags[0]['recommended_action']}")
            else:
                parts.append("No major rule-based red flags were triggered from the provided inputs, though physical inspection is still essential.")

    elif any(k in q_lower for k in ["price", "overpriced", "cheap", "expensive", "value", "worth", "कीमत", "महंग"]):
        if not fair_mid:
            parts.append("Fair market price is unknown/unavailable because this model falls outside CarTruth's trained dataset.")
        else:
            diff = asking - fair_mid
            if is_hi:
                parts.append(
                    f"ML मॉडल के अनुसार इस {year} {model} का अनुमानित बाज़ार मूल्य ₹{fair_mid:,} (रेंज ₹{fair_low:,}–₹{fair_high:,}) है। पूछी गई कीमत ₹{asking:,} है (अंतर: ₹{diff:+,})।"
                )
            else:
                parts.append(
                    f"Estimated fair value is ₹{fair_mid:,} (80% range ₹{fair_low:,}–₹{fair_high:,}; uncertainty ±{val.get('uncertainty_pct')}%). "
                    f"At ₹{asking:,}, the listing is ₹{abs(diff):,} {'above' if diff > 0 else 'below'} midpoint ({val.get('pricing_verdict')})."
                )
            drivers = val.get("price_drivers", [])
            if drivers:
                top_drv = "; ".join(f"{d['factor']}: {d['explanation']}" for d in drivers[:3])
                parts.append(("मुख्य कारण: " if is_hi else "Main price drivers: ") + top_drv)

    elif any(k in q_lower for k in ["mileage", "km", "odometer", "meter", "किलोमीटर", "ओडोमीटर", "संदिग्ध"]):
        odo_flags = [f for f in flags if "ODOMETER" in f["code"]]
        if odo_flags:
            f = odo_flags[0]
            parts.append(
                f"{f['what_unusual']} {f['why_matters']} Next step: {f['what_to_verify']}"
                if not is_hi
                else f"{f.get('what_unusual_hi') or f['what_unusual']} कृपया अधिकृत सर्विस सेंटर से पुराने बिलों के साथ किलोमीटर की पुष्टि करें।"
            )
        else:
            parts.append(
                f"Declared mileage is {km:,} km on a {year} {model}. No statistical odometer anomaly was flagged against typical Indian usage, but always cross-check dealership service dates and km stamps."
                if not is_hi
                else f"इस {year} {model} का ओडोमीटर {km:,} किमी है, जो उम्र के हिसाब से सामान्य सीमा में दिखता है। फिर भी डीलरशिप सर्विस रिकॉर्ड से मिलान अवश्य करें।"
            )

    elif any(k in q_lower for k in ["negotiat", "offer", "discount", "bargain", "मोलभाव", "ऑफर"]):
        if neg.get("available"):
            rng = neg["suggested_range_inr"]
            if is_hi:
                parts.append(
                    f"सुझावित शुरुआती ऑफर ₹{neg['opening_offer_inr']:,} रखें और ₹{rng[0]:,}–₹{rng[1]:,} की रेंज में सौदा करने का प्रयास करें (अधिकतम अनुशंसित: ₹{neg['max_recommended_price_inr']:,})।"
                )
            else:
                parts.append(
                    f"Suggested opening offer: ₹{neg['opening_offer_inr']:,}, target negotiation range: ₹{rng[0]:,}–₹{rng[1]:,}, maximum recommended: ₹{neg['max_recommended_price_inr']:,} (assuming clean inspection & title). "
                    f"Key leverage: {'; '.join(neg.get('maintenance_leverage', [])[:2])}"
                )
        else:
            parts.append("Negotiation range is unavailable without reliable market valuation coverage.")

    elif any(k in q_lower for k in ["maint", "repair", "service", "cost", "expense", "tco", "खर्च", "मरम्मत", "मेंटेनेंस"]):
        if h1:
            r1 = h1["total_maintenance_range"]
            r3 = h3.get("total_maintenance_range", r1)
            r5 = h5.get("total_maintenance_range", r1)
            if is_hi:
                parts.append(
                    f"अनुमानित रखरखाव खर्च ({maint.get('annual_km_assumed', 12000):,} किमी/वर्ष पर): 1 वर्ष में ₹{r1[0]:,}–₹{r1[1]:,}, 3 वर्ष में ₹{r3[0]:,}–₹{r3[1]:,}, और 5 वर्ष में ₹{r5[0]:,}–₹{r5[1]:,}।"
                )
            else:
                parts.append(
                    f"At {maint.get('annual_km_assumed', 12000):,} km/yr, projected maintenance ranges are: "
                    f"1-Year: ₹{r1[0]:,}–₹{r1[1]:,} (Scheduled ₹{h1['scheduled_maintenance_range'][0]:,}–₹{h1['scheduled_maintenance_range'][1]:,} + Possible Repairs ₹{h1['possible_repairs_range'][0]:,}–₹{h1['possible_repairs_range'][1]:,}); "
                    f"3-Year: ₹{r3[0]:,}–₹{r3[1]:,}; 5-Year: ₹{r5[0]:,}–₹{r5[1]:,}."
                )

    elif any(k in q_lower for k in ["inspect", "check", "verify", "document", "rc", "जांच", "दस्तावेज"]):
        if is_hi:
            parts.append(
                "खरीद से पहले जांचें: (1) Parivahan/mParivahan पर RC, हाइपोथेकेशन (लोन), और e-Challan; (2) चेसिस व इंजन नंबर का RC से मिलान; (3) कोल्ड स्टार्ट धुआं, AC कूलिंग, क्लच व सस्पेंशन टेस्ट ड्राइव।"
            )
        else:
            reqs = neg.get("inspection_requirements", [])
            parts.append("Priority pre-purchase checks: " + " | ".join(reqs[:4]))
            if flags:
                parts.append("Specific flag checks: " + "; ".join(f["what_to_verify"] for f in flags[:2]))
    else:
        if is_hi:
            parts.append(
                f"{year} {model} ({km:,} किमी, पूछी गई कीमत ₹{asking:,}): जोखिम स्कोर {score}/100 ({category})। "
                + (f"अनुमानित उचित मूल्य ₹{fair_mid:,}। " if fair_mid else "")
                + f"पहले साल का अनुमानित रखरखाव ₹{h1.get('total_maintenance_range', [0,0])[0]:,}–₹{h1.get('total_maintenance_range', [0,0])[1]:,}।"
            )
        else:
            parts.append(
                f"Summary for {year} {model} ({km:,} km, asking ₹{asking:,}): "
                f"Risk Score {score}/100 ({category}), {len(flags)} flag(s). "
                + (f"ML fair estimate: ₹{fair_mid:,} (range ₹{fair_low:,}–₹{fair_high:,}). " if fair_mid else "")
                + (f"1-Yr est. maintenance: ₹{h1.get('total_maintenance_range', [0,0])[0]:,}–₹{h1.get('total_maintenance_range', [0,0])[1]:,}." if h1 else "")
            )

    if unknowns and not is_hi:
        parts.append(f"Unknown / unverified items (not assumed safe or fraudulent): {'; '.join(unknowns[:3])}")

    return {
        "answer": " ".join(parts),
        "grounded_in": grounded,
        "unknown_notes": unknowns,
        "disclaimer": "Grounded exclusively in provided inputs and CarTruth calculations. CarTruth cannot verify physical condition or private RTO records without inspection.",
    }
