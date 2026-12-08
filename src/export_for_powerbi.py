"""Export Gold star-schema tables from DuckDB to clean CSV files for Power BI Desktop."""

from __future__ import annotations

import argparse
from pathlib import Path

import duckdb

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "processed" / "oowia_analytics.duckdb"
DEFAULT_EXPORT_DIR = PROJECT_ROOT / "data" / "processed" / "powerbi_export"

GOLD_TABLES = (
    "fact_order",
    "fact_order_line",
    "dim_date",
    "dim_product",
    "dim_location",
    "dim_courier",
    "dim_status",
)


def export_for_powerbi(
    db_path: Path = DEFAULT_DB_PATH,
    export_dir: Path = DEFAULT_EXPORT_DIR,
) -> dict[str, Path]:
    """Export all Gold star-schema tables to RFC-4180 UTF-8 CSV files."""
    if not db_path.exists():
        raise FileNotFoundError(f"DuckDB database not found: {db_path}")

    export_dir.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(db_path), read_only=True)
    exported: dict[str, Path] = {}
    try:
        for table in GOLD_TABLES:
            dest = export_dir / f"{table}.csv"
            dest_posix = dest.as_posix().replace("'", "''")
            row_count = int(con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
            con.execute(f"COPY {table} TO '{dest_posix}' (FORMAT CSV, HEADER TRUE)")
            size_mb = dest.stat().st_size / (1024 * 1024)
            print(f"[PowerBI Export] {table}: {row_count:,} rows -> {dest.name} ({size_mb:.2f} MB)")
            exported[table] = dest
    finally:
        con.close()

    print(f"[PowerBI Export] All {len(exported)} CSV files written to {export_dir}")
    return exported


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Export Gold star-schema tables to CSV for Power BI Desktop."
    )
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH)
    parser.add_argument("--export-dir", type=Path, default=DEFAULT_EXPORT_DIR)
    args = parser.parse_args()
    export_for_powerbi(db_path=args.db, export_dir=args.export_dir)


if __name__ == "__main__":
    main()
