"""Bronze -> Silver -> Gold pipeline for the Oowia 2025 India Order Dataset."""

from __future__ import annotations

import argparse
from pathlib import Path

import duckdb
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_INPUT_CSV = PROJECT_ROOT / "data" / "raw" / "oowia_2025_orders.csv"
DEFAULT_PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
DEFAULT_SCHEMA_SQL = PROJECT_ROOT / "sql" / "00_schema.sql"
DEFAULT_DUCKDB_PATH = DEFAULT_PROCESSED_DIR / "oowia_analytics.duckdb"

PII_COLUMNS = ("CUSTOMER NAME", "CUSTOMER MOBILE", "CUSTOMER ADDRESS")

DELIVERED_STATUSES = ("Delivered",)
RTO_STATUSES = ("RTO", "RTO In Transit", "RTO Delivered")
UNRESOLVED_STATUSES = (
    "In Production",
    "Ready For Despatch",
    "Despatched",
    "In Transition",
    "Reached Location",
)

GOLD_TABLES = (
    "dim_date",
    "dim_product",
    "dim_location",
    "dim_courier",
    "dim_status",
    "fact_order_line",
    "fact_order",
)


def _export_parquet(con: duckdb.DuckDBPyConnection, query_or_table: str, dest: Path) -> None:
    """Export a DuckDB table or query result to a ZSTD-compressed Parquet file."""
    dest_posix = dest.as_posix().replace("'", "''")
    con.execute(
        f"COPY ({query_or_table}) TO '{dest_posix}' (FORMAT PARQUET, COMPRESSION ZSTD)"
    )


def build_pipeline(
    input_csv: Path = DEFAULT_INPUT_CSV,
    processed_dir: Path = DEFAULT_PROCESSED_DIR,
    schema_sql_path: Path = DEFAULT_SCHEMA_SQL,
    duckdb_path: Path = DEFAULT_DUCKDB_PATH,
) -> dict[str, int]:
    """Execute the Bronze -> Silver -> Gold pipeline and write Parquet + DuckDB outputs."""
    if not input_csv.exists():
        raise FileNotFoundError(f"Raw CSV not found: {input_csv}")
    if not schema_sql_path.exists():
        raise FileNotFoundError(f"Schema SQL not found: {schema_sql_path}")

    processed_dir.mkdir(parents=True, exist_ok=True)

    # -------------------------------------------------------------------------
    # BRONZE: Read raw CSV strictly as strings; drop synthetic PII immediately
    # -------------------------------------------------------------------------
    print(f"[Bronze] Reading raw CSV from {input_csv}...")
    raw_df = pd.read_csv(input_csv, dtype=str, keep_default_na=False)
    bronze_rows = len(raw_df)
    print(f"[Bronze] Loaded {bronze_rows:,} rows x {len(raw_df.columns)} columns.")

    cols_to_drop = [col for col in PII_COLUMNS if col in raw_df.columns]
    if cols_to_drop:
        raw_df = raw_df.drop(columns=cols_to_drop)
        print(f"[Bronze] Dropped synthetic PII columns: {cols_to_drop}")

    # Recreate DuckDB file cleanly so runs are idempotent
    if duckdb_path.exists():
        duckdb_path.unlink()

    con = duckdb.connect(str(duckdb_path))
    try:
        con.register("bronze_orders_raw", raw_df)

        # ---------------------------------------------------------------------
        # SILVER: Clean types, strict date parsing (%d-%m-%Y), status mapping
        # ---------------------------------------------------------------------
        print("[Silver] Building silver_order_lines...")
        con.execute(
            """
            CREATE TEMP TABLE silver_order_lines AS
            SELECT
                ROW_NUMBER() OVER () AS order_line_id,
                CAST("ORDER NUMBER" AS VARCHAR) AS order_number,
                CAST("INVOICE NUMBER" AS VARCHAR) AS invoice_number,
                TRY_CAST(STRPTIME("ORDER DATE", '%d-%m-%Y') AS DATE) AS order_date,
                CAST("DOIPE CRM CODE" AS VARCHAR) AS doipe_crm_code,
                CAST("DESIGN NUMBER" AS VARCHAR) AS design_number,
                CAST("PROCESS TYPE" AS VARCHAR) AS process_type,
                TRY_CAST(NULLIF(TRIM("WIDTH"), '') AS DECIMAL(10, 2)) AS width,
                TRY_CAST(NULLIF(TRIM("HEIGHT"), '') AS DECIMAL(10, 2)) AS height,
                CAST("Qty" AS BIGINT) AS qty,
                CAST("GENDER" AS VARCHAR) AS gender,
                CAST("DOIPE PRODUCT SKU" AS VARCHAR) AS doipe_product_sku,
                SPLIT_PART(CAST("DOIPE PRODUCT SKU" AS VARCHAR), '-', 2) AS product_category_code,
                CAST("COLOUR" AS VARCHAR) AS colour,
                CAST("SIZE" AS VARCHAR) AS size,
                CAST("MOCKUP URL" AS VARCHAR) AS mockup_url,
                CAST("DESCRIPTION" AS VARCHAR) AS description,
                CAST("REMARK" AS VARCHAR) AS remark,
                CAST("ORDER TYPE" AS VARCHAR) AS order_type,
                CAST("ORDER VALUE" AS DECIMAL(12, 2)) AS order_value,
                CAST("PIN" AS VARCHAR) AS pin,
                CAST("CITY" AS VARCHAR) AS city,
                CAST("STATE" AS VARCHAR) AS state,
                (UPPER(TRIM("NECK LABEL")) = 'YES') AS has_neck_label,
                CAST("NECK LABEL DESIGN" AS VARCHAR) AS neck_label_design,
                (UPPER(TRIM("HANG TAG")) = 'YES') AS has_hang_tag,
                CAST("HANG TAG DESIGN" AS VARCHAR) AS hang_tag_design,
                CAST("PACKAGING" AS VARCHAR) AS packaging,
                CAST("PACKAGING DESIGN" AS VARCHAR) AS packaging_design,
                CAST("COURIER PARTNER" AS VARCHAR) AS courier_partner,
                CAST("AWB #" AS VARCHAR) AS awb_number,
                CAST("PRODUCTION COST (Inc. GST)" AS DECIMAL(12, 2)) AS production_cost,
                CAST("ORDER VALUE" AS DECIMAL(12, 2))
                    - CAST("PRODUCTION COST (Inc. GST)" AS DECIMAL(12, 2)) AS gross_margin,
                CAST("DELIVERY STATUS" AS VARCHAR) AS delivery_status,
                CASE
                    WHEN "DELIVERY STATUS" = 'Delivered' THEN 'Delivered'
                    WHEN "DELIVERY STATUS" IN ('RTO', 'RTO In Transit', 'RTO Delivered') THEN 'RTO'
                    WHEN "DELIVERY STATUS" IN (
                        'In Production',
                        'Ready For Despatch',
                        'Despatched',
                        'In Transition',
                        'Reached Location'
                    ) THEN 'Unresolved'
                    ELSE 'UNKNOWN'
                END AS status_group,
                CASE
                    WHEN "DELIVERY STATUS" = 'Delivered' THEN TRUE
                    WHEN "DELIVERY STATUS" IN ('RTO', 'RTO In Transit', 'RTO Delivered') THEN TRUE
                    WHEN "DELIVERY STATUS" IN (
                        'In Production',
                        'Ready For Despatch',
                        'Despatched',
                        'In Transition',
                        'Reached Location'
                    ) THEN FALSE
                    ELSE NULL
                END AS is_terminal,
                CAST("Last Track Info" AS VARCHAR) AS last_track_info,
                CAST("Last Location" AS VARCHAR) AS last_location
            FROM bronze_orders_raw
            """
        )

        # Fail fast if strict date parsing or status mapping hit unexpected values
        invalid_dates, unknown_statuses = con.execute(
            """
            SELECT
                COUNT(*) FILTER (WHERE order_date IS NULL) AS invalid_dates,
                COUNT(*) FILTER (WHERE status_group = 'UNKNOWN' OR is_terminal IS NULL) AS unknown_statuses
            FROM silver_order_lines
            """
        ).fetchone()
        if invalid_dates > 0:
            raise ValueError(f"Found {invalid_dates} rows with invalid ORDER DATE (%d-%m-%Y).")
        if unknown_statuses > 0:
            raise ValueError(f"Found {unknown_statuses} rows with unmapped DELIVERY STATUS.")

        silver_parquet = processed_dir / "silver_order_lines.parquet"
        _export_parquet(con, "SELECT * FROM silver_order_lines", silver_parquet)
        print(f"[Silver] Saved {silver_parquet}")

        # ---------------------------------------------------------------------
        # GOLD: Execute DDL and populate star schema dimensions & facts
        # ---------------------------------------------------------------------
        print(f"[Gold] Applying schema from {schema_sql_path}...")
        con.execute(schema_sql_path.read_text(encoding="utf-8"))

        # 1. dim_date
        con.execute(
            """
            INSERT INTO dim_date
            SELECT DISTINCT
                CAST(STRFTIME(order_date, '%Y%m%d') AS INTEGER) AS date_key,
                order_date,
                CAST(EXTRACT('year' FROM order_date) AS INTEGER) AS year,
                CAST(EXTRACT('quarter' FROM order_date) AS INTEGER) AS quarter,
                CAST(EXTRACT('month' FROM order_date) AS INTEGER) AS month,
                MONTHNAME(order_date) AS month_name,
                STRFTIME(order_date, '%b') AS month_short,
                STRFTIME(order_date, '%Y-%m') AS year_month,
                CAST(EXTRACT('day' FROM order_date) AS INTEGER) AS day_of_month,
                CAST(EXTRACT('isodow' FROM order_date) AS INTEGER) AS day_of_week,
                DAYNAME(order_date) AS day_name,
                (EXTRACT('isodow' FROM order_date) IN (6, 7)) AS is_weekend,
                CAST(EXTRACT('week' FROM order_date) AS INTEGER) AS week_of_year
            FROM silver_order_lines
            ORDER BY order_date
            """
        )

        # 2. dim_product (keyed by unique DOIPE PRODUCT SKU)
        con.execute(
            """
            INSERT INTO dim_product
            SELECT
                ROW_NUMBER() OVER (ORDER BY doipe_product_sku) AS product_key,
                doipe_product_sku,
                product_category_code,
                design_number,
                gender,
                colour,
                size
            FROM (
                SELECT DISTINCT
                    doipe_product_sku,
                    product_category_code,
                    design_number,
                    gender,
                    colour,
                    size
                FROM silver_order_lines
            ) t
            ORDER BY doipe_product_sku
            """
        )

        # 3. dim_location (keyed by unique PIN)
        con.execute(
            """
            INSERT INTO dim_location
            SELECT
                ROW_NUMBER() OVER (ORDER BY pin) AS location_key,
                pin,
                city,
                state
            FROM (
                SELECT DISTINCT
                    pin,
                    city,
                    state
                FROM silver_order_lines
            ) t
            ORDER BY pin
            """
        )

        # 4. dim_courier
        con.execute(
            """
            INSERT INTO dim_courier
            SELECT
                ROW_NUMBER() OVER (ORDER BY courier_partner) AS courier_key,
                courier_partner,
                CASE
                    WHEN courier_partner LIKE '%Air%' THEN 'Air'
                    WHEN courier_partner LIKE '%Surface%' THEN 'Surface'
                    ELSE 'Standard'
                END AS shipping_mode
            FROM (
                SELECT DISTINCT courier_partner
                FROM silver_order_lines
            ) t
            ORDER BY courier_partner
            """
        )

        # 5. dim_status
        con.execute(
            """
            INSERT INTO dim_status
            SELECT
                ROW_NUMBER() OVER (ORDER BY delivery_status) AS status_key,
                delivery_status,
                status_group,
                is_terminal
            FROM (
                SELECT DISTINCT
                    delivery_status,
                    status_group,
                    is_terminal
                FROM silver_order_lines
            ) t
            ORDER BY delivery_status
            """
        )

        # 6. fact_order_line
        con.execute(
            """
            INSERT INTO fact_order_line
            SELECT
                s.order_line_id,
                s.order_number,
                s.invoice_number,
                d.date_key,
                s.order_date,
                p.product_key,
                l.location_key,
                c.courier_key,
                st.status_key,
                s.doipe_crm_code,
                s.order_type,
                s.process_type,
                s.width,
                s.height,
                s.qty,
                s.order_value,
                s.production_cost,
                s.gross_margin,
                s.awb_number,
                s.has_neck_label,
                s.neck_label_design,
                s.has_hang_tag,
                s.hang_tag_design,
                s.packaging,
                s.packaging_design,
                s.status_group,
                s.is_terminal,
                s.last_track_info,
                s.last_location,
                s.remark,
                s.description,
                s.mockup_url
            FROM silver_order_lines s
            JOIN dim_date d ON s.order_date = d.order_date
            JOIN dim_product p ON s.doipe_product_sku = p.doipe_product_sku
            JOIN dim_location l ON s.pin = l.pin
            JOIN dim_courier c ON s.courier_partner = c.courier_partner
            JOIN dim_status st ON s.delivery_status = st.delivery_status
            """
        )

        # 7. fact_order (aggregated to unique ORDER NUMBER grain)
        con.execute(
            """
            INSERT INTO fact_order
            WITH order_agg AS (
                SELECT
                    order_number,
                    MIN(date_key) AS date_key,
                    MIN(order_date) AS order_date,
                    MIN(location_key) AS location_key,
                    MIN(doipe_crm_code) AS doipe_crm_code,
                    MIN(order_type) AS order_type,
                    COUNT(*) AS line_count,
                    SUM(qty) AS total_qty,
                    COUNT(*) FILTER (WHERE status_group = 'RTO') AS rto_line_count,
                    COUNT(*) FILTER (WHERE status_group = 'Delivered') AS delivered_line_count,
                    COUNT(*) FILTER (WHERE status_group = 'Unresolved') AS unresolved_line_count,
                    SUM(order_value) AS order_value,
                    SUM(production_cost) AS production_cost,
                    SUM(gross_margin) AS gross_margin,
                    COUNT(DISTINCT courier_key) AS distinct_couriers,
                    COUNT(DISTINCT product_key) AS distinct_skus
                FROM fact_order_line
                GROUP BY order_number
            )
            SELECT
                order_number,
                date_key,
                order_date,
                location_key,
                doipe_crm_code,
                order_type,
                line_count,
                total_qty,
                rto_line_count,
                delivered_line_count,
                unresolved_line_count,
                CASE
                    WHEN rto_line_count > 0 THEN 'RTO'
                    WHEN delivered_line_count = line_count THEN 'Delivered'
                    ELSE 'Unresolved'
                END AS order_status_group,
                CASE
                    WHEN rto_line_count > 0 OR delivered_line_count = line_count THEN TRUE
                    ELSE FALSE
                END AS is_terminal,
                order_value,
                production_cost,
                gross_margin,
                distinct_couriers,
                distinct_skus
            FROM order_agg
            """
        )

        # Export all Gold tables to Parquet
        row_counts: dict[str, int] = {}
        for table_name in GOLD_TABLES:
            count = int(con.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()[0])
            row_counts[table_name] = count
            parquet_path = processed_dir / f"{table_name}.parquet"
            _export_parquet(con, f"SELECT * FROM {table_name}", parquet_path)
            print(f"[Gold] {table_name}: {count:,} rows -> {parquet_path.name}")

        con.unregister("bronze_orders_raw")
        print(f"[Gold] DuckDB database saved to {duckdb_path}")
        return row_counts
    finally:
        con.close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run Bronze -> Silver -> Gold pipeline for Oowia 2025 orders."
    )
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT_CSV)
    parser.add_argument("--processed-dir", type=Path, default=DEFAULT_PROCESSED_DIR)
    parser.add_argument("--schema-sql", type=Path, default=DEFAULT_SCHEMA_SQL)
    parser.add_argument("--duckdb", type=Path, default=DEFAULT_DUCKDB_PATH)
    args = parser.parse_args()

    build_pipeline(
        input_csv=args.input,
        processed_dir=args.processed_dir,
        schema_sql_path=args.schema_sql,
        duckdb_path=args.duckdb,
    )


if __name__ == "__main__":
    main()
