# FinSight AI — System Architecture

## 1. Data Flow

```mermaid
flowchart TD
    A[transactions.csv] --> B[Extract]
    B --> C[Validate and Transform]
    C --> D{Record Valid?}
    D -->|Yes| E[Batch and Incremental Load]
    D -->|No| F[Rejected Records]
    E --> G[(SQLite Transactions)]
    F --> H[(SQLite Rejected Transactions)]
    E --> I[(ETL Run Audit)]
    I --> J[Monitoring Dashboard]
    G --> K[FastAPI]
    K --> L[Streamlit Financial Dashboard]
    G --> M[ML Anomaly Detection]
    M --> L
    N[Windows Task Scheduler] --> B
```

## 2. Main Components

### ETL Layer
`database_files/db_loader.py`

Responsibilities:
- Extract CSV transactions
- Validate schema and record values
- Separate valid and rejected records
- Process valid transactions in batches
- Perform incremental UPSERT operations
- Handle SQLite operational retries
- Record ETL execution metrics

### Storage Layer
`finsight.db`

Tables:
- `transactions`
- `etl_runs`
- `rejected_transactions`

### API Layer
`api.py`

FastAPI exposes health, summary, transaction and anomaly endpoints.

### Dashboard Layer
`database_files/app.py`

Streamlit provides:
- ETL monitoring
- Data quality history
- Financial KPIs
- Spending and transaction analysis
- Customer analysis
- Anomaly reporting
- CSV export

### Machine Learning Layer
`ml_anomaly_detection.py`

Uses Isolation Forest to identify unusual transaction patterns. Results are potential anomalies, not confirmed fraud.

### Scheduling Layer
`run_etl_daily.bat` and Windows Task Scheduler.

Configured to execute the ETL script daily at 06:00 local machine time.

## 3. Data Integrity

- Transaction identifiers are unique in the transactions table.
- Invalid source rows are excluded from accepted transaction loading.
- Rejected rows are stored for review.
- Database writes use SQLite transactions.
- ETL execution statistics are persisted in `etl_runs`.

## 4. Operational Limitations

- Current demonstrated input has 10 records.
- Large-scale performance benchmarks remain outstanding.
- Unattended scheduled execution requires confirmation.
- ML model quality requires representative-data evaluation.
- Production deployment has not been established.
