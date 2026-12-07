# FinSight AI
## Enterprise Financial Intelligence Platform

FinSight AI is a Python-based financial data engineering and analytics project combining ETL processing, SQLite storage, FastAPI, Streamlit dashboards and machine-learning anomaly detection.

## Architecture

CSV transactions
    -> Extraction
    -> Data Cleaning and Validation
    -> Batch Processing
    -> Incremental SQLite UPSERT
    -> ETL Audit and Logging
    -> FastAPI
    -> Streamlit Dashboard

Machine-learning anomaly detection provides an additional analytical layer.

## Core Features

### Data Engineering
- CSV extraction and schema validation
- Data cleaning and transformation using Pandas
- Invalid-record rejection and rejection reasons
- Duplicate transaction ID detection
- Configurable batch processing
- Incremental loading and SQLite UPSERT
- SQLite transaction handling
- Retry handling for SQLite operational errors
- ETL run history and execution monitoring
- Daily Windows Task Scheduler configuration

### Analytics
- Credit, debit and net balance analysis
- Category-wise spending
- Customer financial analysis
- Transaction filtering and CSV export

### Machine Learning
- Isolation Forest anomaly detection
- Potential anomaly reporting
- Anomaly results are indicators, not confirmed fraud labels

### Application
- FastAPI backend
- Streamlit dashboard
- ETL Monitoring and Data Quality sections

## Project Structure

```text
FinSight-AI/
├── api.py
├── main.py
├── ml_anomaly_detection.py
├── requirements.txt
├── finsight.db
├── data/
│   └── transactions.csv
├── database_files/
│   ├── app.py
│   └── db_loader.py
├── models/
├── outputs/
├── logs/
│   ├── etl.log
│   └── scheduler.log
├── tests/
│   ├── test_api.py
│   └── test_etl.py
└── docs/
    ├── ETL_PIPELINE.md
    └── ARCHITECTURE.md
```

## Windows Setup

Activate the virtual environment:

```powershell
.\.venv\Scripts\Activate.ps1
```

Install dependencies:

```powershell
pip install -r requirements.txt
```

## Run the ETL Pipeline

```powershell
python .\database_files\db_loader.py
```

The pipeline reads the configured CSV, validates transactions, loads accepted records into SQLite and records execution metrics.

## Run the API

```powershell
uvicorn api:app --host 127.0.0.1 --port 8000
```

API endpoints:

- `/`
- `/health`
- `/summary`
- `/transactions`
- `/anomalies`

Interactive API documentation:

`http://127.0.0.1:8000/docs`

## Run the Streamlit Dashboard

Open another PowerShell terminal:

```powershell
python -m streamlit run .\database_files\app.py
```

## Run Tests

```powershell
python -m pytest -q
```

## ETL Monitoring

SQLite audit table: `etl_runs`

Monitoring fields include:

- Run timestamp
- Source, valid and rejected record counts
- Inserted or updated record count
- Execution status
- Execution duration
- Retry attempts
- Error message

Logs:

- `logs/etl.log`
- `logs/scheduler.log` (scheduled batch output, when generated)

## Daily Scheduling

Windows Task Scheduler task:

`FinSightAI_ETL_Daily`

Configured schedule: Daily at 06:00 AM local machine time.

Batch script:

`run_etl_daily.bat`

## Configuration

Supported ETL environment variables:

| Variable | Default |
|---|---|
| FINSIGHT_SOURCE_CSV | data/transactions.csv |
| FINSIGHT_DB_PATH | finsight.db |
| FINSIGHT_LOG_DIR | logs |
| FINSIGHT_BATCH_SIZE | 1000 |
| FINSIGHT_MAX_RETRIES | 3 |
| FINSIGHT_RETRY_DELAY_SECONDS | 2 |

## Current Validation Scope and Limitations

The demonstrated ETL dataset contains 10 transaction records. Large-scale performance benchmarking has not yet been established.

The anomaly detector is a prototype and requires evaluation on representative historical data before operational fraud-detection use.

Daily scheduling has been configured; unattended scheduled execution should be confirmed on the target Windows machine.

This project is a portfolio implementation, not a claim of production deployment or production-scale validation.

## Performance Benchmark

- Dataset: 10,000 synthetic transactions
- Valid records: 10,000
- Rejected records: 0
- Loaded records: 10,000
- Batch size: 1,000
- ETL pipeline duration: 1.523 seconds
- Total command elapsed time: 3.099 seconds
- Approximate throughput: 6,566 records/second
- Retry attempts: 1
- Database verification: 10,000 records
- Result: SUCCESS

Note: This is a local benchmark using synthetic data. Performance may vary
with hardware, dataset characteristics, and deployment environment.

## ML Model Limitations

- The current anomaly-detection prototype has been tested with 10 transaction records.
- The model identifies potential anomalies; it does not confirm fraud.
- The current prototype fits and scores the available dataset; independent
  out-of-sample validation has not yet been performed.
- Production use requires a larger, representative dataset, independent
  validation, and ongoing model-performance monitoring.
