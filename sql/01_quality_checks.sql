-- =============================================================================
-- Oowia 2025 India Order Analytics - Gold Quality & Reconciliation Checks
-- =============================================================================

-- 1. Table row counts across Gold star schema
SELECT 'fact_order_line' AS table_name, COUNT(*) AS row_count FROM fact_order_line
UNION ALL
SELECT 'fact_order', COUNT(*) FROM fact_order
UNION ALL
SELECT 'dim_date', COUNT(*) FROM dim_date
UNION ALL
SELECT 'dim_product', COUNT(*) FROM dim_product
UNION ALL
SELECT 'dim_location', COUNT(*) FROM dim_location
UNION ALL
SELECT 'dim_courier', COUNT(*) FROM dim_courier
UNION ALL
SELECT 'dim_status', COUNT(*) FROM dim_status;

-- 2. Unique ORDER NUMBER reconciliation (line grain vs order grain)
SELECT
    (SELECT COUNT(DISTINCT order_number) FROM fact_order_line) AS line_distinct_orders,
    (SELECT COUNT(*) FROM fact_order) AS fact_order_rows,
    (SELECT COUNT(DISTINCT order_number) FROM fact_order) AS fact_order_distinct_orders,
    (SELECT COUNT(*) FROM fact_order) - (SELECT COUNT(DISTINCT order_number) FROM fact_order) AS duplicate_order_rows;

-- 3. Null foreign / primary key checks on fact tables
SELECT
    COUNT(*) FILTER (WHERE order_line_id IS NULL) AS null_order_line_id,
    COUNT(*) FILTER (WHERE order_number IS NULL) AS null_order_number,
    COUNT(*) FILTER (WHERE invoice_number IS NULL) AS null_invoice_number,
    COUNT(*) FILTER (WHERE date_key IS NULL) AS null_date_key,
    COUNT(*) FILTER (WHERE product_key IS NULL) AS null_product_key,
    COUNT(*) FILTER (WHERE location_key IS NULL) AS null_location_key,
    COUNT(*) FILTER (WHERE courier_key IS NULL) AS null_courier_key,
    COUNT(*) FILTER (WHERE status_key IS NULL) AS null_status_key
FROM fact_order_line;

SELECT
    COUNT(*) FILTER (WHERE order_number IS NULL) AS null_order_number,
    COUNT(*) FILTER (WHERE date_key IS NULL) AS null_date_key,
    COUNT(*) FILTER (WHERE location_key IS NULL) AS null_location_key,
    COUNT(*) FILTER (WHERE order_status_group IS NULL) AS null_order_status_group
FROM fact_order;

-- 4. Financial & quantity reconciliation: line-level SUM vs order-level SUM
SELECT
    l.line_total_value,
    o.order_total_value,
    l.line_total_value - o.order_total_value AS value_diff,
    l.line_total_cost,
    o.order_total_cost,
    l.line_total_cost - o.order_total_cost AS cost_diff,
    l.line_total_qty,
    o.order_total_qty,
    l.line_total_qty - o.order_total_qty AS qty_diff
FROM (
    SELECT
        SUM(order_value) AS line_total_value,
        SUM(production_cost) AS line_total_cost,
        SUM(qty) AS line_total_qty
    FROM fact_order_line
) l
CROSS JOIN (
    SELECT
        SUM(order_value) AS order_total_value,
        SUM(production_cost) AS order_total_cost,
        SUM(total_qty) AS order_total_qty
    FROM fact_order
) o;

-- 5. Order status distribution and Terminal RTO Rate
WITH status_totals AS (
    SELECT
        COUNT(*) AS total_orders,
        COUNT(*) FILTER (WHERE order_status_group = 'Delivered') AS delivered_orders,
        COUNT(*) FILTER (WHERE order_status_group = 'RTO') AS rto_orders,
        COUNT(*) FILTER (WHERE order_status_group = 'Unresolved') AS unresolved_orders
    FROM fact_order
)
SELECT
    total_orders,
    delivered_orders,
    rto_orders,
    unresolved_orders,
    ROUND(100.0 * rto_orders / NULLIF(delivered_orders + rto_orders, 0), 4) AS terminal_rto_rate_pct
FROM status_totals;

-- 6. Prepaid vs COD Terminal RTO Rate
SELECT
    order_type,
    COUNT(*) AS total_orders,
    COUNT(*) FILTER (WHERE order_status_group = 'Delivered') AS delivered_orders,
    COUNT(*) FILTER (WHERE order_status_group = 'RTO') AS rto_orders,
    COUNT(*) FILTER (WHERE order_status_group = 'Unresolved') AS unresolved_orders,
    ROUND(100.0 * COUNT(*) FILTER (WHERE order_status_group = 'RTO')
        / NULLIF(COUNT(*) FILTER (WHERE order_status_group IN ('Delivered', 'RTO')), 0), 4) AS terminal_rto_rate_pct
FROM fact_order
GROUP BY order_type
ORDER BY order_type;
