-- =============================================================================
-- Oowia 2025 India Order Analytics - Gold Star Schema DDL (DuckDB)
-- =============================================================================
-- Drops tables in reverse dependency order so the DDL is idempotent.
-- Grain:
--   * fact_order_line : 1 row per order line item (1,000,000 rows)
--   * fact_order      : 1 row per unique ORDER NUMBER (636,120 rows)
--   * dim_date        : 1 row per calendar order_date in 2025
--   * dim_product     : 1 row per unique DOIPE PRODUCT SKU
--   * dim_location    : 1 row per unique PIN (1:1 with CITY, STATE)
--   * dim_courier     : 1 row per unique COURIER PARTNER
--   * dim_status      : 1 row per unique DELIVERY STATUS
-- =============================================================================

DROP TABLE IF EXISTS fact_order_line;
DROP TABLE IF EXISTS fact_order;
DROP TABLE IF EXISTS dim_status;
DROP TABLE IF EXISTS dim_courier;
DROP TABLE IF EXISTS dim_location;
DROP TABLE IF EXISTS dim_product;
DROP TABLE IF EXISTS dim_date;

-- -----------------------------------------------------------------------------
-- Dimension: Date
-- -----------------------------------------------------------------------------
CREATE TABLE dim_date (
    date_key      INTEGER PRIMARY KEY,
    order_date    DATE NOT NULL UNIQUE,
    year          INTEGER NOT NULL,
    quarter       INTEGER NOT NULL,
    month         INTEGER NOT NULL,
    month_name    VARCHAR NOT NULL,
    month_short   VARCHAR NOT NULL,
    year_month    VARCHAR NOT NULL,
    day_of_month  INTEGER NOT NULL,
    day_of_week   INTEGER NOT NULL,
    day_name      VARCHAR NOT NULL,
    is_weekend    BOOLEAN NOT NULL,
    week_of_year  INTEGER NOT NULL
);

-- -----------------------------------------------------------------------------
-- Dimension: Product (SKU-level intrinsic attributes; print customization
-- attributes such as process_type, width, height live on fact_order_line)
-- -----------------------------------------------------------------------------
CREATE TABLE dim_product (
    product_key           BIGINT PRIMARY KEY,
    doipe_product_sku     VARCHAR NOT NULL UNIQUE,
    product_category_code VARCHAR NOT NULL,
    design_number         VARCHAR NOT NULL,
    gender                VARCHAR NOT NULL,
    colour                VARCHAR NOT NULL,
    size                  VARCHAR NOT NULL
);

-- -----------------------------------------------------------------------------
-- Dimension: Location (PIN kept as VARCHAR to preserve leading zeros/format)
-- -----------------------------------------------------------------------------
CREATE TABLE dim_location (
    location_key BIGINT PRIMARY KEY,
    pin          VARCHAR NOT NULL UNIQUE,
    city         VARCHAR NOT NULL,
    state        VARCHAR NOT NULL
);

-- -----------------------------------------------------------------------------
-- Dimension: Courier
-- -----------------------------------------------------------------------------
CREATE TABLE dim_courier (
    courier_key     BIGINT PRIMARY KEY,
    courier_partner VARCHAR NOT NULL UNIQUE,
    shipping_mode   VARCHAR NOT NULL
);

-- -----------------------------------------------------------------------------
-- Dimension: Delivery Status
-- -----------------------------------------------------------------------------
CREATE TABLE dim_status (
    status_key      BIGINT PRIMARY KEY,
    delivery_status VARCHAR NOT NULL UNIQUE,
    status_group    VARCHAR NOT NULL,
    is_terminal     BOOLEAN NOT NULL
);

-- -----------------------------------------------------------------------------
-- Fact: Order Line (line-item grain)
-- -----------------------------------------------------------------------------
CREATE TABLE fact_order_line (
    order_line_id     BIGINT PRIMARY KEY,
    order_number      VARCHAR NOT NULL,
    invoice_number    VARCHAR NOT NULL,
    date_key          INTEGER NOT NULL REFERENCES dim_date(date_key),
    order_date        DATE NOT NULL,
    product_key       BIGINT NOT NULL REFERENCES dim_product(product_key),
    location_key      BIGINT NOT NULL REFERENCES dim_location(location_key),
    courier_key       BIGINT NOT NULL REFERENCES dim_courier(courier_key),
    status_key        BIGINT NOT NULL REFERENCES dim_status(status_key),
    doipe_crm_code    VARCHAR NOT NULL,
    order_type        VARCHAR NOT NULL,
    process_type      VARCHAR NOT NULL,
    width             DECIMAL(10, 2),
    height            DECIMAL(10, 2),
    qty               BIGINT NOT NULL,
    order_value       DECIMAL(12, 2) NOT NULL,
    production_cost   DECIMAL(12, 2) NOT NULL,
    gross_margin      DECIMAL(12, 2) NOT NULL,
    awb_number        VARCHAR NOT NULL,
    has_neck_label    BOOLEAN NOT NULL,
    neck_label_design VARCHAR NOT NULL,
    has_hang_tag      BOOLEAN NOT NULL,
    hang_tag_design   VARCHAR NOT NULL,
    packaging         VARCHAR NOT NULL,
    packaging_design  VARCHAR NOT NULL,
    status_group      VARCHAR NOT NULL,
    is_terminal       BOOLEAN NOT NULL,
    last_track_info   VARCHAR NOT NULL,
    last_location     VARCHAR NOT NULL,
    remark            VARCHAR NOT NULL,
    description       VARCHAR NOT NULL,
    mockup_url        VARCHAR NOT NULL
);

-- -----------------------------------------------------------------------------
-- Fact: Order (order header grain; 1 row per unique ORDER NUMBER)
-- -----------------------------------------------------------------------------
CREATE TABLE fact_order (
    order_number          VARCHAR PRIMARY KEY,
    date_key              INTEGER NOT NULL REFERENCES dim_date(date_key),
    order_date            DATE NOT NULL,
    location_key          BIGINT NOT NULL REFERENCES dim_location(location_key),
    doipe_crm_code        VARCHAR NOT NULL,
    order_type            VARCHAR NOT NULL,
    line_count            BIGINT NOT NULL,
    total_qty             BIGINT NOT NULL,
    rto_line_count        BIGINT NOT NULL,
    delivered_line_count  BIGINT NOT NULL,
    unresolved_line_count BIGINT NOT NULL,
    order_status_group    VARCHAR NOT NULL,
    is_terminal           BOOLEAN NOT NULL,
    order_value           DECIMAL(14, 2) NOT NULL,
    production_cost       DECIMAL(14, 2) NOT NULL,
    gross_margin          DECIMAL(14, 2) NOT NULL,
    distinct_couriers     BIGINT NOT NULL,
    distinct_skus         BIGINT NOT NULL
);
