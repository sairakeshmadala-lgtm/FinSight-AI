# FinSight AI — ETL Pipeline Documentation

## 1. Overview
FinSight AI uses a Python and Pandas ETL pipeline to extract financial transactions from CSV, validate and transform records, and load them into SQLite.

## 2. Pipeline Architecture
1. Extract transactions from data/transactions.csv.
2. Validate required columns.
3. Clean transaction fields and normalize values.
4. Validate dates, amounts, transaction types and required fields.
5. Separate valid and rejected records.
6. Bulk-load valid records into SQLite using executemany.
7. Apply UPSERT using the unique transaction_id index.
8. Store rejected records for review.
9. Record execution statistics in etl_runs.

## 3. Data Quality Rules
- Required fields: transaction_id, date, customer_id, amount, transaction_type, category.
- Invalid dates are converted to missing values and rejected.
- Amounts must be numeric and greater than zero.
- Transaction type must be Credit or Debit.
- Duplicate transaction IDs in the input are handled during transformation.
- Invalid records retain their rejection reasons.

## 4. Database Tables

### transactions
Stores validated financial transactions.

### etl_runs
Stores execution time and source, valid, rejected and loaded row counts.

### rejected_transactions
Stores rejected transaction IDs, rejection reasons, raw records and rejection timestamps.

## 5. Loading Strategy
- SQLite executemany is used for bulk insertion.
- Existing transaction IDs are handled through UPSERT.
- Existing records are updated rather than duplicated.
- Database transaction handling provides rollback on failure.
- Repeated rejected records are deduplicated.

Note: loaded_rows represents valid records processed, including UPSERT updates.

## 6. Logging and Monitoring
ETL execution logs are written to logs/etl.log.
Execution statistics are stored in etl_runs.

## 7. Automated Testing
ETL tests cover:
- Successful extraction
- Missing columns and missing files
- Empty CSV files
- Invalid dates and amounts
- Duplicate transaction IDs
- Insert and UPSERT
- Transaction rollback
- Rejected-record deduplication
- Incremental loading

Latest verified ETL test result: 11 passed.

## 8. Known Limitations
- Large-scale performance benchmarking is pending.
- Production deployment and scheduled orchestration are not yet verified.
- Anomaly detection quality requires separate ML validation.
