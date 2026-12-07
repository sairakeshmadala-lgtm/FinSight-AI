import sqlite3
import pandas as pd
import pytest

from database_files import db_loader


def sample_transactions():
    return pd.DataFrame([
        {
            "transaction_id": "TXN001",
            "date": "2026-12-01",
            "customer_id": "CUST001",
            "amount": 1500,
            "transaction_type": "Credit",
            "category": "Salary",
        },
        {
            "transaction_id": "TXN002",
            "date": "2026-12-02",
            "customer_id": "CUST002",
            "amount": 500,
            "transaction_type": "Debit",
            "category": "Food",
        },
    ])


def test_extract_data_success(tmp_path, monkeypatch):
    csv_path = tmp_path / "transactions.csv"
    sample_transactions().to_csv(csv_path, index=False)
    monkeypatch.setattr(db_loader, "CSV_PATH", csv_path)

    result = db_loader.extract_data()

    assert len(result) == 2
    assert list(result.columns) == db_loader.REQUIRED_COLUMNS


def test_extract_data_missing_columns(tmp_path, monkeypatch):
    csv_path = tmp_path / "transactions.csv"
    pd.DataFrame({"transaction_id": ["TXN001"]}).to_csv(
        csv_path, index=False
    )
    monkeypatch.setattr(db_loader, "CSV_PATH", csv_path)

    with pytest.raises(ValueError, match="Missing columns"):
        db_loader.extract_data()


def test_transform_data_valid_and_invalid_records():
    df = sample_transactions()
    df.loc[1, "amount"] = -500

    valid, rejected = db_loader.transform_data(df)

    assert len(valid) == 1
    assert len(rejected) == 1
    assert rejected.iloc[0]["rejection_reason"] == "Invalid amount"


def test_transform_data_duplicate_transaction_ids():
    df = sample_transactions()
    duplicate = df.iloc[[0]].copy()
    df = pd.concat([df, duplicate], ignore_index=True)

    valid, rejected = db_loader.transform_data(df)

    assert len(valid) == 2
    assert len(rejected) == 1
    assert "Duplicate transaction ID in source" in (
        rejected.iloc[0]["rejection_reason"]
    )


def test_load_data_insert_upsert_and_audit(tmp_path, monkeypatch):
    db_path = tmp_path / "test_finsight.db"
    monkeypatch.setattr(db_loader, "DB_PATH", db_path)

    valid, rejected = db_loader.transform_data(sample_transactions())

    first_loaded = db_loader.load_data(valid, rejected)
    assert first_loaded == 2

    updated = valid.copy()
    updated.loc[updated["transaction_id"] == "TXN001", "amount"] = 2500

    second_loaded = db_loader.load_data(updated, rejected)
    assert second_loaded == 1
    with sqlite3.connect(db_path) as conn:
        amount = conn.execute(
            "SELECT amount FROM transactions WHERE transaction_id = ?",
            ("TXN001",),
        ).fetchone()[0]

        transaction_count = conn.execute(
            "SELECT COUNT(*) FROM transactions"
        ).fetchone()[0]

        run_count = conn.execute(
            "SELECT COUNT(*) FROM etl_runs"
        ).fetchone()[0]

    assert amount == 2500
    assert transaction_count == 2
    assert run_count == 2


def test_load_data_rolls_back_on_failure(tmp_path, monkeypatch):
    db_path = tmp_path / "rollback_test.db"
    monkeypatch.setattr(db_loader, "DB_PATH", db_path)

    valid, _ = db_loader.transform_data(sample_transactions())

    # Deliberately malformed rejected record triggers a load failure.
    invalid_rejected = pd.DataFrame([
        {"transaction_id": "BAD001"}
    ])

    with pytest.raises(KeyError):
        db_loader.load_data(valid, invalid_rejected)

    with sqlite3.connect(db_path) as conn:
        count = conn.execute(
            "SELECT COUNT(*) FROM transactions"
        ).fetchone()[0]

    assert count == 0

def test_rejected_records_are_not_duplicated(tmp_path, monkeypatch):
    db_path = tmp_path / "rejected_test.db"
    monkeypatch.setattr(db_loader, "DB_PATH", db_path)

    df = sample_transactions()
    df.loc[0, "amount"] = -100

    valid, rejected = db_loader.transform_data(df)

    db_loader.load_data(valid, rejected)
    db_loader.load_data(valid, rejected)

    with sqlite3.connect(db_path) as conn:
        count = conn.execute(
            "SELECT COUNT(*) FROM rejected_transactions"
        ).fetchone()[0]

    assert count == 1

def test_incremental_load_updates_existing_transaction(tmp_path, monkeypatch):
    db_path = tmp_path / "incremental_test.db"
    monkeypatch.setattr(db_loader, "DB_PATH", db_path)

    original, rejected = db_loader.transform_data(sample_transactions())
    db_loader.load_data(original, rejected)

    updated_df = sample_transactions()
    updated_df.loc[0, "amount"] = 3000
    updated, rejected = db_loader.transform_data(updated_df)
    db_loader.load_data(updated, rejected)

    with sqlite3.connect(db_path) as conn:
        count = conn.execute(
            "SELECT COUNT(*) FROM transactions"
        ).fetchone()[0]
        amount = conn.execute(
            "SELECT amount FROM transactions WHERE transaction_id = ?",
            ("TXN001",),
        ).fetchone()[0]

    assert count == 2
    assert amount == 3000


def test_extract_data_file_not_found(tmp_path, monkeypatch):
    missing_file = tmp_path / "missing_transactions.csv"
    monkeypatch.setattr(db_loader, "CSV_PATH", missing_file)

    with pytest.raises(FileNotFoundError):
        db_loader.extract_data()

def test_extract_data_empty_csv(tmp_path, monkeypatch):
    empty_file = tmp_path / "empty_transactions.csv"
    empty_file.write_text("", encoding="utf-8")
    monkeypatch.setattr(db_loader, "CSV_PATH", empty_file)

    with pytest.raises(pd.errors.EmptyDataError):
        db_loader.extract_data()

def test_transform_data_invalid_date_and_amount():
    df = sample_transactions()
    df.loc[0, "date"] = "invalid-date"
    df["amount"] = df["amount"].astype("string")
    df.loc[1, "amount"] = "invalid-amount"

    valid, rejected = db_loader.transform_data(df)

    assert len(valid) == 0
    assert len(rejected) == 2

