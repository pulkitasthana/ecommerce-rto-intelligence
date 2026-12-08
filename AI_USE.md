# AI Use & Transparency Statement

This project uses AI coding assistance to accelerate scaffolding, scripting, SQL/Python refactoring, and documentation drafting for the **National E-commerce Fulfilment & RTO Intelligence** analytics workflow.

## Scope of AI Assistance

### Step 1: Project Setup & Raw Ingestion Audit
- **Repository scaffolding:** Created the project folder layout (`data/raw/`, `data/processed/`, `docs/`, `sql/`, `notebooks/`, `powerbi/screenshots/`, `src/`, `tests/`), `.gitignore`, and `requirements.txt`.
- **Ingestion & auditing scripts:** Generated [src/download_data.py](src/download_data.py) (`huggingface_hub.hf_hub_download`) and [src/audit_raw.py](src/audit_raw.py) (`dtype=str`, `keep_default_na=False`), producing [docs/raw_audit_summary.txt](docs/raw_audit_summary.txt).

### Step 2: Bronze → Silver → Gold Pipeline & Validation
- **DuckDB Star Schema DDL & Reconciliation SQL:** Generated [sql/00_schema.sql](sql/00_schema.sql) (`dim_date`, `dim_product`, `dim_location`, `dim_courier`, `dim_status`, `fact_order_line`, `fact_order`) and [sql/01_quality_checks.sql](sql/01_quality_checks.sql).
- **ETL Pipeline:** Generated [src/transformations.py](src/transformations.py) to drop synthetic PII columns (`CUSTOMER NAME`, `CUSTOMER MOBILE`, `CUSTOMER ADDRESS`), strictly parse `ORDER DATE` (`%d-%m-%Y`), preserve string identifiers (`PIN`, `AWB #`, `SIZE`, `ORDER NUMBER`, `INVOICE NUMBER`), build Silver & Gold Parquet files in `data/processed/`, and materialize `data/processed/oowia_analytics.duckdb`.
- **Automated Testing:** Generated [tests/test_validation.py](tests/test_validation.py) covering row counts, order-grain uniqueness, line-to-order financial reconciliation, PII removal, string/null checks, and Terminal RTO Rate exclusion of `Unresolved` orders.

### Step 3: SQL Analysis, Python EDA & Conditional Pre-Dispatch ML Experiment
- **Analytical SQL:** Generated [sql/02_analysis.sql](sql/02_analysis.sql) with CTEs, conditional aggregation, and window functions (`LAG`, `RANK`, `SUM() OVER`) covering monthly trends, courier performance (`>= 1,000` terminal lines), Top 15 states/cities, product category/process type RTO exposure, and `Order Type x Courier x State` risk segments.
- **EDA Pipeline & Notebook:** Generated [src/run_eda.py](src/run_eda.py) and [notebooks/02_analysis.ipynb](notebooks/02_analysis.ipynb) to reconcile SQL vs. Python totals, write [docs/eda_findings.txt](docs/eda_findings.txt), and produce Matplotlib charts in `docs/charts/`.
- **Conditional ML Experiment & Notebook:** Generated [src/run_ml_experiment.py](src/run_ml_experiment.py) and [notebooks/03_modeling.ipynb](notebooks/03_modeling.ipynb) using strictly pre-dispatch features, chronological split (`Jan–Sep 2025` train, `Oct–Dec 2025` test), Majority-Class Baseline vs. Logistic Regression vs. Random Forest evaluated on Precision, Recall, F1, and PR-AUC, plus the `line_count` / single-line ablation saved to [docs/ml_evaluation.txt](docs/ml_evaluation.txt).

### Step 4: Power BI Export, Semantic Model & Executive Documentation
- **Power BI Export & Blueprint:** Generated [src/export_for_powerbi.py](src/export_for_powerbi.py) (producing `data/processed/powerbi_export/*.csv`) and [powerbi/dax_measures.md](powerbi/dax_measures.md) documenting Star Schema relationships, DAX measures, and the 5-page dashboard layout.
- **Documentation & Executive Memo:** Authored [docs/data_dictionary.md](docs/data_dictionary.md), [docs/metric_definitions.md](docs/metric_definitions.md), [docs/methodology.md](docs/methodology.md), [docs/recommendation_memo.md](docs/recommendation_memo.md), and [README.md](README.md) grounded strictly in reconciled DuckDB/Python outputs.

## Human Oversight & Verification
- Every script, SQL query, and analytical claim was executed directly against the local Oowia 2025 dataset and verified via automated checks (`pytest tests/test_validation.py`) and cross-tool reconciliation (`DuckDB` vs. `Pandas/Parquet`).
- Business definitions, scenario assumptions (two-way freight and POD salvage recovery rates), and the decision to reject both blanket COD restrictions and pre-dispatch ML deployment were explicitly validated against diagnostic ablations.
- No proprietary or personally identifiable data is uploaded to external services; analysis runs locally on the public **Oowia 2025 India Order Dataset** (`gnomedster/oowia-print-on-demand-india-order-dataset`, licensed under CC BY 4.0).
