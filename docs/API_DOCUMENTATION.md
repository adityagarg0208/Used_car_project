# CarTruth REST API Documentation

Interactive Swagger UI is served automatically at **`http://127.0.0.1:8000/docs`** (and ReDoc at **`/redoc`**).

## Endpoints

| Method | Path | Description |
|---|---|---|
| `GET` | `/` | Serves the responsive frontend SPA (`index.html`). |
| `GET` | `/api/health` | Returns backend health, ML SHA-256 verification status, catalog count, and online agents. |
| `GET` | `/api/catalog` | Returns `car_catalog.json` (16 Indian manufacturers, models, variants, fuels, transmissions, service intervals). |
| `GET` | `/api/model-metrics` | Returns measured ML evaluation metrics (`model_evaluation.json`), CV scores, permutation importance, and segment error analysis. |
| `GET` | `/api/market-comparisons?model=...&year=...` | Returns clearly labelled historical sample market listings for comparison. |
| `POST` | `/api/analyze` | Runs the complete 5-agent + ML valuation + 13-rule red-flag detector + 0–100 risk score + 1/3/5-yr maintenance/TCO + negotiation plan. |
| `POST` | `/api/predict-price` | Standalone ML fair-price estimation with 80% quantile prediction interval and local explanation drivers. |
| `POST` | `/api/maintenance-tco` | Computes 1, 3, and 5-year maintenance cost ranges (11 components) and multi-year TCO for a given annual km. |
| `POST` | `/api/compare` | Side-by-side comparison of 2–3 vehicles with priority-weighted recommendation (`balanced`, `lowest_maintenance`, `lowest_tco`, `lowest_risk`). |
| `POST` | `/api/assistant` | Grounded Q&A automotive assistant supporting English (`en`) and Hindi (`hi`) with prompt-injection sanitization. |
| `GET` | `/api/cars` | Lists all Verified Garage vehicles from SQLite (`cartruth.db`). |
| `POST` | `/api/cars` | Verifies and publishes a vehicle to the Verified Garage (blocks impossible OEM specs or NCRB demo stolen vehicles). |
| `POST` | `/api/cars/{car_id}/service` | Appends a service record to SQLite; enforces **Monotonic Odometer Lock** (`HTTP 400` if `km < current_km`). |
| `GET` / `POST` | `/api/reports` | Retrieves or saves buyer reality-check dossiers in SQLite. |
