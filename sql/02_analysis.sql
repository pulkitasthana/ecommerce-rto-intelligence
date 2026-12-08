-- =============================================================================
-- Oowia 2025 India Order Analytics - Step 3 Analytical SQL Queries (DuckDB)
-- =============================================================================
-- Executed against: data/processed/oowia_analytics.duckdb
-- Conventions:
--   * Terminal RTO Rate = RTO / (Delivered + RTO), excluding Unresolved.
--   * Pre-logistics contribution proxy = order_value - production_cost (gross_margin).
-- =============================================================================

-- [QUERY 1: monthly_trend]
-- Monthly order volume, terminal RTO rate, and pre-logistics contribution proxy
WITH monthly_orders AS (
    SELECT
        d.year_month,
        d.month,
        COUNT(*) AS total_orders,
        COUNT(*) FILTER (WHERE o.order_status_group = 'Delivered') AS delivered_orders,
        COUNT(*) FILTER (WHERE o.order_status_group = 'RTO') AS rto_orders,
        COUNT(*) FILTER (WHERE o.order_status_group = 'Unresolved') AS unresolved_orders,
        COUNT(*) FILTER (WHERE o.is_terminal) AS terminal_orders,
        SUM(o.order_value) AS total_order_value,
        SUM(o.production_cost) AS total_production_cost,
        SUM(o.gross_margin) AS total_contribution_proxy,
        SUM(o.gross_margin) FILTER (WHERE o.order_status_group = 'Delivered') AS delivered_contribution_proxy,
        SUM(o.gross_margin) FILTER (WHERE o.order_status_group = 'RTO') AS rto_contribution_exposure
    FROM fact_order o
    JOIN dim_date d ON o.date_key = d.date_key
    GROUP BY d.year_month, d.month
),
monthly_kpis AS (
    SELECT
        year_month,
        month,
        total_orders,
        delivered_orders,
        rto_orders,
        unresolved_orders,
        terminal_orders,
        ROUND(100.0 * rto_orders / NULLIF(terminal_orders, 0), 2) AS terminal_rto_rate_pct,
        ROUND(total_order_value, 2) AS total_order_value,
        ROUND(total_production_cost, 2) AS total_production_cost,
        ROUND(total_contribution_proxy, 2) AS total_contribution_proxy,
        ROUND(delivered_contribution_proxy, 2) AS delivered_contribution_proxy,
        ROUND(rto_contribution_exposure, 2) AS rto_contribution_exposure
    FROM monthly_orders
)
SELECT
    year_month,
    total_orders,
    delivered_orders,
    rto_orders,
    unresolved_orders,
    terminal_orders,
    terminal_rto_rate_pct,
    ROUND(terminal_rto_rate_pct - LAG(terminal_rto_rate_pct) OVER (ORDER BY month), 2) AS mom_rto_pp_change,
    total_order_value,
    total_production_cost,
    total_contribution_proxy,
    delivered_contribution_proxy,
    rto_contribution_exposure,
    ROUND(100.0 * rto_orders / NULLIF(SUM(rto_orders) OVER (), 0), 2) AS share_of_annual_rto_pct
FROM monthly_kpis
ORDER BY month;

-- [QUERY 2: courier_performance]
-- Courier partner RTO rate and volume (line grain, >= 1,000 terminal lines, RANK() window)
WITH courier_stats AS (
    SELECT
        c.courier_partner,
        c.shipping_mode,
        COUNT(*) AS total_lines,
        COUNT(DISTINCT l.order_number) AS distinct_orders,
        COUNT(*) FILTER (WHERE l.status_group = 'Delivered') AS delivered_lines,
        COUNT(*) FILTER (WHERE l.status_group = 'RTO') AS rto_lines,
        COUNT(*) FILTER (WHERE l.status_group = 'Unresolved') AS unresolved_lines,
        COUNT(*) FILTER (WHERE l.is_terminal) AS terminal_lines,
        ROUND(SUM(l.order_value) FILTER (WHERE l.status_group = 'RTO'), 2) AS rto_order_value,
        ROUND(SUM(l.gross_margin) FILTER (WHERE l.status_group = 'RTO'), 2) AS rto_contribution_exposure
    FROM fact_order_line l
    JOIN dim_courier c ON l.courier_key = c.courier_key
    GROUP BY c.courier_partner, c.shipping_mode
    HAVING COUNT(*) FILTER (WHERE l.is_terminal) >= 1000
)
SELECT
    RANK() OVER (ORDER BY 1.0 * rto_lines / NULLIF(terminal_lines, 0) DESC) AS rto_rate_rank,
    courier_partner,
    shipping_mode,
    total_lines,
    distinct_orders,
    terminal_lines,
    delivered_lines,
    rto_lines,
    unresolved_lines,
    ROUND(100.0 * rto_lines / NULLIF(terminal_lines, 0), 2) AS terminal_rto_rate_pct,
    ROUND(100.0 * terminal_lines / NULLIF(SUM(terminal_lines) OVER (), 0), 2) AS terminal_volume_share_pct,
    rto_order_value,
    rto_contribution_exposure
FROM courier_stats
ORDER BY rto_rate_rank, terminal_lines DESC;

-- [QUERY 3A: top_15_states]
-- Top 15 States by RTO volume and terminal RTO rate (order grain, >= 1,000 terminal orders)
WITH state_stats AS (
    SELECT
        loc.state,
        COUNT(*) AS total_orders,
        COUNT(*) FILTER (WHERE o.order_status_group = 'Delivered') AS delivered_orders,
        COUNT(*) FILTER (WHERE o.order_status_group = 'RTO') AS rto_orders,
        COUNT(*) FILTER (WHERE o.order_status_group = 'Unresolved') AS unresolved_orders,
        COUNT(*) FILTER (WHERE o.is_terminal) AS terminal_orders,
        ROUND(SUM(o.order_value) FILTER (WHERE o.order_status_group = 'RTO'), 2) AS rto_order_value,
        ROUND(SUM(o.gross_margin) FILTER (WHERE o.order_status_group = 'RTO'), 2) AS rto_contribution_exposure
    FROM fact_order o
    JOIN dim_location loc ON o.location_key = loc.location_key
    GROUP BY loc.state
    HAVING COUNT(*) FILTER (WHERE o.is_terminal) >= 1000
)
SELECT
    RANK() OVER (ORDER BY rto_orders DESC) AS rto_volume_rank,
    RANK() OVER (ORDER BY 1.0 * rto_orders / NULLIF(terminal_orders, 0) DESC) AS rto_rate_rank,
    state,
    total_orders,
    terminal_orders,
    delivered_orders,
    rto_orders,
    ROUND(100.0 * rto_orders / NULLIF(terminal_orders, 0), 2) AS terminal_rto_rate_pct,
    ROUND(100.0 * rto_orders / NULLIF(SUM(rto_orders) OVER (), 0), 2) AS share_of_rto_pct,
    rto_order_value,
    rto_contribution_exposure
FROM state_stats
ORDER BY rto_orders DESC
LIMIT 15;

-- [QUERY 3B: top_15_cities]
-- Top 15 Cities by RTO volume and terminal RTO rate (order grain, >= 1,000 terminal orders)
WITH city_stats AS (
    SELECT
        loc.city,
        loc.state,
        COUNT(*) AS total_orders,
        COUNT(*) FILTER (WHERE o.order_status_group = 'Delivered') AS delivered_orders,
        COUNT(*) FILTER (WHERE o.order_status_group = 'RTO') AS rto_orders,
        COUNT(*) FILTER (WHERE o.is_terminal) AS terminal_orders,
        ROUND(SUM(o.order_value) FILTER (WHERE o.order_status_group = 'RTO'), 2) AS rto_order_value,
        ROUND(SUM(o.gross_margin) FILTER (WHERE o.order_status_group = 'RTO'), 2) AS rto_contribution_exposure
    FROM fact_order o
    JOIN dim_location loc ON o.location_key = loc.location_key
    GROUP BY loc.city, loc.state
    HAVING COUNT(*) FILTER (WHERE o.is_terminal) >= 1000
)
SELECT
    RANK() OVER (ORDER BY rto_orders DESC) AS rto_volume_rank,
    RANK() OVER (ORDER BY 1.0 * rto_orders / NULLIF(terminal_orders, 0) DESC) AS rto_rate_rank,
    city,
    state,
    total_orders,
    terminal_orders,
    delivered_orders,
    rto_orders,
    ROUND(100.0 * rto_orders / NULLIF(terminal_orders, 0), 2) AS terminal_rto_rate_pct,
    rto_order_value,
    rto_contribution_exposure
FROM city_stats
ORDER BY rto_orders DESC
LIMIT 15;

-- [QUERY 4A: product_category_rto]
-- Product category RTO rate and contribution proxy at RTO (line grain)
WITH category_stats AS (
    SELECT
        p.product_category_code,
        COUNT(*) AS total_lines,
        COUNT(*) FILTER (WHERE l.status_group = 'Delivered') AS delivered_lines,
        COUNT(*) FILTER (WHERE l.status_group = 'RTO') AS rto_lines,
        COUNT(*) FILTER (WHERE l.is_terminal) AS terminal_lines,
        ROUND(SUM(l.gross_margin), 2) AS total_contribution_proxy,
        ROUND(SUM(l.order_value) FILTER (WHERE l.status_group = 'RTO'), 2) AS rto_order_value,
        ROUND(SUM(l.production_cost) FILTER (WHERE l.status_group = 'RTO'), 2) AS rto_production_cost,
        ROUND(SUM(l.gross_margin) FILTER (WHERE l.status_group = 'RTO'), 2) AS rto_contribution_proxy
    FROM fact_order_line l
    JOIN dim_product p ON l.product_key = p.product_key
    GROUP BY p.product_category_code
)
SELECT
    RANK() OVER (ORDER BY rto_contribution_proxy DESC) AS rto_exposure_rank,
    product_category_code,
    total_lines,
    terminal_lines,
    delivered_lines,
    rto_lines,
    ROUND(100.0 * rto_lines / NULLIF(terminal_lines, 0), 2) AS terminal_rto_rate_pct,
    total_contribution_proxy,
    rto_order_value,
    rto_production_cost,
    rto_contribution_proxy
FROM category_stats
ORDER BY rto_exposure_rank;

-- [QUERY 4B: process_type_rto]
-- Process type RTO rate and contribution proxy at RTO (line grain)
WITH process_stats AS (
    SELECT
        l.process_type,
        COUNT(*) AS total_lines,
        COUNT(*) FILTER (WHERE l.status_group = 'Delivered') AS delivered_lines,
        COUNT(*) FILTER (WHERE l.status_group = 'RTO') AS rto_lines,
        COUNT(*) FILTER (WHERE l.is_terminal) AS terminal_lines,
        ROUND(SUM(l.gross_margin), 2) AS total_contribution_proxy,
        ROUND(SUM(l.order_value) FILTER (WHERE l.status_group = 'RTO'), 2) AS rto_order_value,
        ROUND(SUM(l.production_cost) FILTER (WHERE l.status_group = 'RTO'), 2) AS rto_production_cost,
        ROUND(SUM(l.gross_margin) FILTER (WHERE l.status_group = 'RTO'), 2) AS rto_contribution_proxy
    FROM fact_order_line l
    GROUP BY l.process_type
)
SELECT
    RANK() OVER (ORDER BY rto_contribution_proxy DESC) AS rto_exposure_rank,
    process_type,
    total_lines,
    terminal_lines,
    delivered_lines,
    rto_lines,
    ROUND(100.0 * rto_lines / NULLIF(terminal_lines, 0), 2) AS terminal_rto_rate_pct,
    total_contribution_proxy,
    rto_order_value,
    rto_production_cost,
    rto_contribution_proxy
FROM process_stats
ORDER BY rto_exposure_rank;

-- [QUERY 5: high_risk_segments]
-- High-risk segment combinations (Order Type x Courier x State) ranked by RTO contribution exposure
WITH segment_stats AS (
    SELECT
        l.order_type,
        c.courier_partner,
        loc.state,
        COUNT(*) AS total_lines,
        COUNT(*) FILTER (WHERE l.status_group = 'Delivered') AS delivered_lines,
        COUNT(*) FILTER (WHERE l.status_group = 'RTO') AS rto_lines,
        COUNT(*) FILTER (WHERE l.is_terminal) AS terminal_lines,
        ROUND(SUM(l.order_value) FILTER (WHERE l.status_group = 'RTO'), 2) AS rto_order_value,
        ROUND(SUM(l.production_cost) FILTER (WHERE l.status_group = 'RTO'), 2) AS rto_production_cost,
        ROUND(SUM(l.gross_margin) FILTER (WHERE l.status_group = 'RTO'), 2) AS rto_contribution_exposure
    FROM fact_order_line l
    JOIN dim_courier c ON l.courier_key = c.courier_key
    JOIN dim_location loc ON l.location_key = loc.location_key
    GROUP BY l.order_type, c.courier_partner, loc.state
    HAVING COUNT(*) FILTER (WHERE l.is_terminal) >= 500
)
SELECT
    RANK() OVER (ORDER BY rto_contribution_exposure DESC) AS exposure_rank,
    order_type,
    courier_partner,
    state,
    total_lines,
    terminal_lines,
    rto_lines,
    ROUND(100.0 * rto_lines / NULLIF(terminal_lines, 0), 2) AS terminal_rto_rate_pct,
    rto_order_value,
    rto_production_cost,
    rto_contribution_exposure
FROM segment_stats
ORDER BY exposure_rank
LIMIT 20;
