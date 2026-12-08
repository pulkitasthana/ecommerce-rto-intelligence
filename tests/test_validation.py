"""Automated validation suite for Oowia 2025 Silver & Gold processed outputs."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import duckdb
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
DUCKDB_PATH = PROCESSED_DIR / "oowia_analytics.duckdb"

EXPECTED_LINE_ROWS = 1_000_000
EXPECTED_UNIQUE_ORDERS = 636_120

FORBIDDEN_PII_NAMES = {
    "customer name",
    "customer mobile",
    "customer address",
    "customer_name",
    "customer_mobile",
    "customer_address",
}

EXPECTED_PARQUET_FILES = (
    "silver_order_lines.parquet",
    "dim_date.parquet",
    "dim_product.parquet",
    "dim_location.parquet",
    "dim_courier.parquet",
    "dim_status.parquet",
    "fact_order_line.parquet",
    "fact_order.parquet",
)


@pytest.fixture(scope="module")
def db_con() -> duckdb.DuckDBPyConnection:
    assert DUCKDB_PATH.exists(), f"Missing DuckDB database: {DUCKDB_PATH}"
    con = duckdb.connect(str(DUCKDB_PATH), read_only=True)
    yield con
    con.close()


def test_processed_files_exist() -> None:
    for filename in EXPECTED_PARQUET_FILES:
        path = PROCESSED_DIR / filename
        assert path.exists() and path.stat().st_size > 0, f"Missing or empty Parquet: {path}"


def test_fact_order_line_row_count(db_con: duckdb.DuckDBPyConnection) -> None:
    duckdb_count = db_con.execute("SELECT COUNT(*) FROM fact_order_line").fetchone()[0]
    parquet_path = (PROCESSED_DIR / "fact_order_line.parquet").as_posix()
    parquet_count = db_con.execute(
        f"SELECT COUNT(*) FROM read_parquet('{parquet_path}')"
    ).fetchone()[0]

    assert duckdb_count == EXPECTED_LINE_ROWS
    assert parquet_count == EXPECTED_LINE_ROWS


def test_fact_order_unique_orders_no_duplicates(db_con: duckdb.DuckDBPyConnection) -> None:
    row_count, unique_orders = db_con.execute(
        "SELECT COUNT(*), COUNT(DISTINCT order_number) FROM fact_order"
    ).fetchone()
    parquet_path = (PROCESSED_DIR / "fact_order.parquet").as_posix()
    pq_rows, pq_unique = db_con.execute(
        f"SELECT COUNT(*), COUNT(DISTINCT order_number) FROM read_parquet('{parquet_path}')"
    ).fetchone()

    assert row_count == EXPECTED_UNIQUE_ORDERS
    assert unique_orders == EXPECTED_UNIQUE_ORDERS
    assert pq_rows == EXPECTED_UNIQUE_ORDERS
    assert pq_unique == EXPECTED_UNIQUE_ORDERS


def test_financial_totals_match_between_line_and_order(
    db_con: duckdb.DuckDBPyConnection,
) -> None:
    line_val, line_cost = db_con.execute(
        "SELECT SUM(order_value), SUM(production_cost) FROM fact_order_line"
    ).fetchone()
    order_val, order_cost = db_con.execute(
        "SELECT SUM(order_value), SUM(production_cost) FROM fact_order"
    ).fetchone()

    assert isinstance(line_val, Decimal)
    assert isinstance(order_val, Decimal)
    assert line_val == order_val
    assert line_cost == order_cost


def test_no_pii_columns_in_any_processed_table(db_con: duckdb.DuckDBPyConnection) -> None:
    # Check all DuckDB tables
    tables = [row[0] for row in db_con.execute("SHOW TABLES").fetchall()]
    assert len(tables) >= 7
    for table in tables:
        cols = [row[0].lower() for row in db_con.execute(f"DESCRIBE {table}").fetchall()]
        overlap = FORBIDDEN_PII_NAMES.intersection(cols)
        assert not overlap, f"PII columns {overlap} found in DuckDB table {table}"

    # Check all Parquet files in data/processed
    for pq_path in PROCESSED_DIR.glob("*.parquet"):
        cols = [
            row[0].lower()
            for row in db_con.execute(
                f"DESCRIBE SELECT * FROM read_parquet('{pq_path.as_posix()}')"
            ).fetchall()
        ]
        overlap = FORBIDDEN_PII_NAMES.intersection(cols)
        assert not overlap, f"PII columns {overlap} found in Parquet {pq_path.name}"


def test_string_columns_preserved_and_no_null_keys(
    db_con: duckdb.DuckDBPyConnection,
) -> None:
    line_types = dict(
        db_con.execute("SELECT column_name, column_type FROM (DESCRIBE fact_order_line)").fetchall()
    )
    loc_types = dict(
        db_con.execute("SELECT column_name, column_type FROM (DESCRIBE dim_location)").fetchall()
    )
    prod_types = dict(
        db_con.execute("SELECT column_name, column_type FROM (DESCRIBE dim_product)").fetchall()
    )

    assert line_types["order_number"] == "VARCHAR"
    assert line_types["invoice_number"] == "VARCHAR"
    assert line_types["awb_number"] == "VARCHAR"
    assert loc_types["pin"] == "VARCHAR"
    assert prod_types["size"] == "VARCHAR"

    null_keys = db_con.execute(
        """
        SELECT
            COUNT(*) FILTER (
                WHERE date_key IS NULL
                   OR product_key IS NULL
                   OR location_key IS NULL
                   OR courier_key IS NULL
                   OR status_key IS NULL
            )
        FROM fact_order_line
        """
    ).fetchone()[0]
    assert null_keys == 0


def test_order_status_rules_and_terminal_rto_rate_excludes_unresolved(
    db_con: duckdb.DuckDBPyConnection,
) -> None:
    # Verify exact order_status_group classification rules and is_terminal flag
    rule_violations = db_con.execute(
        """
        SELECT COUNT(*)
        FROM fact_order
        WHERE order_status_group != CASE
                WHEN rto_line_count > 0 THEN 'RTO'
                WHEN delivered_line_count = line_count THEN 'Delivered'
                ELSE 'Unresolved'
            END
           OR is_terminal != (order_status_group IN ('Delivered', 'RTO'))
        """
    ).fetchone()[0]
    assert rule_violations == 0

    delivered, rto, unresolved, total = db_con.execute(
        """
        SELECT
            COUNT(*) FILTER (WHERE order_status_group = 'Delivered'),
            COUNT(*) FILTER (WHERE order_status_group = 'RTO'),
            COUNT(*) FILTER (WHERE order_status_group = 'Unresolved'),
            COUNT(*)
        FROM fact_order
        """
    ).fetchone()

    assert delivered + rto + unresolved == total == EXPECTED_UNIQUE_ORDERS
    assert unresolved > 0
    assert delivered > 0
    assert rto > 0

    terminal_rto_rate = rto / (delivered + rto)
    naive_total_rto_rate = rto / total
    assert terminal_rto_rate > naive_total_rto_rate
    assert 0.0 < terminal_rto_rate < 1.0
