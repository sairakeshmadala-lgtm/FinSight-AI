
import sqlite3
from pathlib import Path

import requests
import pandas as pd
import streamlit as st


# =====================================================
# 1. APPLICATION CONFIGURATION
# =====================================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DB_PATH = PROJECT_ROOT / "finsight.db"
LOG_PATH = PROJECT_ROOT / "logs" / "etl.log"

API_URL = "http://127.0.0.1:8000"

st.set_page_config(
    page_title="FinSight AI",
    layout="wide"
)

st.title("FinSight AI")
st.subheader("Enterprise Financial Intelligence Dashboard")
st.caption(
    "Transaction Analytics | Financial Insights | Data-driven Decisions"
)


# =====================================================
# 2. DATA LOADING
# =====================================================

# =====================================================
# ETL MONITORING DASHBOARD
# =====================================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]
ETL_DB_PATH = PROJECT_ROOT / "finsight.db"


@st.cache_data(ttl=15)
def load_etl_monitoring():
    if not ETL_DB_PATH.exists():
        return pd.DataFrame()

    with sqlite3.connect(ETL_DB_PATH, timeout=10) as conn:

        columns = {
            row[1]
            for row in conn.execute(
                "PRAGMA table_info(etl_runs)"
            ).fetchall()
        }

        if not columns:
            return pd.DataFrame()

        available = [
            column for column in [
                "id",
                "run_time",
                "source_rows",
                "valid_rows",
                "rejected_rows",
                "loaded_rows",
                "status",
                "duration_seconds",
                "retry_attempts",
                "error_message"
            ]
            if column in columns
        ]

        query = (
            "SELECT " + ", ".join(available)
            + " FROM etl_runs ORDER BY id DESC LIMIT 50"
        )

        return pd.read_sql_query(query, conn)


st.divider()
st.header("ETL Monitoring & Observability")

try:
    etl_history = load_etl_monitoring()

    if etl_history.empty:
        st.info("No ETL monitoring records available.")

    else:
        latest = etl_history.iloc[0]

        status = latest.get("status", "LEGACY")
        duration = latest.get("duration_seconds", 0)
        retries = latest.get("retry_attempts", 0)

        error_messages = (
            etl_history["error_message"].fillna("").astype(str)
            if "error_message" in etl_history.columns
            else pd.Series("", index=etl_history.index)
        )

        failed_mask = (
            etl_history["status"].eq("FAILED")
            if "status" in etl_history.columns
            else pd.Series(False, index=etl_history.index)
        )

        controlled_test_mask = failed_mask & error_messages.str.contains(
            "missing_test_file.csv", case=False, regex=False
        )

        successful_runs = int(etl_history["status"].eq("SUCCESS").sum()) if "status" in etl_history.columns else 0
        controlled_test_failures = int(controlled_test_mask.sum())
        operational_failures = int((failed_mask & ~controlled_test_mask).sum())

        c1, c2, c3, c4, c5, c6 = st.columns(6)
        c1.metric("Total ETL Runs", len(etl_history))
        c2.metric("Successful Runs", successful_runs)
        c3.metric("Operational Failures", operational_failures)
        c4.metric("Controlled Test Failures", controlled_test_failures)
        c5.metric("Latest Duration", f"{float(duration):.3f} sec")
        c6.metric("Retry Attempts", int(retries))

        latest_error = str(latest.get("error_message", "") or "")
        latest_is_controlled_test = (
            status == "FAILED" and "missing_test_file.csv" in latest_error.lower()
        )

        if status == "SUCCESS":
            st.success("Latest ETL execution: SUCCESS")
        elif latest_is_controlled_test:
            st.info("Latest ETL execution: CONTROLLED TEST FAILURE (intentional)")
        elif status == "FAILED":
            st.error("Latest ETL execution: FAILED")
        else:
            st.info(f"Latest ETL execution: {status}")

        if controlled_test_failures:
            st.caption("Controlled test failures are retained in audit history and excluded from operational failure counts.")

        st.subheader("ETL Execution History")

        st.dataframe(
            etl_history,
            width="stretch",
            hide_index=True
        )

        if "duration_seconds" in etl_history.columns:
            st.subheader("ETL Execution Duration Trend")
            st.line_chart(
                etl_history.set_index("id")["duration_seconds"]
                .sort_index()
            )

except Exception as error:
    st.error(f"ETL Monitoring error: {error}")

@st.cache_data(ttl=30)
def load_data():
    response = requests.get(
        f"{API_URL}/transactions",
        params={"limit": 1000},
        timeout=10
    )
    response.raise_for_status()

    records = response.json()["transactions"]
    return pd.DataFrame(records)


@st.cache_data(ttl=15)
def load_etl_history():
    """Read ETL execution history from SQLite."""

    if not DB_PATH.exists():
        return pd.DataFrame(), "Database file not found"

    try:
        with sqlite3.connect(DB_PATH, timeout=10) as conn:
            tables = pd.read_sql_query(
                "SELECT name FROM sqlite_master "
                "WHERE type='table' AND name='etl_runs'",
                conn
            )

            if tables.empty:
                return pd.DataFrame(), "ETL audit table not found"

            history = pd.read_sql_query(
                """
                SELECT
                    id,
                    run_time,
                    source_rows,
                    valid_rows,
                    rejected_rows,
                    loaded_rows
                FROM etl_runs
                ORDER BY id DESC
                LIMIT 50
                """,
                conn
            )

        return history, None

    except sqlite3.Error as error:
        return pd.DataFrame(), str(error)


@st.cache_data(ttl=15)
def load_etl_logs():
    """Read ETL status, retry and duration messages."""

    if not LOG_PATH.exists():
        return []

    try:
        lines = LOG_PATH.read_text(
            encoding="utf-8",
            errors="replace"
        ).splitlines()

        keywords = (
            "ETL STATUS=",
            "Database attempt",
            "Database load succeeded",
            "ETL pipeline started",
            "ETL pipeline completed"
        )

        return [
            line for line in lines
            if any(keyword in line for keyword in keywords)
        ][-20:]

    except OSError:
        return []


# =====================================================
# 3. ETL MONITORING DASHBOARD
# =====================================================

st.divider()
st.header("ETL Execution History & Operational Logs")

history, history_error = load_etl_history()
etl_logs = load_etl_logs()

if not history.empty:

    latest = history.iloc[0]

    st.subheader("Latest ETL Execution")

    m1, m2, m3, m4, m5 = st.columns(5)

    m1.metric(
        "Total ETL Runs",
        len(history)
    )

    m2.metric(
        "Source Records",
        int(latest["source_rows"])
    )

    m3.metric(
        "Valid Records",
        int(latest["valid_rows"])
    )

    m4.metric(
        "Rejected Records",
        int(latest["rejected_rows"])
    )

    m5.metric(
        "Inserted / Updated",
        int(latest["loaded_rows"])
    )

    st.caption(
        f"Latest recorded run: {latest['run_time']}"
    )

else:
    st.info(
        "ETL execution history is not available yet."
    )

    if history_error:
        st.caption(history_error)


# Latest execution status from ETL log

status_events = [
    line for line in etl_logs
    if "ETL STATUS=" in line
]

if status_events:

    latest_status = status_events[-1]

    if "ETL STATUS=SUCCESS" in latest_status:
        st.success("Latest logged ETL status: SUCCESS")
    elif "ETL STATUS=FAILED" in latest_status:
        st.error("Latest logged ETL status: FAILED")

    st.code(latest_status, language="text")

else:
    st.info(
        "No ETL success/failure status event found in the log."
    )


# ETL history table

st.subheader("ETL Execution History")

if not history.empty:

    display_history = history.rename(
        columns={
            "id": "Run ID",
            "run_time": "Execution Time",
            "source_rows": "Source Records",
            "valid_rows": "Valid Records",
            "rejected_rows": "Rejected Records",
            "loaded_rows": "Inserted / Updated"
        }
    )

    st.dataframe(
        display_history,
        width="stretch",
        hide_index=True
    )

else:
    st.info("No ETL runs recorded in the database.")


# Recent ETL operational logs

st.subheader("Recent ETL Operational Events")

if etl_logs:

    st.code(
        "\n".join(reversed(etl_logs)),
        language="text"
    )

else:
    st.info("No matching operational events found in etl.log.")


# =====================================================
# =====================================================
# DATA QUALITY DASHBOARD
# =====================================================

st.divider()
st.header("Data Quality & Validation")

try:
    with sqlite3.connect(ETL_DB_PATH, timeout=10) as conn:

        quality_history = pd.read_sql_query("""
            SELECT
                id,
                run_time,
                source_rows,
                valid_rows,
                rejected_rows
            FROM etl_runs
            ORDER BY id DESC
            LIMIT 50
        """, conn)

        rejection_table = pd.read_sql_query("""
            SELECT name
            FROM sqlite_master
            WHERE type='table'
            AND name='rejected_transactions'
        """, conn)

        rejection_reasons = pd.DataFrame()

        if not rejection_table.empty:
            rejection_reasons = pd.read_sql_query("""
                SELECT
                    rejection_reason,
                    COUNT(*) AS rejected_count
                FROM rejected_transactions
                GROUP BY rejection_reason
                ORDER BY rejected_count DESC
            """, conn)

    if not quality_history.empty:

        latest_quality = quality_history.iloc[0]

        source_count = int(latest_quality["source_rows"])
        valid_count = int(latest_quality["valid_rows"])
        rejected_count = int(latest_quality["rejected_rows"])

        acceptance_rate = (
            valid_count / source_count * 100
            if source_count else 0
        )

        rejection_rate = (
            rejected_count / source_count * 100
            if source_count else 0
        )

        q1, q2, q3, q4 = st.columns(4)

        q1.metric("Source Records", source_count)
        q2.metric("Valid Records", valid_count)
        q3.metric("Rejected Records", rejected_count)
        q4.metric("Acceptance Rate", f"{acceptance_rate:.2f}%")

        st.metric(
            "Rejection Rate",
            f"{rejection_rate:.2f}%"
        )

        st.caption(
            "Acceptance rate reflects the latest ETL run's validation results; "
            "it is not a complete enterprise data-quality score."
        )

        st.subheader("Data Quality History")

        st.dataframe(
            quality_history,
            width="stretch",
            hide_index=True
        )

        st.subheader("Rejection Reasons - Stored Records")

        if not rejection_reasons.empty:
            st.bar_chart(
                rejection_reasons.set_index(
                    "rejection_reason"
                )["rejected_count"]
            )
            st.dataframe(
                rejection_reasons,
                width="stretch",
                hide_index=True
            )
        else:
            st.info("No rejected records are currently stored.")

    else:
        st.info("No ETL quality history is available.")

except Exception as error:
    st.error(f"Data Quality Dashboard error: {error}")

# 4. FINANCIAL ANALYTICS DASHBOARD
# =====================================================

st.divider()
st.header("Financial Analytics")

try:

    df = load_data()

    if df.empty:
        st.warning("No transaction records are available.")
        st.stop()

    df["date"] = pd.to_datetime(
        df["date"],
        errors="coerce"
    )

    df["amount"] = pd.to_numeric(
        df["amount"],
        errors="coerce"
    )

    df = df.dropna(
        subset=["date", "amount"]
    ).copy()

    if df.empty:
        st.warning("No valid transaction records are available.")
        st.stop()

    # -------------------------------------------------
    # Sidebar Filters
    # -------------------------------------------------

    st.sidebar.header("Dashboard Filters")

    min_date = df["date"].min().date()
    max_date = df["date"].max().date()

    selected_dates = st.sidebar.date_input(
        "Select Date Range",
        value=(min_date, max_date),
        min_value=min_date,
        max_value=max_date
    )

    categories = [
        "All"
    ] + sorted(
        df["category"].dropna().unique().tolist()
    )

    selected_category = st.sidebar.selectbox(
        "Select Category",
        categories
    )

    if (
        isinstance(selected_dates, tuple)
        and len(selected_dates) == 2
    ):
        start_date, end_date = selected_dates
    else:
        start_date = end_date = selected_dates

    filtered_df = df[
        (df["date"].dt.date >= start_date)
        & (df["date"].dt.date <= end_date)
    ].copy()

    if selected_category != "All":
        filtered_df = filtered_df[
            filtered_df["category"] == selected_category
        ].copy()

    if filtered_df.empty:
        st.warning("No transactions match the selected filters.")
        st.stop()

    # -------------------------------------------------
    # Financial KPIs
    # -------------------------------------------------

    total_credit = filtered_df.loc[
        filtered_df["transaction_type"] == "Credit",
        "amount"
    ].sum()

    total_debit = filtered_df.loc[
        filtered_df["transaction_type"] == "Debit",
        "amount"
    ].sum()

    net_balance = total_credit - total_debit
    total_transactions = len(filtered_df)

    st.subheader("Financial Overview")

    col1, col2, col3, col4 = st.columns(4)

    col1.metric(
        "Total Credit",
        f"Ã¢â€šÂ¹{total_credit:,.2f}"
    )

    col2.metric(
        "Total Debit",
        f"Ã¢â€šÂ¹{total_debit:,.2f}"
    )

    col3.metric(
        "Net Balance",
        f"Ã¢â€šÂ¹{net_balance:,.2f}"
    )

    col4.metric(
        "Transactions",
        total_transactions
    )

    st.divider()

    # -------------------------------------------------
    # Financial Charts
    # -------------------------------------------------

    left, right = st.columns(2)

    with left:

        st.subheader("Category-wise Spending")

        spending = filtered_df[
            filtered_df["transaction_type"] == "Debit"
        ].groupby("category")["amount"].sum()

        st.bar_chart(spending)

    with right:

        st.subheader("Credit vs Debit")

        trends = filtered_df.groupby(
            "transaction_type"
        )["amount"].sum()

        st.bar_chart(trends)

    # -------------------------------------------------
    # Customer Analysis
    # -------------------------------------------------

    st.subheader("Customer Financial Analysis")

    customer_data = filtered_df.pivot_table(
        index="customer_id",
        columns="transaction_type",
        values="amount",
        aggfunc="sum",
        fill_value=0
    )

    st.dataframe(
        customer_data,
        width="stretch"
    )

    # -------------------------------------------------
    # Transaction Records
    # -------------------------------------------------

    st.subheader("Transaction Records")

    st.dataframe(
        filtered_df,
        width="stretch"
    )

    # -------------------------------------------------
    # ML Anomaly Detection
    # -------------------------------------------------

    st.divider()
    st.subheader("ML Anomaly Detection")

    try:

        anomaly_response = requests.get(
            f"{API_URL}/anomalies",
            timeout=10
        )

        anomaly_response.raise_for_status()

        anomaly_df = pd.DataFrame(
            anomaly_response.json().get("results", [])
        )

        if not anomaly_df.empty:

            anomaly_df = anomaly_df[
                anomaly_df["transaction_id"].isin(
                    filtered_df["transaction_id"]
                )
            ]

        potential = anomaly_df

        st.metric(
            "Potential Anomalies",
            len(potential)
        )

        if not potential.empty:

            st.warning(
                "These are unusual records identified by the model, "
                "not confirmed fraud."
            )

            st.dataframe(
                potential,
                width="stretch"
            )

        else:
            st.info(
                "No potential anomalies in the selected filters."
            )

    except requests.RequestException as error:

        st.error(
            f"Unable to retrieve ML results from API: {error}"
        )

    # -------------------------------------------------
    # CSV Download
    # -------------------------------------------------

    csv = filtered_df.to_csv(
        index=False
    ).encode("utf-8")

    st.download_button(
        label="Download Transaction Data",
        data=csv,
        file_name="finsight_transactions.csv",
        mime="text/csv"
    )

except requests.RequestException as error:

    st.error(
        f"Unable to load dashboard data from API: {error}"
    )

except Exception as error:

    st.error(
        f"Dashboard error: {error}"
    )
