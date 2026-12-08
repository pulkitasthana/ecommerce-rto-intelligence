# Data Dictionary — Oowia 2025 Fulfilment & RTO Star Schema

Database: `data/processed/oowia_analytics.duckdb`  
Parquet & Power BI CSV exports: `data/processed/*.parquet` and `data/processed/powerbi_export/*.csv`

## 1. PII Exclusion & Privacy Governance
Before any Silver or Gold table is materialized, [src/transformations.py](../src/transformations.py) drops the three synthetic PII columns present in the raw CSV:
- `CUSTOMER NAME`
- `CUSTOMER MOBILE`
- `CUSTOMER ADDRESS`

Automated checks in [tests/test_validation.py](../tests/test_validation.py) verify that none of these columns (or their `snake_case` equivalents) exist in any DuckDB table or Parquet file. Non-PII operational identifiers (`ORDER NUMBER`, `INVOICE NUMBER`, `AWB #`, `PIN`, `SIZE`) are preserved strictly as `VARCHAR`.

---

## 2. Table Grains & Row Counts

| Layer | Table | Grain | Rows | Description |
| --- | --- | --- | ---: | --- |
| Silver | `silver_order_lines` (Parquet) | 1 row per order line item | 1,000,000 | Typed, PII-free line-level dataset with parsed dates and mapped statuses |
| Gold Fact | `fact_order_line` | 1 row per order line item | 1,000,000 | Line-level fact table with dimension keys, print specs, courier, AWB, and financials |
| Gold Fact | `fact_order` | 1 row per unique `order_number` | 636,120 | Order-header fact table aggregating line counts, financials, and terminal status |
| Gold Dim | `dim_date` | 1 row per `order_date` (2025) | 365 | Calendar attributes (`year`, `quarter`, `month`, `year_month`, `is_weekend`, etc.) |
| Gold Dim | `dim_product` | 1 row per `doipe_product_sku` | 14,600 | Intrinsic SKU attributes (`product_category_code`, `design_number`, `gender`, `colour`, `size`) |
| Gold Dim | `dim_location` | 1 row per `pin` | 42 | Indian PIN codes (string) mapped 1:1 to `city` and `state` (`23` states, `37` cities) |
| Gold Dim | `dim_courier` | 1 row per `courier_partner` | 8 | Courier partners and derived `shipping_mode` (`Air`, `Surface`, `Standard`) |
| Gold Dim | `dim_status` | 1 row per `delivery_status` | 9 | Raw delivery statuses mapped to `status_group` and `is_terminal` |

---

## 3. Gold Fact Tables

### `fact_order` (636,120 rows)
| Column | Type | Nullable | Key | Description |
| --- | --- | --- | --- | --- |
| `order_number` | `VARCHAR` | NO | PK | Unique order identifier (`ORD-2025-...`) |
| `date_key` | `INTEGER` | NO | FK | Surrogate date key (`YYYYMMDD`) → `dim_date.date_key` |
| `order_date` | `DATE` | NO | — | Parsed order date (`%d-%m-%Y` source) |
| `location_key` | `BIGINT` | NO | FK | Surrogate location key → `dim_location.location_key` |
| `doipe_crm_code` | `VARCHAR` | NO | — | Customer CRM account code |
| `order_type` | `VARCHAR` | NO | — | Payment mode (`Prepaid`, `COD`) |
| `line_count` | `BIGINT` | NO | — | Number of line items in the order |
| `total_qty` | `BIGINT` | NO | — | Sum of `qty` across all lines in the order |
| `rto_line_count` | `BIGINT` | NO | — | Count of lines with `status_group = 'RTO'` |
| `delivered_line_count` | `BIGINT` | NO | — | Count of lines with `status_group = 'Delivered'` |
| `unresolved_line_count` | `BIGINT` | NO | — | Count of lines with `status_group = 'Unresolved'` |
| `order_status_group` | `VARCHAR` | NO | — | Order-level status (`RTO`, `Delivered`, `Unresolved`) |
| `is_terminal` | `BOOLEAN` | NO | — | `TRUE` if `order_status_group IN ('Delivered', 'RTO')` |
| `order_value` | `DECIMAL(14,2)` | NO | — | Sum of line `order_value` (INR) |
| `production_cost` | `DECIMAL(14,2)` | NO | — | Sum of line `production_cost` (Inc. GST, INR) |
| `gross_margin` | `DECIMAL(14,2)` | NO | — | Pre-logistics contribution proxy (`order_value - production_cost`, INR) |
| `distinct_couriers` | `BIGINT` | NO | — | Distinct courier partners used across lines of the order |
| `distinct_skus` | `BIGINT` | NO | — | Distinct SKUs in the order |

### `fact_order_line` (1,000,000 rows)
| Column | Type | Nullable | Key | Description |
| --- | --- | --- | --- | --- |
| `order_line_id` | `BIGINT` | NO | PK | Sequential line-item surrogate key |
| `order_number` | `VARCHAR` | NO | — | Order identifier (`159,397` multi-line orders share `order_number`) |
| `invoice_number` | `VARCHAR` | NO | — | Line-level invoice identifier (`INV-2025-...`) |
| `date_key` | `INTEGER` | NO | FK | Surrogate date key → `dim_date.date_key` |
| `order_date` | `DATE` | NO | — | Parsed order date |
| `product_key` | `BIGINT` | NO | FK | Surrogate product key → `dim_product.product_key` |
| `location_key` | `BIGINT` | NO | FK | Surrogate location key → `dim_location.location_key` |
| `courier_key` | `BIGINT` | NO | FK | Surrogate courier key → `dim_courier.courier_key` |
| `status_key` | `BIGINT` | NO | FK | Surrogate status key → `dim_status.status_key` |
| `doipe_crm_code` | `VARCHAR` | NO | — | Customer CRM account code |
| `order_type` | `VARCHAR` | NO | — | Payment mode (`Prepaid`, `COD`) |
| `process_type` | `VARCHAR` | NO | — | Line-level print/finishing process (e.g., `DTG LIGHT`, `Embroidery`) |
| `width` | `DECIMAL(10,2)` | YES | — | Print artwork width |
| `height` | `DECIMAL(10,2)` | YES | — | Print artwork height |
| `qty` | `BIGINT` | NO | — | Line quantity |
| `order_value` | `DECIMAL(12,2)` | NO | — | Line order value (INR) |
| `production_cost` | `DECIMAL(12,2)` | NO | — | Line production cost Inc. GST (INR) |
| `gross_margin` | `DECIMAL(12,2)` | NO | — | Line pre-logistics contribution proxy (`order_value - production_cost`, INR) |
| `awb_number` | `VARCHAR` | NO | — | Airway bill / tracking number (`299,801` empty strings for unshipped/in-production lines) |
| `has_neck_label` | `BOOLEAN` | NO | — | Custom neck label flag (`NECK LABEL = 'Yes'`) |
| `neck_label_design` | `VARCHAR` | NO | — | Neck label design code |
| `has_hang_tag` | `BOOLEAN` | NO | — | Custom hang tag flag (`HANG TAG = 'Yes'`) |
| `hang_tag_design` | `VARCHAR` | NO | — | Hang tag design code |
| `packaging` | `VARCHAR` | NO | — | Packaging type (`Regular`, `Box Packaging`, `Tube Packaging`, `Compressed Packaging`) |
| `packaging_design` | `VARCHAR` | NO | — | Packaging design code |
| `status_group` | `VARCHAR` | NO | — | Denormalized status group (`Delivered`, `RTO`, `Unresolved`) |
| `is_terminal` | `BOOLEAN` | NO | — | Denormalized terminal flag |
| `last_track_info` | `VARCHAR` | NO | — | Post-dispatch courier tracking message (excluded from pre-dispatch ML) |
| `last_location` | `VARCHAR` | NO | — | Post-dispatch last tracking location (excluded from pre-dispatch ML) |
| `remark` | `VARCHAR` | NO | — | Operational remark text |
| `description` | `VARCHAR` | NO | — | Line item description |
| `mockup_url` | `VARCHAR` | NO | — | Synthetic product mockup URL |

---

## 4. Gold Dimension Tables

### `dim_date` (365 rows)
| Column | Type | Nullable | Key | Description |
| --- | --- | --- | --- | --- |
| `date_key` | `INTEGER` | NO | PK | Integer `YYYYMMDD` |
| `order_date` | `DATE` | NO | UNI | Calendar date (`2025-01-01` to `2025-12-31`) |
| `year` | `INTEGER` | NO | — | Calendar year (`2025`) |
| `quarter` | `INTEGER` | NO | — | Quarter (`1`–`4`) |
| `month` | `INTEGER` | NO | — | Month number (`1`–`12`) |
| `month_name` | `VARCHAR` | NO | — | Full month name (`January`–`December`) |
| `month_short` | `VARCHAR` | NO | — | 3-letter month (`Jan`–`Dec`) |
| `year_month` | `VARCHAR` | NO | — | `YYYY-MM` (`2025-01`–`2025-12`) |
| `day_of_month` | `INTEGER` | NO | — | Day of month (`1`–`31`) |
| `day_of_week` | `INTEGER` | NO | — | ISO day of week (`1` = Monday .. `7` = Sunday) |
| `day_name` | `VARCHAR` | NO | — | Day name |
| `is_weekend` | `BOOLEAN` | NO | — | `TRUE` on Saturday/Sunday |
| `week_of_year` | `INTEGER` | NO | — | ISO week number |

### `dim_product` (14,600 rows)
| Column | Type | Nullable | Key | Description |
| --- | --- | --- | --- | --- |
| `product_key` | `BIGINT` | NO | PK | Surrogate key |
| `doipe_product_sku` | `VARCHAR` | NO | UNI | Natural SKU key (`DOIPE-<CAT>-...`) |
| `product_category_code` | `VARCHAR` | NO | — | 3-letter category parsed from SKU (`KID`, `HOO`, `SWE`, `TSH`, `POL`, `KUR`, `BED`, `POS`, `CUS`, `TOT`, `MUG`) |
| `design_number` | `VARCHAR` | NO | — | Artwork design ID (`DSN-...`) |
| `gender` | `VARCHAR` | NO | — | Target segment (`Kids`, `Male`, `Female`, `Home & Decor`) |
| `colour` | `VARCHAR` | NO | — | Garment/item colour |
| `size` | `VARCHAR` | NO | — | Size preserved as `VARCHAR` (`S`, `M`, `XL`, `4`, `20x20`, `11OZ`, etc.) |

### `dim_location` (42 rows)
| Column | Type | Nullable | Key | Description |
| --- | --- | --- | --- | --- |
| `location_key` | `BIGINT` | NO | PK | Surrogate key |
| `pin` | `VARCHAR` | NO | UNI | 6-digit Indian PIN code kept as `VARCHAR` |
| `city` | `VARCHAR` | NO | — | City name (`37` distinct cities) |
| `state` | `VARCHAR` | NO | — | State/UT name (`23` distinct states) |

### `dim_courier` (8 rows)
| Column | Type | Nullable | Key | Description |
| --- | --- | --- | --- | --- |
| `courier_key` | `BIGINT` | NO | PK | Surrogate key |
| `courier_partner` | `VARCHAR` | NO | UNI | Courier partner name (`BlueDart Air`, `BlueDart Surface`, `Delhivery Surface`, `Delhivery Air`, `IndiaPost`, `XpressBees`, `DTDC`, `Shadowfax`) |
| `shipping_mode` | `VARCHAR` | NO | — | Derived mode (`Air`, `Surface`, `Standard`) |

### `dim_status` (9 rows)
| Column | Type | Nullable | Key | Description |
| --- | --- | --- | --- | --- |
| `status_key` | `BIGINT` | NO | PK | Surrogate key |
| `delivery_status` | `VARCHAR` | NO | UNI | Raw delivery status |
| `status_group` | `VARCHAR` | NO | — | Mapped group (`Delivered`, `RTO`, `Unresolved`) |
| `is_terminal` | `BOOLEAN` | NO | — | `TRUE` for `Delivered` and `RTO`; `FALSE` for `Unresolved` |
