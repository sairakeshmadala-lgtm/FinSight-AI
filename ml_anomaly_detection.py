
from pathlib import Path
import sqlite3
import logging

import joblib
import pandas as pd

from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import StandardScaler, OneHotEncoder
from sklearn.ensemble import IsolationForest
from sklearn.pipeline import Pipeline

# Project paths
ROOT = Path(__file__).resolve().parent
DB_PATH = ROOT / "finsight.db"
MODEL_DIR = ROOT / "models"
OUTPUT_DIR = ROOT / "outputs"

MODEL_DIR.mkdir(exist_ok=True)
OUTPUT_DIR.mkdir(exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)


def load_transactions():
    """Load transaction data from SQLite."""

    if not DB_PATH.exists():
        raise FileNotFoundError(f"Database not found: {DB_PATH}")

    with sqlite3.connect(DB_PATH) as connection:
        df = pd.read_sql_query(
            "SELECT * FROM transactions",
            connection
        )

    if df.empty:
        raise ValueError("No transactions found in database.")

    required = [
        "transaction_id",
        "date",
        "customer_id",
        "amount",
        "transaction_type",
        "category"
    ]

    missing = set(required) - set(df.columns)

    if missing:
        raise ValueError(f"Missing columns: {missing}")

    logging.info("Loaded %s transactions", len(df))
    return df


def prepare_features(df):
    """Clean data and engineer ML features."""

    df = df.copy()

    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df["amount"] = pd.to_numeric(df["amount"], errors="coerce")

    for column in ["customer_id", "category", "transaction_type"]:
        df[column] = df[column].astype("string").str.strip()

    df["transaction_type"] = df["transaction_type"].str.title()

    df = df.dropna(
        subset=[
            "transaction_id",
            "date",
            "customer_id",
            "amount",
            "category",
            "transaction_type"
        ]
    ).copy()

    df = df[
        (df["amount"] > 0) &
        (df["transaction_type"].isin(["Credit", "Debit"]))
    ].copy()

    if len(df) < 5:
        raise ValueError("At least 5 valid records are required.")

    # Feature engineering
    df["day_of_week"] = df["date"].dt.day_of_week
    df["day_of_month"] = df["date"].dt.day
    df["is_credit"] = (
        df["transaction_type"] == "Credit"
    ).astype(int)

    return df


def train_model(df):
    """Train an Isolation Forest anomaly detection model."""

    numeric_features = [
        "amount",
        "day_of_week",
        "day_of_month",
        "is_credit"
    ]

    categorical_features = [
        "transaction_type",
        "category",
        "customer_id"
    ]

    features = df[
        numeric_features + categorical_features
    ]

    preprocessor = ColumnTransformer(
        transformers=[
            (
                "numeric",
                StandardScaler(),
                numeric_features
            ),
            (
                "categorical",
                OneHotEncoder(handle_unknown="ignore"),
                categorical_features
            )
        ]
    )

    anomaly_model = Pipeline(
        steps=[
            ("preprocessor", preprocessor),
            (
                "model",
                IsolationForest(
                    n_estimators=200,
                    contamination=0.10,
                    random_state=42
                )
            )
        ]
    )

    anomaly_model.fit(features)

    predictions = anomaly_model.predict(features)
    scores = -anomaly_model.decision_function(features)

    results = df.copy()

    results["anomaly_prediction"] = predictions
    results["anomaly_score"] = scores.round(5)

    results["anomaly_status"] = results[
        "anomaly_prediction"
    ].map({
        -1: "Potential Anomaly",
        1: "Normal"
    })

    return anomaly_model, results


def save_outputs(model, results):
    """Save model and prediction results."""

    model_path = MODEL_DIR / "isolation_forest.joblib"
    results_path = OUTPUT_DIR / "anomaly_results.csv"

    joblib.dump(model, model_path)

    results.to_csv(results_path, index=False)

    logging.info("Model saved: %s", model_path)
    logging.info("Results saved: %s", results_path)

    return model_path, results_path


def main():
    print("\n===== FINSIGHT AI - MACHINE LEARNING =====")

    try:
        df = load_transactions()
        clean_df = prepare_features(df)

        model, results = train_model(clean_df)

        model_path, results_path = save_outputs(
            model,
            results
        )

        anomalies = results[
            results["anomaly_prediction"] == -1
        ]

        print("\nML EXECUTION SUCCESSFUL")
        print(f"Total transactions : {len(results)}")
        print(f"Potential anomalies: {len(anomalies)}")
        print(f"Normal transactions: {len(results) - len(anomalies)}")

        print("\nAnomaly Results:")
        print(
            results[
                [
                    "transaction_id",
                    "amount",
                    "category",
                    "anomaly_score",
                    "anomaly_status"
                ]
            ].to_string(index=False)
        )

        print(f"\nModel saved   : {model_path}")
        print(f"Results saved : {results_path}")

        print(
            "\nNOTE: Anomalies are model-identified unusual records, "
            "not confirmed fraud."
        )

    except Exception:
        logging.exception("Machine Learning execution failed")
        raise


if __name__ == "__main__":
    main()
