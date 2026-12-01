"""
CarTruth — Maintenance Cost & Total Cost of Ownership (TCO) Engine
==================================================================
Computes transparent 1-year, 3-year, and 5-year maintenance cost ranges
and multi-year Total Cost of Ownership (TCO) projections tailored to
the Indian used-car market.

Separates:
- Scheduled Preventive Maintenance
- Possible Unexpected Repairs (wear & tear / age / segment risk)
- Known Inputs vs. Projected Estimates
"""

from typing import Any, Dict, List


FUEL_PRICE_INR = {
    "Petrol": 100.0,
    "Diesel": 90.0,
    "CNG": 80.0,
}

CONDITION_MAINT_MULT = {
    "Excellent": 0.85,
    "Good": 1.00,
    "Fair": 1.25,
    "Poor": 1.60,
    "Unknown": 1.12,
}


def _scale_range(low: float, high: float, mult: float = 1.0) -> List[int]:
    return [int(round((low * mult) / 100.0) * 100), int(round((high * mult) / 100.0) * 100)]


def _sum_ranges(items: List[List[int]]) -> List[int]:
    return [sum(x[0] for x in items), sum(x[1] for x in items)]


def calculate_maintenance_and_tco(
    car: Dict[str, Any],
    catalog_entry: Dict[str, Any],
    fair_price_mid: int,
    annual_km: int = 12000,
) -> Dict[str, Any]:
    """
    Produces itemized 1-year, 3-year, and 5-year maintenance ranges (INR)
    plus Total Cost of Ownership (TCO) breakdown.
    """
    current_year = 2026
    mfg_year = int(car.get("manufacturing_year") or car.get("year") or 2020)
    age = max(1, current_year - mfg_year)
    odometer = max(0, int(car.get("odometer_km", 40000)))
    fuel = car.get("fuel", "Petrol")
    trans = car.get("transmission", "Manual")
    asking_price = max(0, int(car.get("asking_price", fair_price_mid)))
    ext_cond = car.get("exterior_condition") or "Good"
    int_cond = car.get("interior_condition") or "Good"
    parts_avail = catalog_entry.get("parts_availability", "Moderate")
    parts_idx = float(catalog_entry.get("parts_cost_index", 1.0))
    service_interval_km = int(catalog_entry.get("service_interval_km", 10000))
    timing_type = catalog_entry.get("timing_type", "Chain")
    tyre_cost = catalog_entry.get("tyre_set_cost_inr", [22000, 30000])
    battery_cost = catalog_entry.get("battery_cost_inr", [5000, 7000])
    clutch_cost = catalog_entry.get("clutch_cost_inr", [8000, 12000])
    kmpl = float(catalog_entry.get("avg_mileage_kmpl", 17.5))

    cond_mult = (
        CONDITION_MAINT_MULT.get(ext_cond, 1.0) * 0.55
        + CONDITION_MAINT_MULT.get(int_cond, 1.0) * 0.45
    )
    fuel_service_mult = 1.15 if fuel == "Diesel" else (1.08 if fuel == "CNG" else 1.0)
    is_luxury = "Luxury" in parts_avail or parts_idx >= 2.5
    is_discontinued = "Discontinued" in parts_avail

    def project_horizon(years: int) -> Dict[str, Any]:
        projected_km_total = annual_km * years
        end_odometer = odometer + projected_km_total
        end_age = age + years

        # Number of periodic services in horizon (at least 1/year or per service_interval_km)
        services_count = max(years, round(projected_km_total / max(8000, service_interval_km)))

        # 1. Engine oil & filters
        oil_low = 2600 * parts_idx * fuel_service_mult
        oil_high = 4000 * parts_idx * fuel_service_mult
        oil_range = _scale_range(oil_low * services_count, oil_high * services_count)

        # 2. Routine servicing & consumables (coolant, brake fluid, spark plugs/filters, wheel alignment)
        routine_low = 2400 * parts_idx
        routine_high = 4200 * parts_idx
        routine_range = _scale_range(routine_low * services_count, routine_high * services_count)

        # 3. Tyres (40,000-50,000 km replacement cycle)
        tyre_cycles = 0.0
        for cycle_km in (45000, 90000, 135000, 180000):
            if odometer < cycle_km <= end_odometer + 5000:
                tyre_cycles += 1.0
        if tyre_cycles == 0 and years >= 3:
            tyre_cycles = 0.5  # Prorated wear reserve
        tyre_range = _scale_range(tyre_cost[0] * max(0.0, tyre_cycles), tyre_cost[1] * max(0.0, tyre_cycles))

        # 4. Battery (3.5-4.5 year lifespan in Indian heat)
        battery_cycles = 1 if (age % 4 >= 3 or years >= 3) else 0
        if years == 5:
            battery_cycles = max(1, battery_cycles)
        battery_range = _scale_range(battery_cost[0] * battery_cycles, battery_cost[1] * battery_cycles)

        # 5. Brake pads & discs (pads every ~28k km, discs ~60k km)
        brake_events = max(0.35 * years, projected_km_total / 30000.0)
        brake_range = _scale_range(3200 * parts_idx * brake_events, 5800 * parts_idx * brake_events)

        # 6. Air-conditioning servicing (gas top-up, cabin filter, condenser clean)
        ac_events = max(1 if years >= 1 else 0, years * 0.65)
        ac_range = _scale_range(1600 * parts_idx * ac_events, 3400 * parts_idx * ac_events)

        # 7. Transmission servicing
        if trans in ("DCT", "CVT", "Automatic"):
            trans_due = (years >= 2 or end_odometer >= 55000)
            trans_base = [6500 * parts_idx, 12000 * parts_idx] if trans_due else [1500 * parts_idx, 3000 * parts_idx]
            if trans == "DCT" and end_odometer >= 60000:
                trans_base[1] += 18000 * (1.5 if is_luxury else 1.0)
        else:
            trans_base = [1200 * parts_idx * (years / 2.0), 2500 * parts_idx * (years / 2.0)]
        trans_range = _scale_range(trans_base[0], trans_base[1])

        # 8. Timing belt or chain
        if timing_type == "Belt":
            belt_due = (odometer < 75000 <= end_odometer + 8000) or (age < 6 <= end_age)
            timing_range = _scale_range(6500 * parts_idx, 11500 * parts_idx) if belt_due else [0, 0]
            timing_note = "Timing Belt model: preventive replacement typically required around 70,000–85,000 km or 6 years."
        else:
            chain_check = (end_odometer >= 120000)
            timing_range = _scale_range(4000 * parts_idx, 9000 * parts_idx) if chain_check else [0, 0]
            timing_note = "Timing Chain model: long-life chain; inspection recommended past 1,00,000 km."

        # 9. Clutch (Manual / AMT / iMT only)
        if trans in ("Manual", "AMT", "iMT") and clutch_cost[1] > 0:
            clutch_due = (odometer < 60000 <= end_odometer + 5000) or (odometer < 120000 <= end_odometer + 5000)
            if clutch_due:
                clutch_range = _scale_range(clutch_cost[0], clutch_cost[1], cond_mult)
            elif years >= 3:
                clutch_range = _scale_range(clutch_cost[0] * 0.4, clutch_cost[1] * 0.5, cond_mult)
            else:
                clutch_range = [0, 0]
            clutch_note = f"Applicable ({trans}): clutch plate/release bearing typically lasts 55,000–75,000 km in Indian city traffic."
        else:
            clutch_range = [0, 0]
            clutch_note = f"Not applicable for {trans} (uses torque converter/CVT/wet or dry dual-clutch pack covered under transmission)."

        # 10. Suspension (shock absorbers, lower arms, bushes on Indian roads)
        susp_due = (end_odometer >= 55000 and odometer < 95000) or years >= 3
        if susp_due:
            susp_mult = (0.45 if years == 1 else (0.85 if years == 3 else 1.25)) * cond_mult
            susp_range = _scale_range(8500 * parts_idx * susp_mult, 16500 * parts_idx * susp_mult)
        else:
            susp_range = _scale_range(1500 * parts_idx, 3500 * parts_idx)

        # 11. Potential unexpected repairs reserve (sensors, alternator, fuel pump, AC compressor, DCT/turbo risk)
        unexp_base_yr = 3500 * parts_idx * cond_mult * (1.35 if age >= 6 else 1.0)
        if is_discontinued:
            unexp_base_yr *= 1.35
        if is_luxury:
            unexp_base_yr *= 1.85
        unexpected_range = _scale_range(unexp_base_yr * years * 0.75, unexp_base_yr * years * 1.55)

        scheduled_items = [
            {
                "component": "Engine oil & filters",
                "category": "Scheduled Maintenance",
                "cost_range_inr": oil_range,
                "assumption": f"Every {service_interval_km:,} km or 12 months (~{services_count} service(s) over {years} yr).",
            },
            {
                "component": "Routine servicing & fluids",
                "category": "Scheduled Maintenance",
                "cost_range_inr": routine_range,
                "assumption": "Air/cabin filters, coolant, brake fluid, wheel alignment & labour.",
            },
            {
                "component": "Air-conditioning servicing",
                "category": "Scheduled Maintenance",
                "cost_range_inr": ac_range,
                "assumption": "Annual AC coil cleaning, cabin filter & refrigerant top-up.",
            },
            {
                "component": "Transmission servicing",
                "category": "Scheduled Maintenance",
                "cost_range_inr": trans_range,
                "assumption": f"{trans} transmission fluid/inspection interval.",
            },
            {
                "component": f"Timing {timing_type.lower()}",
                "category": "Scheduled Maintenance",
                "cost_range_inr": timing_range,
                "assumption": timing_note,
            },
        ]

        wear_and_repair_items = [
            {
                "component": "Tyres (set of 4)",
                "category": "Wear & Tear / Possible Repairs",
                "cost_range_inr": tyre_range,
                "assumption": "Estimated 45,000 km Indian road tyre lifespan.",
            },
            {
                "component": "Battery",
                "category": "Wear & Tear / Possible Repairs",
                "cost_range_inr": battery_range,
                "assumption": "Typical 3.5–4.5 year battery replacement cycle.",
            },
            {
                "component": "Brake pads & discs",
                "category": "Wear & Tear / Possible Repairs",
                "cost_range_inr": brake_range,
                "assumption": "Brake pads ~25k–35k km; rotor resurfacing/replacement ~60k km.",
            },
            {
                "component": "Clutch assembly",
                "category": "Wear & Tear / Possible Repairs",
                "cost_range_inr": clutch_range,
                "assumption": clutch_note,
            },
            {
                "component": "Suspension & bushes",
                "category": "Wear & Tear / Possible Repairs",
                "cost_range_inr": susp_range,
                "assumption": "Link rods, lower arms & dampers around 55k–85k km on Indian roads.",
            },
            {
                "component": "Potential unexpected repairs",
                "category": "Possible Unexpected Repairs",
                "cost_range_inr": unexpected_range,
                "assumption": "Reserve for sensors, electricals, AC compressor, or age/brand-tier wear.",
            },
        ]

        sched_total = _sum_ranges([x["cost_range_inr"] for x in scheduled_items])
        repair_total = _sum_ranges([x["cost_range_inr"] for x in wear_and_repair_items])
        grand_total = [sched_total[0] + repair_total[0], sched_total[1] + repair_total[1]]

        return {
            "years": years,
            "projected_end_km": end_odometer,
            "scheduled_maintenance_range": sched_total,
            "possible_repairs_range": repair_total,
            "total_maintenance_range": grand_total,
            "midpoint_inr": int((grand_total[0] + grand_total[1]) / 2),
            "items": scheduled_items + wear_and_repair_items,
        }

    h1 = project_horizon(1)
    h3 = project_horizon(3)
    h5 = project_horizon(5)

    # ── Total Cost of Ownership (TCO) ────────────────────────────────────────
    fuel_price = FUEL_PRICE_INR.get(fuel, 100.0)
    annual_fuel_inr = int(round((annual_km / max(7.0, kmpl)) * fuel_price, -2))
    # Comprehensive insurance approx 2.4% of depreciated IDV (min ₹6,500)
    annual_insurance_inr = max(6500, int(round(max(220000, fair_price_mid) * 0.024, -2)))
    rto_transfer_inr = 6500 if asking_price < 1500000 else 11000

    def tco_horizon(years: int, maint_obj: Dict[str, Any]) -> Dict[str, Any]:
        fuel_total = annual_fuel_inr * years
        # Insurance drops slightly ~6% per year as IDV depreciates
        ins_total = int(sum(max(5500, annual_insurance_inr * (0.94 ** y)) for y in range(years)))
        dep_rate = 0.14 if is_luxury else 0.10
        resale_after_n = int(round(fair_price_mid * ((1 - dep_rate) ** years), -3))
        depreciation_inr = max(0, asking_price - resale_after_n)

        sched_mid = int((maint_obj["scheduled_maintenance_range"][0] + maint_obj["scheduled_maintenance_range"][1]) / 2)
        rep_mid = int((maint_obj["possible_repairs_range"][0] + maint_obj["possible_repairs_range"][1]) / 2)

        cash_outflow_total = asking_price + rto_transfer_inr + fuel_total + ins_total + sched_mid + rep_mid
        net_economic_cost = rto_transfer_inr + fuel_total + ins_total + sched_mid + rep_mid + depreciation_inr

        return {
            "years": years,
            "purchase_price_known_inr": asking_price,
            "rc_transfer_est_inr": rto_transfer_inr,
            "insurance_est_inr": ins_total,
            "fuel_est_inr": fuel_total,
            "scheduled_maintenance_est_inr": sched_mid,
            "possible_repairs_est_inr": rep_mid,
            "maintenance_range_inr": maint_obj["total_maintenance_range"],
            "estimated_resale_value_inr": resale_after_n,
            "estimated_depreciation_inr": depreciation_inr,
            "total_cash_outlay_inr": cash_outflow_total,
            "net_ownership_cost_inr": net_economic_cost,
            "monthly_net_cost_inr": int(round(net_economic_cost / (years * 12))),
        }

    return {
        "annual_km_assumed": annual_km,
        "assumptions": {
            "fuel_price_per_unit_inr": fuel_price,
            "assumed_mileage_kmpl": kmpl,
            "parts_cost_index": parts_idx,
            "condition_multiplier": round(cond_mult, 2),
            "timing_system": timing_type,
            "service_interval_km": service_interval_km,
            "note": "Costs are projected ranges based on Indian OEM service schedules and segment parts indices, not binding workshop quotes.",
        },
        "horizons": {"1_year": h1, "3_year": h3, "5_year": h5},
        "tco": {
            "1_year": tco_horizon(1, h1),
            "3_year": tco_horizon(3, h3),
            "5_year": tco_horizon(5, h5),
        },
    }
