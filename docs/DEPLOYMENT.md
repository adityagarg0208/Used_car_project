# CarTruth Deployment Guide

## 1. Local Development / Hackathon Demo (macOS)

```bash
cd cartruth_ai_final
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python3 train_price_model.py
python3 -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000` in your browser.

## 2. Optional XGBoost on macOS

If you want `XGBRegressor` included in the model comparison benchmark on Apple Silicon / macOS:
```bash
brew install libomp
python3 train_price_model.py
```

## 3. Production / Cloud Deployment (Render, Railway, Fly.io, or Docker)

1. Copy `.env.example` to `.env` and set `CARTRUTH_ALLOWED_ORIGINS` to your production domain (e.g. `https://cartruth.yourdomain.com`).
2. Start command:
   ```bash
   uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 2
   ```
3. Mount persistent storage for `cartruth.db` (or migrate `database.py` connection string to PostgreSQL for multi-instance scaling).
4. Ensure HTTPS termination at your reverse proxy (Nginx / Caddy / Cloud Load Balancer).
