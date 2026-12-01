# CarTruth — Know the Car Before You Buy

**CarTruth** is an explainable AI-powered used-car reality-check web application built for the Indian pre-owned automotive market. It helps first-time car buyers, students, and middle-class families estimate fair market prices, uncover pricing/odometer/legal red flags, forecast 1-, 3-, and 5-year maintenance and Total Cost of Ownership (TCO), and negotiate transparently.

---

## Core Capabilities

1. **AI-Powered Fair-Price Estimator (`ml_predictor.py`, `train_price_model.py`)**
   - Compares regression models (`LinearRegression` Ridge, `RandomForestRegressor`, `GradientBoostingRegressor`, `HistGradientBoostingRegressor`, and optional `XGBRegressor` when `libomp` is installed) using 5-fold CV, holdout test evaluation, and temporal holdout evaluation.
   - Automatically selects the lowest-RMSE model (`HistGradientBoostingRegressor`: Test MAE ₹52,869, RMSE ₹88,910, R² 0.9830, MAPE 6.45% on the calibrated Indian benchmark dataset).
   - Provides 80% quantile prediction ranges (`q10`–`q90`), uncertainty %, confidence tiers (`HIGH`, `MEDIUM`, `LOW`, `INSUFFICIENT_DATA`), dataset freshness, and plain-language local price drivers.
2. **Hybrid Red-Flag Detector & CarTruth 0–100 Risk Score (`risk_scoring.py`)**
   - 13 explainable checks across pricing anomalies, implausible/high mileage, odometer consistency, manufacturing/registration date lags, ownership churn, missing service records, expired insurance, active hypothecation/challans (demo VAHAN sandbox), seller pressure language, NGT 10-year diesel cliff, and luxury/discontinued parts exposure.
   - Four severity levels (`LOW`, `MODERATE`, `HIGH`, `CRITICAL`) with a 5-part explanation (`What appears unusual`, `Why it matters`, `Supporting info`, `What to verify`, `Recommended action`) and optional Hindi (`हिन्दी`) explanations.
   - Transparent 7-pillar 0–100 heuristic score (`85–100` Few detected concerns, `70–84` Generally favourable, `50–69` Requires additional inspection, `0–49` Significant concerns) that records missing disclosures as uncertainty rather than assumed fraud or safety.
3. **1, 3 & 5-Year Maintenance & Total Cost of Ownership Engine (`maintenance_engine.py`)**
   - Itemized ranges across 11 components separating **Scheduled Maintenance** from **Wear & Tear / Possible Repairs**, plus interactive annual-km recalculation and multi-year TCO (purchase price, insurance, fuel, RC transfer, maintenance, depreciation).
4. **10-Page Responsive Web Experience (`index.html`, `static/app.js`, `static/styles.css`, `static/viewer3d.js`)**
   - Home, Analyse a Car (dependent dropdowns across 16 Indian manufacturers and 29 models), Explore Cars + Verified Garage (with SQLite **Monotonic Odometer Lock**), Compare Cars (up to 3 side-by-side), Maintenance Calculator, Grounded AI Buying Assistant (`EN | हिं`), 15-Point Inspection Checklist + official Parivahan links, My Reports (save/reopen/print/JSON export), About CarTruth, and How Our AI Works.
   - Supports Dark & Light themes, optional Three.js 3D vehicle studio viewer (with offline SVG fallback), and Sandbox Refundable ₹2,000 Escrow Hold demo.

---

## System Architecture

```
┌───────────────────────────────────────────────────────────────────────────┐
│                Frontend SPA (index.html, static/app.js, styles.css)       │
│  10 Views • Dependent Dropdowns • Dark/Light • EN/HI • 3D Studio Viewer   │
└────────────────────────────────────┬──────────────────────────────────────┘
                                     │ HTTPS / JSON REST
                                     ▼
┌───────────────────────────────────────────────────────────────────────────┐
│                 FastAPI Security & API Gateway (main.py)                  │
│  Pydantic v2 Validation • XSS Escaping • Rate Limiter • Restricted CORS   │
├─────────────────┬────────────────────┬───────────────────┬────────────────┤
│ ML Price Engine │ Hybrid Risk Engine │ Maintenance & TCO │ Assistant &    │
│ (ml_predictor)  │ (risk_scoring)     │ (maintenance_eng) │ Negotiation    │
│ SHA-256 joblib  │ 13 Rules + 7-Pillar│ 1/3/5-Yr Ranges   │ Grounded Q&A   │
└────────┬────────┴─────────┬──────────┴─────────┬─────────┴────────────────┘
         │                  │                    │
         ▼                  ▼                    ▼
┌───────────────────────────────────────────────────────────────────────────┐
│   SQLite Ledger (database.py -> cartruth.db) & Verified Catalog/Datasets  │
│   car_catalog.json • data/indian_used_cars_benchmark.csv • mock_vahan.json│
└───────────────────────────────────────────────────────────────────────────┘
```

---

## Project Folder Structure

```
cartruth_ai_final/
├── main.py                              # FastAPI backend, security middleware & REST APIs
├── agents_engine.py                     # 5-agent orchestrator & VAHAN sandbox check
├── ml_predictor.py                      # SHA-256 verified ML inference & local explainability
├── risk_scoring.py                      # 13-rule red-flag detector & 0-100 risk score
├── maintenance_engine.py                # 1/3/5-year maintenance & TCO calculator
├── negotiation_assistant.py             # Smart negotiation offers & EN/HI seller messages
├── assistant_engine.py                  # Grounded conversational AI assistant + injection guard
├── database.py                          # Parameterized SQLite storage & Monotonic Odometer Lock
├── train_price_model.py                 # Reproducible ML training, CV, comparison & evaluation
├── car_catalog.json                     # 16 Indian manufacturers, 29 models, 100+ variants
├── mock_vahan.json                      # Offline VAHAN/NCRB demo registry
├── listings.json                        # Seeded Verified Garage listings
├── price_model_bundle.joblib            # Trained HistGradientBoosting + q10/q90 quantile bundle
├── model_checksum.sha256                # SHA-256 integrity manifest for model bundle
├── model_evaluation.json                # Measured CV, test, temporal & segment evaluation metrics
├── index.html                           # Responsive 10-page web UI
├── static/
│   ├── app.js                           # Client logic, dependent dropdowns & API integration
│   ├── styles.css                       # Dark/Light themes & print report styling
│   └── viewer3d.js                      # Three.js 3D studio viewer with offline SVG fallback
├── data/
│   ├── indian_used_cars_benchmark.csv   # Calibrated Indian benchmark dataset (23,446 raw rows)
│   ├── market_listings_sample.json      # Labelled historical sample listings (CarDekho/Spinny/CARS24/CarWale)
│   └── DATASET_DOCUMENTATION.md         # Dataset disclosure, acquisition & bias documentation
├── docs/
│   ├── MODEL_EVALUATION_REPORT.md       # Actual measured ML validation & error analysis report
│   ├── API_DOCUMENTATION.md             # REST API specification
│   └── DEPLOYMENT.md                    # Local & cloud deployment instructions
├── scripts/
│   └── build_data.py                    # Catalog & benchmark dataset builder
├── tests/
│   └── test_cartruth.py                 # 15 unit, ASGI HTTP integration & security tests
├── requirements.txt                     # Python dependencies
├── .env.example                         # Environment variable template
├── run.sh                               # One-click macOS/Linux launch script
├── JUDGES_PITCH_GUIDE.md                # Pitch script, 3-min demo & judge Q&A
└── README.md                            # Complete project documentation
```

---

## Local Installation & Exact macOS Terminal Commands

```bash
# 1. Navigate to the project folder
cd /Users/adityagarg/Desktop/n/cartruth_ai_final

# 2. (Recommended) Create and activate a virtual environment
python3 -m venv .venv
source .venv/bin/activate

# 3. Install Python dependencies
pip install -r requirements.txt

# 4. (Optional on macOS if you want XGBoost enabled in model comparison)
# brew install libomp

# 5. Train & evaluate the ML price models (generates bundle, checksum & evaluation report)
python3 train_price_model.py

# 6. Run the automated test suite (15 unit, ASGI HTTP & security tests)
python3 tests/test_cartruth.py

# 7. Start the FastAPI server
python3 -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Then open **`http://127.0.0.1:8000`** (and Swagger API docs at **`http://127.0.0.1:8000/docs`**).

---

## Security Protections & Limitations

- **Implemented Protections:** Pydantic v2 schema bounds, HTML/XSS escaping, parameterized SQLite queries, SHA-256 verification before `joblib.load`, restricted CORS allowlist, per-IP sliding-window rate limiting, security response headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`), and prompt-injection filtering in the AI assistant.
- **Disclosed Limitations:** Offline VAHAN/NCRB and marketplace comparisons use clearly labelled demo/sample data rather than private government or scraped marketplace APIs. Physical chassis, flood, and mechanical inspection remains mandatory before purchase.
