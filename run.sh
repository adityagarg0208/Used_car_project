#!/usr/bin/env bash
# ============================================================
# CarTruth — Know the Car Before You Buy
# One-click macOS / Linux startup script
# ============================================================

set -e

DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
cd "$DIR"

echo "============================================================"
echo "Starting CarTruth Platform..."
echo "============================================================"

if ! command -v python3 &> /dev/null; then
    echo "Python3 is required (3.9+)."
    exit 1
fi

python3 -c "import fastapi, uvicorn, pydantic, pandas, sklearn, joblib, numpy" 2>/dev/null || {
    echo "Installing dependencies from requirements.txt..."
    pip3 install -r requirements.txt
}

if [ ! -f "price_model_bundle.joblib" ]; then
    echo "Training ML price estimator..."
    python3 train_price_model.py
fi

(
    sleep 1.2
    if command -v open &> /dev/null; then
        open "http://127.0.0.1:8000"
    elif command -v xdg-open &> /dev/null; then
        xdg-open "http://127.0.0.1:8000"
    fi
) &

echo "CarTruth UI:   http://127.0.0.1:8000"
echo "Swagger Docs:  http://127.0.0.1:8000/docs"
echo "============================================================"

python3 -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload
