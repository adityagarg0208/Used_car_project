"""
CarTruth — SQLite Persistence & Monotonic Odometer Ledger
=========================================================
Replaces raw JSON file writes with parameterized SQLite storage for:
1. Verified Garage vehicle listings
2. Append-only service history records with strict Monotonic Odometer Lock
3. Saved buyer vehicle analysis reports

All queries use parameterized placeholders (?) to prevent SQL injection.
"""

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from typing import Any, Dict, List, Optional

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "cartruth.db")
SEED_LISTINGS_PATH = os.path.join(BASE_DIR, "listings.json")


@contextmanager
def get_conn():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS listings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                reg_number TEXT NOT NULL,
                model_key TEXT NOT NULL,
                car_json TEXT NOT NULL,
                report_json TEXT NOT NULL
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS service_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                listing_id INTEGER NOT NULL,
                service_date TEXT NOT NULL,
                odometer_km INTEGER NOT NULL,
                work TEXT NOT NULL,
                bill_verified INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                FOREIGN KEY (listing_id) REFERENCES listings(id)
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS saved_reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                report_uid TEXT UNIQUE NOT NULL,
                created_at TEXT NOT NULL,
                title TEXT NOT NULL,
                reg_number TEXT NOT NULL,
                model_key TEXT NOT NULL,
                asking_price INTEGER NOT NULL,
                risk_score INTEGER NOT NULL,
                payload_json TEXT NOT NULL
            )
            """
        )

        cur.execute("SELECT COUNT(*) AS cnt FROM listings")
        if cur.fetchone()["cnt"] == 0 and os.path.exists(SEED_LISTINGS_PATH):
            try:
                with open(SEED_LISTINGS_PATH, "r", encoding="utf-8") as f:
                    seeded = json.load(f)
                for item in seeded:
                    car = item.get("car", {})
                    report = item.get("report", {})
                    created_at = item.get("created_at") or datetime.now().strftime("%Y-%m-%d %H:%M")
                    cur.execute(
                        """
                        INSERT INTO listings (created_at, reg_number, model_key, car_json, report_json)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (
                            created_at,
                            str(car.get("reg_number", "")).upper(),
                            str(car.get("model", "")),
                            json.dumps(car),
                            json.dumps(report),
                        ),
                    )
                    listing_id = cur.lastrowid
                    for svc in car.get("service_history", []):
                        cur.execute(
                            """
                            INSERT INTO service_records (listing_id, service_date, odometer_km, work, bill_verified, created_at)
                            VALUES (?, ?, ?, ?, ?, ?)
                            """,
                            (
                                listing_id,
                                str(svc.get("date", "")),
                                int(svc.get("km", 0)),
                                str(svc.get("work", "")),
                                1 if svc.get("bill_verified") else 0,
                                created_at,
                            ),
                        )
            except Exception:
                pass


def get_all_listings() -> List[Dict[str, Any]]:
    init_db()
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, created_at, car_json, report_json FROM listings ORDER BY id ASC"
        ).fetchall()
        out = []
        for row in rows:
            car = json.loads(row["car_json"])
            report = json.loads(row["report_json"])
            svc_rows = conn.execute(
                """
                SELECT service_date, odometer_km, work, bill_verified
                FROM service_records
                WHERE listing_id = ?
                ORDER BY odometer_km ASC, id ASC
                """,
                (row["id"],),
            ).fetchall()
            if svc_rows:
                car["service_history"] = [
                    {
                        "date": s["service_date"],
                        "km": int(s["odometer_km"]),
                        "work": s["work"],
                        "bill_verified": bool(s["bill_verified"]),
                    }
                    for s in svc_rows
                ]
            out.append(
                {
                    "id": int(row["id"]),
                    "created_at": row["created_at"],
                    "car": car,
                    "report": report,
                }
            )
        return out


def create_listing(car: Dict[str, Any], report: Dict[str, Any]) -> int:
    init_db()
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO listings (created_at, reg_number, model_key, car_json, report_json)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                now_str,
                str(car.get("reg_number", "")).upper(),
                str(car.get("model", "")),
                json.dumps(car),
                json.dumps(report),
            ),
        )
        listing_id = int(cur.lastrowid)
        for svc in car.get("service_history", []) or []:
            cur.execute(
                """
                INSERT INTO service_records (listing_id, service_date, odometer_km, work, bill_verified, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    listing_id,
                    str(svc.get("date", now_str[:10])),
                    int(svc.get("km", car.get("odometer_km", 0))),
                    str(svc.get("work", "Initial Inspection")),
                    1 if svc.get("bill_verified") else 0,
                    now_str,
                ),
            )
        return listing_id


def append_service_record_monotonic(
    listing_id: int, service_date: str, km: int, work: str, bill_verified: bool, reanalyze_fn
) -> Dict[str, Any]:
    init_db()
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    with get_conn() as conn:
        row = conn.execute(
            "SELECT id, car_json FROM listings WHERE id = ?", (listing_id,)
        ).fetchone()
        if not row:
            return {"found": False}

        car = json.loads(row["car_json"])
        current_km = int(car.get("odometer_km", 0))
        max_svc_row = conn.execute(
            "SELECT MAX(odometer_km) AS max_km FROM service_records WHERE listing_id = ?",
            (listing_id,),
        ).fetchone()
        max_locked_km = max(current_km, int(max_svc_row["max_km"] or 0))

        if km < max_locked_km:
            return {
                "found": True,
                "rollback_blocked": True,
                "locked_km": max_locked_km,
            }

        conn.execute(
            """
            INSERT INTO service_records (listing_id, service_date, odometer_km, work, bill_verified, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (listing_id, service_date, km, work, 1 if bill_verified else 0, now_str),
        )

        svc_rows = conn.execute(
            """
            SELECT service_date, odometer_km, work, bill_verified
            FROM service_records WHERE listing_id = ?
            ORDER BY odometer_km ASC, id ASC
            """,
            (listing_id,),
        ).fetchall()

        car["odometer_km"] = km
        car["service_history"] = [
            {
                "date": s["service_date"],
                "km": int(s["odometer_km"]),
                "work": s["work"],
                "bill_verified": bool(s["bill_verified"]),
            }
            for s in svc_rows
        ]
        new_report = reanalyze_fn(car)

        conn.execute(
            "UPDATE listings SET car_json = ?, report_json = ? WHERE id = ?",
            (json.dumps(car), json.dumps(new_report), listing_id),
        )
        return {"found": True, "rollback_blocked": False, "new_report": new_report}


def save_report(report_uid: str, title: str, reg_number: str, model_key: str, asking_price: int, risk_score: int, payload: Dict[str, Any]) -> None:
    init_db()
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    with get_conn() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO saved_reports
            (report_uid, created_at, title, reg_number, model_key, asking_price, risk_score, payload_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                report_uid,
                now_str,
                title,
                reg_number.upper(),
                model_key,
                int(asking_price),
                int(risk_score),
                json.dumps(payload),
            ),
        )


def list_saved_reports(limit: int = 30) -> List[Dict[str, Any]]:
    init_db()
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT report_uid, created_at, title, reg_number, model_key, asking_price, risk_score, payload_json
            FROM saved_reports
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [
            {
                "report_uid": r["report_uid"],
                "created_at": r["created_at"],
                "title": r["title"],
                "reg_number": r["reg_number"],
                "model_key": r["model_key"],
                "asking_price": int(r["asking_price"]),
                "risk_score": int(r["risk_score"]),
                "payload": json.loads(r["payload_json"]),
            }
            for r in rows
        ]
