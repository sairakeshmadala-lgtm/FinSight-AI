import csv
import os
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent

def main():
    data_dir = ROOT / "data"
    data_dir.mkdir(exist_ok=True)

    demo_csv = data_dir / "finsight_demo_transactions.csv"

    categories = [
        "Food", "Travel", "Shopping",
        "Salary", "Utilities", "Rent"
    ]

    today = date.today()
    rows = []

    for i in range(1, 51):
        amount = 250 + ((i * 719) % 7500)

        if i == 50:
            amount = 92000

        category = categories[(i - 1) % len(categories)]
        transaction_type = (
            "Credit" if category == "Salary" or i % 4 == 0 else "Debit"
        )

        rows.append({
            "transaction_id": f"DEMO{i:04d}",
            "date": (today - timedelta(days=(i - 1) % 14)).isoformat(),
            "customer_id": f"DEMO_CUST_{((i - 1) % 10) + 1:02d}",
            "amount": amount,
            "transaction_type": transaction_type,
            "category": category
        })

    with demo_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)

    env = os.environ.copy()
    env["FINSIGHT_SOURCE_CSV"] = str(demo_csv)
    env["FINSIGHT_DB_PATH"] = str(ROOT / "finsight.db")
    env["FINSIGHT_LOG_DIR"] = str(ROOT / "logs")

    print("Preparing synthetic demo transactions...")
    subprocess.run(
        [sys.executable, str(ROOT / "database_files" / "db_loader.py")],
        cwd=ROOT, env=env, check=True
    )

    print("Preparing ML anomaly results...")
    subprocess.run(
        [sys.executable, str(ROOT / "ml_anomaly_detection.py")],
        cwd=ROOT, env=env, check=True
    )

    print("Demo database and ML outputs are ready.")

if __name__ == "__main__":
    main()