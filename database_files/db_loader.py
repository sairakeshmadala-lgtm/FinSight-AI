
import os
import json
import time
import sqlite3
import logging

from pathlib import Path
from datetime import datetime

import pandas as pd


# =====================================================
# 1. CONFIGURATION
# =====================================================

ROOT = Path(__file__).resolve().parents[1]

CSV_PATH = Path(
    os.getenv(
        "FINSIGHT_SOURCE_CSV",
        str(ROOT / "data" / "transactions.csv")
    )
).expanduser()

DB_PATH = Path(
    os.getenv(
        "FINSIGHT_DB_PATH",
        str(ROOT / "finsight.db")
    )
).expanduser()

LOG_DIR = Path(
    os.getenv(
        "FINSIGHT_LOG_DIR",
        str(ROOT / "logs")
    )
).expanduser()

LOG_DIR.mkdir(parents=True, exist_ok=True)

BATCH_SIZE = int(os.getenv("FINSIGHT_BATCH_SIZE", "1000"))
MAX_RETRIES = int(os.getenv("FINSIGHT_MAX_RETRIES", "3"))
RETRY_DELAY_SECONDS = float(
    os.getenv("FINSIGHT_RETRY_DELAY_SECONDS", "2")
)

if BATCH_SIZE <= 0:
    raise ValueError("BATCH_SIZE must be greater than zero")

if MAX_RETRIES <= 0:
    raise ValueError("MAX_RETRIES must be greater than zero")

if RETRY_DELAY_SECONDS < 0:
    raise ValueError("RETRY_DELAY_SECONDS cannot be negative")


# =====================================================
# 2. LOGGING
# =====================================================

logging.basicConfig(
    filename=LOG_DIR / "etl.log",
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)


# =====================================================
# 3. COLUMN CONFIGURATION
# =====================================================

REQUIRED_COLUMNS = [
    "transaction_id",
    "date",
    "customer_id",
    "amount",
    "transaction_type",
    "category"
]

TRANSACTION_COLUMNS = REQUIRED_COLUMNS.copy()


# =====================================================
# 4. DATA EXTRACTION
# =====================================================

def extract_data():
    """Extract transaction data from CSV."""

    logging.info("ETL extraction started")

    if not CSV_PATH.exists():
        raise FileNotFoundError(
            f"CSV not found: {CSV_PATH}"
        )

    df = pd.read_csv(CSV_PATH)

    df.columns = (
        df.columns.astype(str)
        .str.strip()
        .str.lower()
    )

    missing = set(REQUIRED_COLUMNS) - set(df.columns)

    if missing:
        raise ValueError(
            f"Missing columns: {missing}"
        )

    logging.info(
        "Extracted %s source records",
        len(df)
    )

    return df[REQUIRED_COLUMNS].copy()


# =====================================================
# 5. DATA TRANSFORMATION AND VALIDATION
# =====================================================

def transform_data(df):
    """Clean and validate transaction data."""

    df = df.copy()

    for col in [
        "transaction_id",
        "customer_id",
        "category"
    ]:
        df[col] = (
            df[col]
            .astype("string")
            .str.strip()
        )

    df["transaction_type"] = (
        df["transaction_type"]
        .astype("string")
        .str.strip()
        .str.title()
    )

    df["date"] = pd.to_datetime(
        df["date"],
        format="mixed",
        errors="coerce"
    )

    df["amount"] = pd.to_numeric(
        df["amount"],
        errors="coerce"
    )

    reasons = [[] for _ in range(len(df))]

    for pos, (_, row) in enumerate(df.iterrows()):

        for col in [
            "transaction_id",
            "customer_id",
            "category"
        ]:
            if pd.isna(row[col]) or not row[col]:
                reasons[pos].append(
                    f"Missing {col}"
                )

        if pd.isna(row["date"]):
            reasons[pos].append(
                "Invalid or missing date"
            )

        if (
            pd.isna(row["amount"])
            or row["amount"] <= 0
        ):
            reasons[pos].append(
                "Invalid amount"
            )

        if (
            pd.isna(row["transaction_type"])
            or row["transaction_type"] not in [
                "Credit",
                "Debit"
            ]
        ):
            reasons[pos].append(
                "Invalid transaction type"
            )

    # Detect duplicate IDs in incoming CSV

    duplicate_mask = (
        df["transaction_id"]
        .duplicated(keep="first")
    )

    for pos in range(len(df)):
        if duplicate_mask.iloc[pos]:
            reasons[pos].append(
                "Duplicate transaction ID in source"
            )

    rejected_mask = [
        bool(reason)
        for reason in reasons
    ]

    rejected_series = pd.Series(
        rejected_mask,
        index=df.index
    )

    valid_df = df.loc[
        ~rejected_series
    ].copy()

    rejected_df = df.loc[
        rejected_series
    ].copy()

    if not rejected_df.empty:
        rejected_df["rejection_reason"] = [
            "; ".join(reason)
            for reason, rejected in zip(
                reasons,
                rejected_mask
            )
            if rejected
        ]

    valid_df["date"] = (
        valid_df["date"]
        .dt.strftime("%Y-%m-%d")
    )

    valid_df["amount"] = (
        valid_df["amount"]
        .astype(float)
    )

    logging.info(
        "Transformation completed | valid=%s | rejected=%s",
        len(valid_df),
        len(rejected_df)
    )

    return valid_df, rejected_df


# =====================================================
# 6. DATABASE INITIALIZATION
# =====================================================

def initialize_database(conn):
    """Create database tables and indexes."""

    conn.execute("""
        CREATE TABLE IF NOT EXISTS transactions (
            transaction_id TEXT PRIMARY KEY,
            date TEXT NOT NULL,
            customer_id TEXT NOT NULL,
            amount REAL NOT NULL,
            transaction_type TEXT NOT NULL,
            category TEXT NOT NULL
        )
    """)

    conn.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS
        idx_transactions_id
        ON transactions(transaction_id)
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS etl_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_time TEXT,
            source_rows INTEGER,
            valid_rows INTEGER,
            rejected_rows INTEGER,
            loaded_rows INTEGER
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS rejected_transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            transaction_id TEXT,
            rejection_reason TEXT,
            raw_record TEXT,
            rejected_at TEXT
        )
    """)


# =====================================================
# 7. BATCH PROCESSING + INCREMENTAL UPSERT
# =====================================================

def load_valid_records(conn, valid_df):
    """Insert new or update changed transactions in batches."""

    if valid_df.empty:
        return 0

    records = list(
        valid_df[TRANSACTION_COLUMNS].itertuples(
            index=False,
            name=None
        )
    )

    query = """
        INSERT INTO transactions (
            transaction_id,
            date,
            customer_id,
            amount,
            transaction_type,
            category
        )
        VALUES (?, ?, ?, ?, ?, ?)

        ON CONFLICT(transaction_id) DO UPDATE SET
            date = excluded.date,
            customer_id = excluded.customer_id,
            amount = excluded.amount,
            transaction_type = excluded.transaction_type,
            category = excluded.category

        WHERE
            transactions.date IS NOT excluded.date
            OR transactions.customer_id IS NOT excluded.customer_id
            OR transactions.amount IS NOT excluded.amount
            OR transactions.transaction_type IS NOT excluded.transaction_type
            OR transactions.category IS NOT excluded.category
    """

    loaded_count = 0

    for start in range(
        0,
        len(records),
        BATCH_SIZE
    ):

        batch = records[
            start:start + BATCH_SIZE
        ]

        before = conn.total_changes

        conn.executemany(
            query,
            batch
        )

        batch_changes = (
            conn.total_changes - before
        )

        loaded_count += batch_changes

        logging.info(
            "Batch processed | records=%s | inserted_or_updated=%s",
            len(batch),
            batch_changes
        )

    return loaded_count


# =====================================================
# 8. REJECTED RECORD STORAGE
# =====================================================

def store_rejected_records(conn, rejected_df):
    """Store rejected records without duplicate entries."""

    if rejected_df.empty:
        return

    timestamp = datetime.now().isoformat(
        timespec="seconds"
    )

    for _, row in rejected_df.iterrows():

        transaction_id = str(
            row.get("transaction_id", "")
        )

        rejection_reason = row[
            "rejection_reason"
        ]

        raw_record = json.dumps({
            key: (
                None if pd.isna(value)
                else str(value)
            )
            for key, value in row.drop(
                labels=["rejection_reason"]
            ).items()
        })

        conn.execute("""
            INSERT INTO rejected_transactions (
                transaction_id,
                rejection_reason,
                raw_record,
                rejected_at
            )
            SELECT ?, ?, ?, ?

            WHERE NOT EXISTS (
                SELECT 1
                FROM rejected_transactions
                WHERE transaction_id = ?
                AND rejection_reason = ?
                AND raw_record = ?
            )
        """, (
            transaction_id,
            rejection_reason,
            raw_record,
            timestamp,
            transaction_id,
            rejection_reason,
            raw_record
        ))


# =====================================================
# 9. DATABASE LOADING AND ETL AUDIT
# =====================================================

def load_data(
    valid_df,
    rejected_df,
    started_at=None,
    retry_attempts=1
):
    """Load transactions and save ETL monitoring metrics."""

    with sqlite3.connect(DB_PATH, timeout=30) as conn:
        conn.execute("PRAGMA busy_timeout = 30000")
        initialize_database(conn)

        existing = {
            row[1]
            for row in conn.execute(
                "PRAGMA table_info(etl_runs)"
            ).fetchall()
        }

        migrations = {
            "status": "TEXT NOT NULL DEFAULT 'SUCCESS'",
            "duration_seconds": "REAL NOT NULL DEFAULT 0",
            "retry_attempts": "INTEGER NOT NULL DEFAULT 1",
            "error_message": "TEXT"
        }

        for column, definition in migrations.items():
            if column not in existing:
                conn.execute(
                    f"ALTER TABLE etl_runs ADD COLUMN {column} {definition}"
                )

        loaded_count = load_valid_records(conn, valid_df)
        store_rejected_records(conn, rejected_df)

        source_count = len(valid_df) + len(rejected_df)
        timestamp = datetime.now().isoformat(timespec="seconds")

        duration_seconds = (
            time.perf_counter() - started_at
            if started_at is not None
            else 0.0
        )

        conn.execute("""
            INSERT INTO etl_runs (
                run_time, source_rows, valid_rows,
                rejected_rows, loaded_rows, status,
                duration_seconds, retry_attempts, error_message
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            timestamp,
            source_count,
            len(valid_df),
            len(rejected_df),
            loaded_count,
            "SUCCESS",
            duration_seconds,
            retry_attempts,
            None
        ))

    logging.info(
        "ETL monitoring saved | duration=%.3f | retries=%s",
        duration_seconds,
        retry_attempts
    )

    return loaded_count

def record_failed_run(
    source_rows,
    valid_rows,
    rejected_rows,
    duration_seconds,
    retry_attempts,
    error_message
):
    """Persist failed ETL execution details."""

    with sqlite3.connect(DB_PATH, timeout=30) as conn:
        conn.execute("PRAGMA busy_timeout = 30000")
        initialize_database(conn)

        existing = {
            row[1]
            for row in conn.execute(
                "PRAGMA table_info(etl_runs)"
            ).fetchall()
        }

        migrations = {
            "status": "TEXT NOT NULL DEFAULT 'SUCCESS'",
            "duration_seconds": "REAL NOT NULL DEFAULT 0",
            "retry_attempts": "INTEGER NOT NULL DEFAULT 1",
            "error_message": "TEXT"
        }

        for column, definition in migrations.items():
            if column not in existing:
                conn.execute(
                    f"ALTER TABLE etl_runs ADD COLUMN {column} {definition}"
                )

        conn.execute("""
            INSERT INTO etl_runs (
                run_time, source_rows, valid_rows,
                rejected_rows, loaded_rows, status,
                duration_seconds, retry_attempts, error_message
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            datetime.now().isoformat(timespec="seconds"),
            source_rows,
            valid_rows,
            rejected_rows,
            0,
            "FAILED",
            duration_seconds,
            retry_attempts,
            str(error_message)[:1000]
        ))

def run_pipeline():
    """Execute ETL with monitoring and database retry recovery."""

    start_time = time.perf_counter()
    attempts_used = 0

    print("\n===== FINSIGHT AI ETL PIPELINE =====")
    logging.info("ETL pipeline started")

    try:
        raw_df = extract_data()

        valid_df, rejected_df = transform_data(raw_df)

        loaded = 0

        for attempt in range(1, MAX_RETRIES + 1):
            attempts_used = attempt

            try:
                loaded = load_data(valid_df, rejected_df, started_at=start_time, retry_attempts=attempt)

                logging.info(
                    "Database load succeeded on attempt %s",
                    attempt
                )
                break

            except sqlite3.OperationalError as error:
                logging.warning(
                    "Database attempt %s/%s failed: %s",
                    attempt,
                    MAX_RETRIES,
                    error
                )

                if attempt == MAX_RETRIES:
                    raise

                time.sleep(RETRY_DELAY_SECONDS)

        if not rejected_df.empty:
            rejected_path = ROOT / "data" / "rejected_transactions.csv"
            rejected_df.to_csv(rejected_path, index=False)

        duration = time.perf_counter() - start_time

        logging.info(
            "ETL STATUS=SUCCESS | duration=%.3f seconds | attempts=%s",
            duration,
            attempts_used
        )

        print("\nETL EXECUTION SUCCESSFUL")
        print(f"Source records : {len(raw_df)}")
        print(f"Valid records  : {len(valid_df)}")
        print(f"Rejected       : {len(rejected_df)}")
        print(f"Loaded records : {loaded}")
        print(f"Batch size     : {BATCH_SIZE}")
        print(f"Retry attempts : {attempts_used}")
        print(f"Duration       : {duration:.3f} seconds")
        print(f"Database       : {DB_PATH}")
        print(f"Logs           : {LOG_DIR / 'etl.log'}")

    except Exception as error:
        duration = time.perf_counter() - start_time

        try:
            record_failed_run(
                source_rows=len(raw_df) if "raw_df" in locals() else 0,
                valid_rows=len(valid_df) if "valid_df" in locals() else 0,
                rejected_rows=len(rejected_df) if "rejected_df" in locals() else 0,
                duration_seconds=duration,
                retry_attempts=attempts_used,
                error_message=error
            )
        except Exception:
            logging.exception("Could not persist failed ETL audit")
        logging.exception(
            "ETL STATUS=FAILED | duration=%.3f seconds | attempts=%s",
            duration,
            attempts_used
        )

        print(f"\nETL ERROR: {error}")
        raise



# =====================================================
# 11. EXECUTION ENTRY POINT
# =====================================================

if __name__ == "__main__":
    run_pipeline()
