
from pathlib import Path
import sqlite3
import csv

from fastapi import FastAPI, HTTPException, Query

ROOT = Path(__file__).resolve().parent
DB_PATH = ROOT / "finsight.db"
ANOMALY_PATH = ROOT / "outputs" / "anomaly_results.csv"

app = FastAPI(
    title="FinSight AI API",
    description="Financial Intelligence and ML API",
    version="1.0.0"
)


@app.get("/")
def home():
    return {"project": "FinSight AI", "status": "running", "version": "1.0.0"}


@app.get("/health")
def health():
    return {"status": "healthy", "database": DB_PATH.exists()}


@app.get("/summary")
def financial_summary():
    try:
        with sqlite3.connect(DB_PATH) as conn:
            row = conn.execute("""
                SELECT COUNT(*),
                COALESCE(SUM(CASE WHEN transaction_type='Credit' THEN amount ELSE 0 END),0),
                COALESCE(SUM(CASE WHEN transaction_type='Debit' THEN amount ELSE 0 END),0)
                FROM transactions
            """).fetchone()

        return {
            "total_transactions": row[0],
            "total_credit": row[1],
            "total_debit": row[2],
            "net_balance": row[1] - row[2]
        }
    except sqlite3.Error as error:
        raise HTTPException(500, str(error))


@app.get("/transactions")
def get_transactions(
    category: str | None = None,
    transaction_type: str | None = None,
    limit: int = Query(default=100, ge=1, le=1000)
):
    query = "SELECT * FROM transactions WHERE 1=1"
    params = []

    if category:
        query += " AND category=?"
        params.append(category)

    if transaction_type:
        query += " AND transaction_type=?"
        params.append(transaction_type)

    query += " ORDER BY date DESC LIMIT ?"
    params.append(limit)

    try:
        with sqlite3.connect(DB_PATH) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(query, params).fetchall()

        return {"count": len(rows), "transactions": [dict(r) for r in rows]}
    except sqlite3.Error as error:
        raise HTTPException(500, str(error))


@app.get("/anomalies")
def get_anomalies():
    if not ANOMALY_PATH.exists():
        raise HTTPException(404, "Run ML model first")

    with open(ANOMALY_PATH, encoding="utf-8") as file:
        records = list(csv.DictReader(file))

    anomalies = [
        r for r in records
        if r.get("anomaly_status") == "Potential Anomaly"
    ]

    return {
        "total_anomalies": len(anomalies),
        "results": anomalies,
        "notice": "Potential anomalies are not confirmed fraud."
    }
