# CarTruth Dataset Documentation & Acquisition Guide

## 1. Bundled Offline Benchmark Dataset

- **File:** `data/indian_used_cars_benchmark.csv`
- **Size:** 23,446 raw rows → 23,100 cleaned records across 29 Indian car models (16 manufacturers)
- **Purpose:** Reproducible offline hackathon demonstration and unit/integration testing without requiring external network access or proprietary API keys.
- **Transparency Disclosure:** This bundled dataset is a **calibrated synthetic benchmark** modeled on Indian market depreciation rates, regional pricing multipliers (Delhi NCR 10-year diesel cliff, Mumbai/Bangalore automatic demand), condition grades, ownership counts, and seller-type markups. It is explicitly labelled as a benchmark dataset throughout the UI and evaluation report.

## 2. Pluggable Real-World Indian Datasets (Authorized Acquisition)

`train_price_model.py` supports swapping in legitimate, licensed Indian used-car datasets via:

```bash
python3 train_price_model.py --dataset path/to/your_dataset.csv
```

Recommended legitimate sources for production or extended training:
1. **Kaggle — Used Cars Dataset (CarDekho India):** Licensed open community dataset containing Indian city, fuel, transmission, km_driven, seller_type, and selling_price columns (requires Kaggle account & API token).
2. **Official Partner / Dealer DMS Feeds:** Authorized API integrations with CarDekho, CarWale, Spinny, or CARS24 partner programs.
3. **Government Open Data (data.gov.in):** VAHAN aggregate registration statistics for city-level vehicle age distribution.

## 3. Comparable Market Listings (`data/market_listings_sample.json`)

- Contains 12 clearly labelled **Historical Sample Benchmark Listings** (Oct 2026) attributing CarDekho, CarWale, Spinny, and CARS24 reference pages.
- **Asking Price vs. Completed Transaction Price:** Marketplace listings reflect *seller asking prices*, which typically carry a 3%–9% negotiation margin above final closed transaction prices.
- CarTruth never bypasses anti-bot protections, CAPTCHAs, or Marketplace terms of service.

## 4. Known Dataset Biases & Limitations

1. **Metro City Bias:** Training coverage prioritizes Tier-1/Tier-2 Indian cities (Delhi, Mumbai, Bangalore, Pune, Chandigarh, Hyderabad, Chennai, Ahmedabad, Jaipur, Kolkata, Lucknow). Rural/Tier-3 local pricing may differ.
2. **Asking-Price Bias:** Labels represent listed prices rather than verified RTO sale-deed prices.
3. **Data Freshness:** Bundled benchmark reflects late-2026 Indian market conditions; quarterly retraining is recommended for production use.
4. **Out-of-Distribution Guardrail:** Models or variants outside `car_catalog.json` return `INSUFFICIENT_DATA` instead of extrapolating unreliable numbers.
