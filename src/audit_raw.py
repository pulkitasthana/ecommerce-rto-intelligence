"""Audit the raw Oowia 2025 India Order CSV and write a structured summary."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_INPUT_PATH = PROJECT_ROOT / "data" / "raw" / "oowia_2025_orders.csv"
DEFAULT_OUTPUT_PATH = PROJECT_ROOT / "docs" / "raw_audit_summary.txt"


def format_value_counts(series: pd.Series, total_rows: int) -> list[str]:
    """Format value counts with counts and percentages, labeling empty strings clearly."""
    counts = series.value_counts(dropna=False)
    lines: list[str] = []
    for val, cnt in counts.items():
        label = "<EMPTY>" if val == "" else repr(val)
        pct = (cnt / total_rows * 100.0) if total_rows else 0.0
        lines.append(f"  - {label}: {cnt:,} ({pct:.2f}%)")
    return lines


def run_audit(input_path: Path = DEFAULT_INPUT_PATH, output_path: Path = DEFAULT_OUTPUT_PATH) -> Path:
    """Load raw CSV with strict string parsing and write audit summary to `output_path`."""
    if not input_path.exists():
        raise FileNotFoundError(
            f"Raw dataset not found at {input_path}. Run src/download_data.py first."
        )

    df = pd.read_csv(input_path, dtype=str, keep_default_na=False)
    total_rows = len(df)
    columns = list(df.columns)

    unique_orders = df["ORDER NUMBER"].nunique(dropna=False)
    extra_rows = total_rows - unique_orders

    order_counts = df["ORDER NUMBER"].value_counts(dropna=False)
    multi_line_order_ids = order_counts[order_counts > 1].index.tolist()
    non_empty_multi_ids = [oid for oid in multi_line_order_ids if oid != ""]
    sample_multi_ids = non_empty_multi_ids[:5] if non_empty_multi_ids else multi_line_order_ids[:5]

    # Strict date check on ORDER DATE (%d-%m-%Y)
    parsed_dates = pd.to_datetime(df["ORDER DATE"], format="%d-%m-%Y", errors="coerce")
    invalid_date_mask = parsed_dates.isna()
    invalid_date_count = int(invalid_date_mask.sum())
    valid_date_count = total_rows - invalid_date_count

    report_lines: list[str] = [
        "================================================================================",
        "OOWIA 2025 INDIA ORDER DATASET - RAW AUDIT SUMMARY",
        "================================================================================",
        f"Source file: {input_path}",
        "",
        "1. DATASET DIMENSIONS & SCHEMA",
        f"Total row count: {total_rows:,}",
        f"Total columns: {len(columns)}",
        "Column names:",
    ]
    for idx, col in enumerate(columns, start=1):
        report_lines.append(f"  {idx:2d}. {col}")

    report_lines.extend(
        [
            "",
            "2. ORDER NUMBER UNIQUENESS (GRAIN CHECK)",
            f"Total rows: {total_rows:,}",
            f"Unique ORDER NUMBER count: {unique_orders:,}",
            f"Extra rows beyond unique ORDER NUMBERs: {extra_rows:,}",
            f"Distinct ORDER NUMBERs appearing >1 time: {len(multi_line_order_ids):,}",
            "",
            "3. VALUE COUNTS: DELIVERY STATUS",
            *format_value_counts(df["DELIVERY STATUS"], total_rows),
            "",
            "4. VALUE COUNTS: ORDER TYPE",
            *format_value_counts(df["ORDER TYPE"], total_rows),
            "",
            "5. STRICT DATE CHECK: ORDER DATE (%d-%m-%Y)",
            f"Valid dates: {valid_date_count:,} ({(valid_date_count / total_rows * 100.0) if total_rows else 0.0:.4f}%)",
            f"Invalid dates: {invalid_date_count:,} ({(invalid_date_count / total_rows * 100.0) if total_rows else 0.0:.4f}%)",
        ]
    )

    if invalid_date_count > 0:
        invalid_examples = df.loc[invalid_date_mask, "ORDER DATE"].value_counts().head(10)
        report_lines.append("Top invalid ORDER DATE values (up to 10):")
        for val, cnt in invalid_examples.items():
            label = "<EMPTY>" if val == "" else repr(val)
            report_lines.append(f"  - {label}: {cnt:,}")

    report_lines.extend(
        [
            "",
            "6. MULTI-LINE ORDER EXAMPLES (5 ORDERS WITH SAME ORDER NUMBER APPEARING MULTIPLE TIMES)",
        ]
    )

    prod_cost_col = (
        "PRODUCTION COST (Inc. GST)"
        if "PRODUCTION COST (Inc. GST)" in df.columns
        else next((c for c in df.columns if c.startswith("PRODUCTION COST")), None)
    )
    if prod_cost_col is None:
        raise KeyError("Could not find a PRODUCTION COST column in raw CSV.")

    detail_cols = ["ORDER NUMBER", "ORDER VALUE", prod_cost_col]
    for optional_col in ("Qty", "DOIPE PRODUCT SKU", "DELIVERY STATUS", "ORDER TYPE", "ORDER DATE"):
        if optional_col in df.columns and optional_col not in detail_cols:
            detail_cols.append(optional_col)

    multi_subset = df.loc[df["ORDER NUMBER"].isin(sample_multi_ids), detail_cols]
    for rank, oid in enumerate(sample_multi_ids, start=1):
        subset = multi_subset.loc[multi_subset["ORDER NUMBER"] == oid]
        report_lines.append("")
        report_lines.append(f"Example {rank}: ORDER NUMBER = {oid!r} (rows = {len(subset)})")
        report_lines.append(subset.to_string(index=False))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(report_lines) + "\n", encoding="utf-8")
    print(f"Wrote raw audit summary to {output_path}")
    return output_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit raw Oowia 2025 orders CSV.")
    parser.add_argument(
        "--input",
        type=Path,
        default=DEFAULT_INPUT_PATH,
        help="Path to raw CSV file.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_PATH,
        help="Path to write raw audit summary text file.",
    )
    args = parser.parse_args()
    run_audit(input_path=args.input, output_path=args.output)


if __name__ == "__main__":
    main()
