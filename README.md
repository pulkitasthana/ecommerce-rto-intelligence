# National E-commerce Fulfilment & RTO Intelligence (Oowia 2025 India)

End-to-end data engineering, SQL/Python analytics, conditional machine learning evaluation, and Power BI semantic modeling project analyzing **1,000,000 print-on-demand (POD) order lines** across **636,120 unique Indian e-commerce orders** in 2025.

**Target Decision-Maker:** Head of National E-commerce Operations & Fulfilment  
**Core Strategic Conclusion:** Reject blanket COD restrictions and reject pre-dispatch ML scoring; prioritize multi-line split-shipment consolidation, high-exposure lane/courier SLA management, and NDR/cost-ledger instrumentation.

---

## Dataset Attribution & License
- **Dataset:** Oowia 2025 Print-on-Demand India Order Dataset (`gnomedster/oowia-print-on-demand-india-order-dataset`)
- **Source:** [Hugging Face Hub — gnomedster/oowia-print-on-demand-india-order-dataset](https://huggingface.co/datasets/gnomedster/oowia-print-on-demand-india-order-dataset)
- **License:** Creative Commons Attribution 4.0 International (**CC BY 4.0**)
- **Privacy Handling:** Synthetic PII fields (`CUSTOMER NAME`, `CUSTOMER MOBILE`, `CUSTOMER ADDRESS`) are dropped during Bronze-to-Silver ingestion and verified absent across all processed outputs.

---

## Architecture, Grain & Data Model

```text
Raw CSV (1,000,000 × 36) ─► Silver Parquet (PII removed, typed, %d-%m-%Y dates)
                         ─► Gold Star Schema (DuckDB + 7 Parquet Tables + Power BI CSVs)
```

- **Line-Item Fact (`fact_order_line`, `1,000,000` rows):** Captures print customization (`process_type`, `width`, `height`), `courier_key`, `product_key`, `status_key`, `awb_number`, `invoice_number`, and line financials (`order_value`, `production_cost`, `gross_margin`).
- **Order-Header Fact (`fact_order`, `636,120` rows):** Aggregates financials (`SUM`) and line counts per unique `order_number`, resolving mixed line statuses via:
  - `RTO` if any line is `RTO`
  - `Delivered` if all lines are `Delivered`
  - `Unresolved` otherwise
- **Dimensions:** `dim_date` (`365`), `dim_product` (`14,600` SKUs), `dim_location` (`42` PINs across `23` states / `37` cities), `dim_courier` (`8`), `dim_status` (`9`).

See [docs/data_dictionary.md](docs/data_dictionary.md), [docs/metric_definitions.md](docs/metric_definitions.md), and [docs/methodology.md](docs/methodology.md) for complete schemas and definitions.

---

## Key Analytical Findings

| Metric | Value | Notes |
| --- | ---: | --- |
| **Unique Orders (`fact_order`)** | 636,120 | `168,183` Delivered · `65,229` RTO · `402,708` Unresolved |
| **Order-Level Terminal RTO Rate** | **27.95%** | `RTO / (Delivered + RTO)`, excluding `Unresolved` (`63.31%`) |
| **Line-Level Terminal RTO Rate** | **17.30%** | `69,346` RTO / `400,817` terminal lines (`1,000,000` total lines) |
| **Prepaid vs. COD Terminal RTO** | **28.02% vs. 27.71%** | Near-identical rates reject blanket COD bans |
| **Gross Order Value / Prod. Cost** | **₹104.17 Cr / ₹56.48 Cr** | Pre-logistics contribution proxy = **₹47.69 Cr** |
| **Order-Grain RTO Exposure** | **₹8.26 Cr margin / ₹9.79 Cr cost** | Gross order value at RTO = **₹18.05 Cr** |
| **Line-Grain RTO Exposure** | **₹3.30 Cr margin / ₹3.92 Cr cost** | Exact RTO lines only (`₹7.23 Cr` order value) |

1. **Multi-Line Split Shipments Drive Order-Level RTO:** `159,397` orders contain `2–15` lines and `113,669` span multiple couriers. Under the `any-RTO` / `all-Delivered` order rule, terminal RTO rises from **17.26%** (`1` line) to **54.96%** (`2` lines) and **99.55%** (`5+` lines).
2. **Geography & Courier Concentration:** `BlueDart Air` accounts for `60.14%` of terminal line volume (`17.29%` RTO, `₹1.98 Cr` line contribution exposure); `Delhivery Air` has the highest qualifying courier RTO rate (`17.81%`). `Maharashtra` (`₹98.87L` order exposure, `28.14%` RTO), `Tamil Nadu` (`₹75.91L`), `Rajasthan` (`₹59.78L`), and `Karnataka` (`₹58.66L`) lead state exposure.
3. **Pre-Dispatch ML Rejected After Ablation:** On the `Oct–Dec 2025` chronological test set (`n = 58,879`), Logistic Regression (`PR-AUC = 0.6619`) and Random Forest (`0.6602`) beat the baseline (`0.2833`) *solely* via `line_count` (`LR |coef| = 2.6802`), a structural artifact of the multi-line terminal filter. On single-line orders (`n = 48,035`), Logistic Regression scores **PR-AUC = 0.1752** vs. **0.1755** base rate (**ROC-AUC = 0.4978**) — **ML deployment is not recommended**.

Read the full executive decision memo in [docs/recommendation_memo.md](docs/recommendation_memo.md).

---

## QA & Reconciliation Summary
- **SQL Quality Checks ([sql/01_quality_checks.sql](sql/01_quality_checks.sql)):** `0` duplicate `order_number` rows in `fact_order`, `0` null foreign/primary keys, and exact `0.0` discrepancy between `fact_order_line` and `fact_order` for `order_value` (`₹1,041,714,387.55`), `production_cost` (`₹564,807,915.25`), and `qty` (`1,115,899`).
- **Automated Tests ([tests/test_validation.py](tests/test_validation.py)):** **7/7 tests passing** (`pytest tests/test_validation.py -v`), verifying Parquet + DuckDB row counts, unique order grain, financial reconciliation, zero PII columns, `VARCHAR` ID preservation, and Terminal RTO Rate denominator logic.
- **SQL vs. Python EDA Reconciliation ([docs/eda_findings.txt](docs/eda_findings.txt)):** `0.0` difference between DuckDB SQL and Pandas/Parquet calculations.

---

## Setup & Rerun Instructions

```powershell
# 1. Create and activate virtual environment, then install dependencies
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 2. Download raw dataset from Hugging Face & run raw audit
python src/download_data.py
python src/audit_raw.py

# 3. Run Bronze -> Silver -> Gold pipeline & automated validation tests
python src/transformations.py
pytest tests/test_validation.py -v

# 4. Run SQL/Python EDA, charts, and conditional ML experiment
python src/run_eda.py
python src/run_ml_experiment.py

# 5. Export Gold CSVs for Power BI Desktop
python src/export_for_powerbi.py
```

Power BI semantic relationships, DAX measures, and the 5-page dashboard specification are documented in [powerbi/dax_measures.md](powerbi/dax_measures.md).

---

## Repository Structure

| Path | Purpose |
| --- | --- |
| [src/download_data.py](src/download_data.py) | Downloads raw CSV from Hugging Face Hub (`data/raw/oowia_2025_orders.csv`) |
| [src/audit_raw.py](src/audit_raw.py) | Strict string audit written to [docs/raw_audit_summary.txt](docs/raw_audit_summary.txt) |
| [src/transformations.py](src/transformations.py) | Bronze → Silver → Gold ETL building Parquet files & DuckDB database |
| [src/run_eda.py](src/run_eda.py) | Runs `sql/02_analysis.sql`, reconciles totals, generates [docs/eda_findings.txt](docs/eda_findings.txt) & `docs/charts/` |
| [src/run_ml_experiment.py](src/run_ml_experiment.py) | Chronological pre-dispatch ML benchmark & ablation ([docs/ml_evaluation.txt](docs/ml_evaluation.txt)) |
| [src/export_for_powerbi.py](src/export_for_powerbi.py) | Exports Gold tables to CSV (`data/processed/powerbi_export/`) |
| [sql/00_schema.sql](sql/00_schema.sql) | DuckDB star-schema DDL (`fact_order_line`, `fact_order`, 5 dims) |
| [sql/01_quality_checks.sql](sql/01_quality_checks.sql) | Row-count, key-null, financial, and KPI reconciliation queries |
| [sql/02_analysis.sql](sql/02_analysis.sql) | Analytical CTE & window-function SQL suite |
| [notebooks/02_analysis.ipynb](notebooks/02_analysis.ipynb) | Interactive EDA & visualization notebook |
| [notebooks/03_modeling.ipynb](notebooks/03_modeling.ipynb) | Interactive pre-dispatch ML evaluation notebook |
| [tests/test_validation.py](tests/test_validation.py) | Automated `pytest` validation suite |
| [powerbi/dax_measures.md](powerbi/dax_measures.md) | Power BI relationships, DAX measures, and 5-page dashboard layout |
| [docs/recommendation_memo.md](docs/recommendation_memo.md) | Executive decision memo with scenario-based economic exposure |

---

## Limitations & AI-Use Disclosure
- **Limitations:** Static 2025 snapshot (`63.31%` of orders remain `Unresolved`); forward/reverse shipping tariffs, COD handling fees, and NDR attempt logs are absent from the source dataset; near-uniform rates across dimensions reflect synthetic dataset characteristics requiring pilot validation on live ERP/WMS feeds.
- **AI-Use Disclosure:** AI coding assistance was used across scaffolding, SQL/Python drafting, and documentation under full human verification and automated test checks. See [AI_USE.md](AI_USE.md) for step-by-step details.
