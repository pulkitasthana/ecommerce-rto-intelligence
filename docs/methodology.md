# Methodology — Bronze → Silver → Gold Pipeline & Conditional ML Experiment

## 1. Architecture Overview

The pipeline follows a reproducible Medallion architecture implemented with Python (`pandas`, `scikit-learn`, `matplotlib`), DuckDB (`2.0.1`), and ZSTD-compressed Apache Parquet:

```text
Hugging Face Hub (gnomedster/oowia-print-on-demand-india-order-dataset)
   │  src/download_data.py
   ▼
Bronze: data/raw/oowia_2025_orders.csv (1,000,000 rows × 36 cols, strict string read)
   │  src/audit_raw.py ──► docs/raw_audit_summary.txt
   │  src/transformations.py (drop PII, strict %d-%m-%Y date parse, status mapping)
   ▼
Silver: data/processed/silver_order_lines.parquet (1,000,000 rows × 38 typed cols)
   │  sql/00_schema.sql + src/transformations.py
   ▼
Gold Star Schema: data/processed/oowia_analytics.duckdb + 7 Parquet tables
   ├── fact_order_line (1,000,000 rows) ──► dim_date, dim_product, dim_location, dim_courier, dim_status
   └── fact_order (636,120 rows)        ──► dim_date, dim_location
   │  sql/01_quality_checks.sql + pytest tests/test_validation.py
   │  sql/02_analysis.sql + src/run_eda.py ──► docs/eda_findings.txt + docs/charts/
   │  src/run_ml_experiment.py             ──► docs/ml_evaluation.txt
   ▼
BI Export: src/export_for_powerbi.py ──► data/processed/powerbi_export/*.csv
```

---

## 2. Bronze & Silver Ingestion Decisions

1. **Strict String Ingestion & Dialect Handling:** DuckDB's `read_csv` dialect sniffer fails on embedded quoting/characters in free-text fields (`DESCRIPTION`, `REMARK`). Bronze ingestion therefore loads the CSV via `pandas.read_csv(..., dtype=str, keep_default_na=False)` to guarantee all `1,000,000` rows are read without silent type coercion or NA corruption, then registers the DataFrame into DuckDB.
2. **Immediate PII Removal:** `CUSTOMER NAME`, `CUSTOMER MOBILE`, and `CUSTOMER ADDRESS` are dropped in memory before any Silver or Gold persistence.
3. **Identifier & Date Typing:**
   - `ORDER DATE` is parsed strictly with `STRPTIME("ORDER DATE", '%d-%m-%Y')::DATE`, with a fail-fast assertion requiring `0` null dates (`1,000,000 / 1,000,000` valid).
   - `PIN`, `AWB #`, `SIZE`, `ORDER NUMBER`, and `INVOICE NUMBER` are explicitly cast and stored as `VARCHAR`.
   - `ORDER VALUE` and `PRODUCTION COST (Inc. GST)` are stored as exact `DECIMAL(12,2)` (line) and `DECIMAL(14,2)` (order) to prevent floating-point drift during reconciliation.

---

## 3. Gold Star Schema & Order-Grain Rollup

1. **Product Grain Discovery (`dim_product`):** Profiling revealed `14,600` distinct `DOIPE PRODUCT SKU`s versus `232,565` combinations when including `PROCESS TYPE`, `WIDTH`, and `HEIGHT`. Each SKU uniquely determines `design_number`, `gender`, `colour`, and `size` (1:1), while print customization (`process_type`, `width`, `height`) varies per line item. Keeping customization attributes on `fact_order_line` prevents a 16× dimension fan-out.
2. **Courier & Invoice Split Discovery:** Among `159,397` multi-line orders, `113,669` orders use multiple `courier_partner`s and `151,246` span multiple `AWB #`s, while `order_date`, `location_key` (`pin`), `doipe_crm_code`, and `order_type` remain 100% invariant per `order_number`. Consequently, `fact_order` joins cleanly to `dim_date` and `dim_location`, while courier, SKU, and status analytics run at line grain on `fact_order_line`.
3. **Order Status Rollup (`fact_order`):**
   - `order_status_group = 'RTO'` if `rto_line_count > 0`
   - `order_status_group = 'Delivered'` if `delivered_line_count = line_count`
   - `order_status_group = 'Unresolved'` otherwise
   - `is_terminal = (order_status_group IN ('Delivered', 'RTO'))`
4. **Automated Verification:** `sql/01_quality_checks.sql` and `tests/test_validation.py` (`7/7` passing) confirm `0` duplicate `order_number`s, `0` null foreign keys, `0.0` financial reconciliation difference, `0` PII columns, and exact Terminal RTO exclusion of `Unresolved` orders.

---

## 4. Conditional Pre-Dispatch ML Experiment & Rejection Rationale

We tested whether pre-dispatch order attributes could predict terminal RTO (`Delivered = 0`, `RTO = 1`, `n = 233,412` terminal orders) under a chronological split (`Jan–Sep 2025` train `n = 174,533`; `Oct–Dec 2025` test `n = 58,879`), using **only** pre-dispatch features (`order_type`, `courier_partner`, `state`, `process_type`, `order_value`, `production_cost`, `total_qty`, `line_count`, `order_month`) and strictly excluding `last_track_info`, `last_location`, `awb_number`, and post-dispatch counts.

- **Full Terminal Dataset Result:** Logistic Regression (`PR-AUC = 0.6619`, `ROC-AUC = 0.7248`) and Random Forest (`PR-AUC = 0.6602`, `ROC-AUC = 0.7258`) appeared to outperform the Majority-Class Baseline (`PR-AUC = 0.2833`).
- **Root-Cause Diagnostic (`line_count` Structural Artifact):** Feature importance inspection showed `line_count` alone drove the models (`LR |coef| = 2.68023` vs. `<= 0.1115` for all courier/state/payment features; `RF importance = 0.36354`, plus correlated `total_qty`, `order_value`, `production_cost`). Because `fact_order` flags an order as `RTO` if *any* line returns while requiring *all* lines to deliver for `Delivered` (filtering partial multi-line orders out as `Unresolved`), terminal RTO rate rises mechanically from `17.26%` (`1` line) to `54.96%` (`2` lines), `83.90%` (`3` lines), `94.98%` (`4` lines), and `99.55%` (`5+` lines).
- **Single-Line Sensitivity Check (`line_count = 1`, `n = 48,035` test orders):** Removing the `line_count` artifact drops Logistic Regression to **PR-AUC = 0.1752** vs. test base rate **0.1755** (`lift = -0.0003`, **ROC-AUC = 0.4978**).
- **Decision:** **ML is NOT recommended for operational deployment** due to near-zero true pre-dispatch signal.
