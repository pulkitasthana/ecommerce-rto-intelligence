"""Step 3 EDA runner: execute sql/02_analysis.sql, reconcile SQL vs Python, and save charts & findings."""

from __future__ import annotations

import argparse
import os
import re
import tempfile
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "mpl_cache"))

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "processed" / "oowia_analytics.duckdb"
DEFAULT_PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
DEFAULT_ANALYSIS_SQL = PROJECT_ROOT / "sql" / "02_analysis.sql"
DEFAULT_FINDINGS_PATH = PROJECT_ROOT / "docs" / "eda_findings.txt"
DEFAULT_CHARTS_DIR = PROJECT_ROOT / "docs" / "charts"


def parse_named_queries(sql_path: Path) -> dict[str, str]:
    """Parse `-- [QUERY <id>: <name>]` sections from a SQL file."""
    text = sql_path.read_text(encoding="utf-8")
    pattern = re.compile(r"^--\s*\[QUERY\s+[^:]+:\s*([a-zA-Z0-9_]+)\]\s*$", re.MULTILINE)
    matches = list(pattern.finditer(text))
    if not matches:
        raise ValueError(f"No named [QUERY ...] markers found in {sql_path}")

    queries: dict[str, str] = {}
    for idx, match in enumerate(matches):
        name = match.group(1)
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
        sql_block = text[start:end].strip().rstrip(";").strip()
        queries[name] = sql_block
    return queries


def reconcile_sql_vs_python(
    con: duckdb.DuckDBPyConnection,
    processed_dir: Path,
) -> pd.DataFrame:
    """Compare headline SQL totals (DuckDB) against Python (Pandas on Parquet)."""
    sql_row = con.execute(
        """
        SELECT
            COUNT(*) AS unique_orders,
            COUNT(*) FILTER (WHERE order_status_group = 'Delivered') AS delivered_orders,
            COUNT(*) FILTER (WHERE order_status_group = 'RTO') AS rto_orders,
            COUNT(*) FILTER (WHERE order_status_group = 'Unresolved') AS unresolved_orders,
            CAST(SUM(order_value) AS DOUBLE) AS total_order_value,
            CAST(SUM(production_cost) AS DOUBLE) AS total_production_cost,
            CAST(SUM(gross_margin) AS DOUBLE) AS total_contribution_proxy
        FROM fact_order
        """
    ).fetchone()

    parquet_path = (processed_dir / "fact_order.parquet").as_posix().replace("'", "''")
    py_con = duckdb.connect()
    try:
        orders_df = py_con.execute(
            f"""
            SELECT
                order_number,
                order_status_group,
                CAST(order_value AS DOUBLE) AS order_value,
                CAST(production_cost AS DOUBLE) AS production_cost,
                CAST(gross_margin AS DOUBLE) AS gross_margin
            FROM read_parquet('{parquet_path}')
            """
        ).fetchdf()
    finally:
        py_con.close()
    py_unique = int(len(orders_df))
    py_delivered = int((orders_df["order_status_group"] == "Delivered").sum())
    py_rto = int((orders_df["order_status_group"] == "RTO").sum())
    py_unresolved = int((orders_df["order_status_group"] == "Unresolved").sum())
    py_val = float(orders_df["order_value"].astype(float).sum())
    py_cost = float(orders_df["production_cost"].astype(float).sum())
    py_margin = float(orders_df["gross_margin"].astype(float).sum())

    sql_rto_rate = 100.0 * sql_row[2] / (sql_row[1] + sql_row[2])
    py_rto_rate = 100.0 * py_rto / (py_delivered + py_rto)

    rows = [
        ("Unique Orders", sql_row[0], py_unique, sql_row[0] - py_unique),
        ("Delivered Orders", sql_row[1], py_delivered, sql_row[1] - py_delivered),
        ("RTO Orders", sql_row[2], py_rto, sql_row[2] - py_rto),
        ("Unresolved Orders", sql_row[3], py_unresolved, sql_row[3] - py_unresolved),
        ("Terminal RTO Rate (%)", round(sql_rto_rate, 6), round(py_rto_rate, 6), round(sql_rto_rate - py_rto_rate, 8)),
        ("Total Order Value (INR)", round(sql_row[4], 2), round(py_val, 2), round(sql_row[4] - py_val, 4)),
        ("Total Production Cost (INR)", round(sql_row[5], 2), round(py_cost, 2), round(sql_row[5] - py_cost, 4)),
        ("Contribution Proxy (INR)", round(sql_row[6], 2), round(py_margin, 2), round(sql_row[6] - py_margin, 4)),
    ]
    rec_df = pd.DataFrame(rows, columns=["metric", "duckdb_sql", "python_parquet", "diff"])

    # Assert exact reconciliation within floating-point rounding tolerance
    assert int(sql_row[0]) == py_unique
    assert int(sql_row[1]) == py_delivered
    assert int(sql_row[2]) == py_rto
    assert int(sql_row[3]) == py_unresolved
    assert abs(sql_row[4] - py_val) < 1e-2
    assert abs(sql_row[5] - py_cost) < 1e-2
    return rec_df


def generate_charts(
    results: dict[str, pd.DataFrame],
    prepaid_cod_df: pd.DataFrame,
    charts_dir: Path,
) -> list[Path]:
    """Generate and save 4 Matplotlib charts for Step 3 EDA."""
    charts_dir.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update(
        {
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "axes.edgecolor": "#CCCCCC",
            "axes.grid": True,
            "grid.alpha": 0.3,
            "font.size": 10,
        }
    )
    saved: list[Path] = []

    # Chart 1: Monthly order volume & Terminal RTO Rate
    m = results["monthly_trend"].copy()
    fig, ax1 = plt.subplots(figsize=(11, 5.2))
    x = range(len(m))
    ax1.bar(x, m["terminal_orders"] / 1000.0, width=0.55, color="#4C78A8", alpha=0.85, label="Terminal Orders (k)")
    ax1.set_ylabel("Terminal Orders (Thousands)", color="#4C78A8")
    ax1.set_xticks(list(x))
    ax1.set_xticklabels(m["year_month"], rotation=35, ha="right")
    ax1.set_ylim(0, max(m["terminal_orders"] / 1000.0) * 1.25)

    ax2 = ax1.twinx()
    ax2.grid(False)
    ax2.plot(x, m["terminal_rto_rate_pct"], color="#E45756", marker="o", linewidth=2.2, label="Terminal RTO Rate (%)")
    ax2.set_ylabel("Terminal RTO Rate (%)", color="#E45756")
    ax2.set_ylim(20, 34)
    for idx, val in enumerate(m["terminal_rto_rate_pct"]):
        ax2.annotate(f"{val:.1f}%", (idx, val), textcoords="offset points", xytext=(0, 7), ha="center", fontsize=8.5, color="#B22222")

    plt.title("Monthly Terminal Order Volume & Terminal RTO Rate (2025)", fontweight="bold", pad=12)
    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, loc="upper left", frameon=True)
    fig.tight_layout()
    c1 = charts_dir / "01_monthly_order_rto_trend.png"
    fig.savefig(c1, dpi=150)
    plt.close(fig)
    saved.append(c1)

    # Chart 2: Courier partner RTO Rate vs Terminal Volume (>= 1,000 terminal lines)
    c = results["courier_performance"].sort_values("terminal_rto_rate_pct", ascending=True)
    fig, (ax_l, ax_r) = plt.subplots(1, 2, figsize=(12, 4.8), sharey=True)
    y = range(len(c))
    bars_rate = ax_l.barh(y, c["terminal_rto_rate_pct"], color="#E45756", alpha=0.88)
    ax_l.set_yticks(list(y))
    ax_l.set_yticklabels(c["courier_partner"])
    ax_l.set_xlabel("Line Terminal RTO Rate (%)")
    ax_l.set_xlim(0, max(c["terminal_rto_rate_pct"]) * 1.25)
    ax_l.set_title("Terminal RTO Rate (%)")
    for bar, val in zip(bars_rate, c["terminal_rto_rate_pct"]):
        ax_l.text(val + 0.3, bar.get_y() + bar.get_height() / 2, f"{val:.2f}%", va="center", fontsize=9)

    bars_vol = ax_r.barh(y, c["terminal_lines"] / 1000.0, color="#4C78A8", alpha=0.88)
    ax_r.set_xlabel("Terminal Shipments (Thousands of Lines)")
    ax_r.set_xlim(0, max(c["terminal_lines"] / 1000.0) * 1.22)
    ax_r.set_title("Terminal Volume (Lines)")
    for bar, val in zip(bars_vol, c["terminal_lines"] / 1000.0):
        ax_r.text(val + 2.5, bar.get_y() + bar.get_height() / 2, f"{val:,.1f}k", va="center", fontsize=9)

    fig.suptitle("Courier Partner Performance (>= 1,000 Terminal Lines)", fontweight="bold", y=1.01)
    fig.tight_layout()
    c2 = charts_dir / "02_courier_rto_vs_volume.png"
    fig.savefig(c2, dpi=150, bbox_inches="tight")
    plt.close(fig)
    saved.append(c2)

    # Chart 3: Top 15 States by RTO Contribution Exposure
    s = results["top_15_states"].sort_values("rto_contribution_exposure", ascending=True)
    fig, ax = plt.subplots(figsize=(10.5, 6.0))
    exposure_lakhs = s["rto_contribution_exposure"] / 1e5
    bars = ax.barh(s["state"], exposure_lakhs, color="#F58518", alpha=0.88)
    ax.set_xlabel("RTO Contribution Exposure (INR Lakhs)")
    ax.set_xlim(0, max(exposure_lakhs) * 1.28)
    ax.set_title("Top 15 States by RTO Contribution Exposure (Annotated with Terminal RTO Rate)", fontweight="bold", pad=10)
    for bar, exp_l, rate in zip(bars, exposure_lakhs, s["terminal_rto_rate_pct"]):
        ax.text(
            exp_l + max(exposure_lakhs) * 0.015,
            bar.get_y() + bar.get_height() / 2,
            f"Rs {exp_l:,.1f}L ({rate:.2f}%)",
            va="center",
            fontsize=8.8,
        )
    fig.tight_layout()
    c3 = charts_dir / "03_top_states_rto_exposure.png"
    fig.savefig(c3, dpi=150)
    plt.close(fig)
    saved.append(c3)

    # Chart 4: Prepaid vs COD Comparison
    pc = prepaid_cod_df.sort_values("order_type")
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 4.5))
    x_pc = range(len(pc))
    deliv_pct = 100.0 * pc["delivered_orders"] / pc["total_orders"]
    rto_pct = 100.0 * pc["rto_orders"] / pc["total_orders"]
    unres_pct = 100.0 * pc["unresolved_orders"] / pc["total_orders"]

    ax1.bar(x_pc, deliv_pct, label="Delivered", color="#54A24B")
    ax1.bar(x_pc, rto_pct, bottom=deliv_pct, label="RTO", color="#E45756")
    ax1.bar(x_pc, unres_pct, bottom=deliv_pct + rto_pct, label="Unresolved", color="#BAB0AC")
    ax1.set_xticks(list(x_pc))
    ax1.set_xticklabels(pc["order_type"])
    ax1.set_ylabel("Share of Total Orders (%)")
    ax1.set_title("Order Status Mix (All Orders)")
    ax1.legend(loc="upper right", fontsize=8.5)

    bars_rto = ax2.bar(x_pc, pc["terminal_rto_rate_pct"], width=0.45, color=["#4C78A8", "#72B7B2"])
    ax2.set_xticks(list(x_pc))
    ax2.set_xticklabels(pc["order_type"])
    ax2.set_ylabel("Terminal RTO Rate (%)")
    ax2.set_ylim(0, 35)
    ax2.set_title("Terminal RTO Rate: Prepaid vs COD")
    for bar, val in zip(bars_rto, pc["terminal_rto_rate_pct"]):
        ax2.text(bar.get_x() + bar.get_width() / 2, val + 0.7, f"{val:.2f}%", ha="center", fontweight="bold")

    fig.suptitle("Payment Mode Analysis: Prepaid vs COD (2025)", fontweight="bold", y=1.01)
    fig.tight_layout()
    c4 = charts_dir / "04_prepaid_vs_cod_rto.png"
    fig.savefig(c4, dpi=150, bbox_inches="tight")
    plt.close(fig)
    saved.append(c4)

    return saved


def run_eda(
    db_path: Path = DEFAULT_DB_PATH,
    processed_dir: Path = DEFAULT_PROCESSED_DIR,
    sql_path: Path = DEFAULT_ANALYSIS_SQL,
    findings_path: Path = DEFAULT_FINDINGS_PATH,
    charts_dir: Path = DEFAULT_CHARTS_DIR,
) -> Path:
    """Execute SQL analysis, reconcile SQL vs Python, write charts and eda_findings.txt."""
    if not db_path.exists():
        raise FileNotFoundError(f"DuckDB database not found: {db_path}")

    queries = parse_named_queries(sql_path)
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        rec_df = reconcile_sql_vs_python(con, processed_dir)
        results = {name: con.execute(sql).fetchdf() for name, sql in queries.items()}

        prepaid_cod_df = con.execute(
            """
            SELECT
                order_type,
                COUNT(*) AS total_orders,
                COUNT(*) FILTER (WHERE order_status_group = 'Delivered') AS delivered_orders,
                COUNT(*) FILTER (WHERE order_status_group = 'RTO') AS rto_orders,
                COUNT(*) FILTER (WHERE order_status_group = 'Unresolved') AS unresolved_orders,
                ROUND(100.0 * COUNT(*) FILTER (WHERE order_status_group = 'RTO')
                    / NULLIF(COUNT(*) FILTER (WHERE is_terminal), 0), 2) AS terminal_rto_rate_pct
            FROM fact_order
            GROUP BY order_type
            ORDER BY order_type
            """
        ).fetchdf()

        line_rto_summary = con.execute(
            """
            SELECT
                COUNT(*) AS total_lines,
                COUNT(*) FILTER (WHERE status_group = 'Delivered') AS delivered_lines,
                COUNT(*) FILTER (WHERE status_group = 'RTO') AS rto_lines,
                COUNT(*) FILTER (WHERE status_group = 'Unresolved') AS unresolved_lines,
                ROUND(100.0 * COUNT(*) FILTER (WHERE status_group = 'RTO')
                    / NULLIF(COUNT(*) FILTER (WHERE is_terminal), 0), 4) AS line_terminal_rto_pct
            FROM fact_order_line
            """
        ).fetchdf()
    finally:
        con.close()

    chart_paths = generate_charts(results, prepaid_cod_df, charts_dir)

    line_rto_pct = float(line_rto_summary.iloc[0]["line_terminal_rto_pct"])
    order_rto_pct = float(
        rec_df.loc[rec_df["metric"] == "Terminal RTO Rate (%)", "duckdb_sql"].iloc[0]
    )

    report_sections = [
        "================================================================================",
        "OOWIA 2025 INDIA ORDER ANALYTICS - EXPLORATORY DATA ANALYSIS (STEP 3)",
        "================================================================================",
        "",
        "1. SQL (DuckDB) vs. PYTHON (Pandas/Parquet) RECONCILIATION",
        rec_df.to_string(index=False),
        "",
        "2. GRAIN NOTE: LINE-LEVEL vs. ORDER-LEVEL TERMINAL RTO RATE",
        line_rto_summary.to_string(index=False),
        (
            f"Note: Line-item Terminal RTO Rate is {line_rto_pct:.2f}%, whereas Order-level Terminal RTO Rate is {order_rto_pct:.2f}%.\n"
            "Because multi-line orders (159,397 orders) carry independent line statuses and any order with\n"
            "at least one RTO line is classified as RTO in fact_order, multi-line orders amplify order-level RTO."
        ),
        "",
        "3. PAYMENT MODE: PREPAID vs. COD",
        prepaid_cod_df.to_string(index=False),
        "",
        "4. MONTHLY TREND (ORDER VOLUME, TERMINAL RTO RATE, CONTRIBUTION PROXY)",
        results["monthly_trend"].to_string(index=False),
        "",
        "5. COURIER PARTNER PERFORMANCE (LINE GRAIN, >= 1,000 TERMINAL LINES)",
        results["courier_performance"].to_string(index=False),
        "",
        "6. TOP 15 STATES BY RTO VOLUME & TERMINAL RTO RATE (>= 1,000 TERMINAL ORDERS)",
        results["top_15_states"].to_string(index=False),
        "",
        "7. TOP 15 CITIES BY RTO VOLUME & TERMINAL RTO RATE (>= 1,000 TERMINAL ORDERS)",
        results["top_15_cities"].to_string(index=False),
        "",
        "8. PRODUCT CATEGORY RTO & CONTRIBUTION PROXY AT RTO (LINE GRAIN)",
        results["product_category_rto"].to_string(index=False),
        "",
        "9. PROCESS TYPE RTO & CONTRIBUTION PROXY AT RTO (LINE GRAIN)",
        results["process_type_rto"].to_string(index=False),
        "",
        "10. TOP 20 HIGH-RISK SEGMENTS (ORDER TYPE x COURIER x STATE, >= 500 TERMINAL LINES)",
        results["high_risk_segments"].to_string(index=False),
        "",
        "11. GENERATED CHARTS",
        *[f"  - {p.relative_to(PROJECT_ROOT).as_posix()}" for p in chart_paths],
    ]

    findings_path.parent.mkdir(parents=True, exist_ok=True)
    findings_path.write_text("\n".join(report_sections) + "\n", encoding="utf-8")
    print(f"Saved EDA findings to {findings_path}")
    for cp in chart_paths:
        print(f"Saved chart: {cp}")
    return findings_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Step 3 SQL + Python EDA.")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH)
    parser.add_argument("--processed-dir", type=Path, default=DEFAULT_PROCESSED_DIR)
    parser.add_argument("--sql", type=Path, default=DEFAULT_ANALYSIS_SQL)
    parser.add_argument("--output", type=Path, default=DEFAULT_FINDINGS_PATH)
    parser.add_argument("--charts-dir", type=Path, default=DEFAULT_CHARTS_DIR)
    args = parser.parse_args()
    run_eda(
        db_path=args.db,
        processed_dir=args.processed_dir,
        sql_path=args.sql,
        findings_path=args.output,
        charts_dir=args.charts_dir,
    )


if __name__ == "__main__":
    main()
