# Metric Definitions, Denominators & Analytical Caveats

All headline figures below are reconciled between DuckDB SQL (`data/processed/oowia_analytics.duckdb`) and Pandas/Parquet (`data/processed/*.parquet`).

---

## 1. Status Lifecycle Mapping

| Raw `DELIVERY STATUS` | `status_group` | `is_terminal` | Line Count | % of Lines |
| --- | --- | --- | ---: | ---: |
| `Delivered` | `Delivered` | `TRUE` | 331,471 | 33.15% |
| `RTO` | `RTO` | `TRUE` | 29,811 | 2.98% |
| `RTO In Transit` | `RTO` | `TRUE` | 19,878 | 1.99% |
| `RTO Delivered` | `RTO` | `TRUE` | 19,657 | 1.97% |
| `In Production` | `Unresolved` | `FALSE` | 220,239 | 22.02% |
| `Despatched` | `Unresolved` | `FALSE` | 119,214 | 11.92% |
| `In Transition` | `Unresolved` | `FALSE` | 100,583 | 10.06% |
| `Reached Location` | `Unresolved` | `FALSE` | 79,585 | 7.96% |
| `Ready For Despatch` | `Unresolved` | `FALSE` | 79,562 | 7.96% |

### Order-Grain Rollup Rule (`fact_order`)
Because `159,397` of the `636,120` unique `order_number`s contain multiple line items (`2–15` lines) with independent line statuses:
1. **`RTO`** if `rto_line_count > 0` (any line in the order has `status_group = 'RTO'`).
2. **`Delivered`** if `delivered_line_count = line_count` (all lines in the order have `status_group = 'Delivered'`).
3. **`Unresolved`** otherwise (orders still in production/transit with zero RTO lines).

---

## 2. Core Operational & Financial Metrics

### 1. Unique Orders
- **Definition:** `COUNT(DISTINCT order_number)` = `COUNT(*)` in `fact_order`.
- **Observed 2025 Value:** **636,120** (`168,183` Delivered, `65,229` RTO, `402,708` Unresolved).

### 2. Terminal RTO Rate (Order Grain)
- **Formula:**
  $$\text{Terminal RTO Rate} = \frac{\text{RTO Orders}}{\text{Delivered Orders} + \text{RTO Orders}}$$
- **Denominator:** Terminal orders only (`233,412` orders; excludes `402,708` `Unresolved` orders).
- **Observed 2025 Value:** $\frac{65,229}{168,183 + 65,229} = \mathbf{27.9459\%}$ (`Prepaid`: **28.02%**, `COD`: **27.71%**).
- **Caveat (Why `Unresolved` is Excluded):** `63.31%` of orders (`59.92%` of lines) remain in production or forward transit in this static snapshot. Including them in the denominator (`65,229 / 636,120 = 10.25%`) would severely understate realized return risk.

### 3. Line Terminal RTO Rate (Line Grain)
- **Formula:**
  $$\text{Line Terminal RTO Rate} = \frac{\text{RTO Lines}}{\text{Delivered Lines} + \text{RTO Lines}}$$
- **Observed 2025 Value:** $\frac{69,346}{331,471 + 69,346} = \mathbf{17.3012\%}$.
- **Grain Caveat:** Order-level Terminal RTO Rate (`27.95%`) is **10.64 pp higher** than line-level (`17.30%`) because multi-line orders (`113,669` split across multiple couriers) amplify order-level RTO under the `any-RTO` / `all-Delivered` classification rule (`1`-line terminal orders = `17.26%` RTO; `2`-line = `54.96%`; `3`-line = `83.90%`; `4`-line = `94.98%`; `5+`-line = `99.55%`). Courier, product category, and process-type comparisons **must** use line grain because `113,669` orders span multiple couriers and `143,282` span multiple process types.

### 4. Pre-Logistics Contribution Proxy (`gross_margin`)
- **Formula:**
  $$\text{Pre-Logistics Contribution Proxy} = \sum (\text{order\_value} - \text{production\_cost})$$
- **Observed 2025 Value:** **₹476,906,472.30** (`₹1,041,714,387.55` order value minus `₹564,807,915.25` production cost Inc. GST). Identical across `fact_order` and `fact_order_line`.
- **Caveat:** Forward shipping fees, reverse RTO freight, payment-gateway/COD handling fees, and GST input-credit adjustments are **not present** in the Oowia dataset. Therefore, `gross_margin` represents a *pre-logistics* contribution proxy rather than true net profit.

### 5. Contribution Exposure at RTO & Sunk Production Cost at RTO
- **Order-Grain RTO Exposure:**
  - `RTO Order Value`: **₹180,501,870.57**
  - `Sunk Production Cost at RTO` (`production_cost` on `RTO` orders): **₹97,919,965.42**
  - `Contribution Exposure at RTO` (`gross_margin` on `RTO` orders): **₹82,581,905.15**
- **Line-Grain RTO Exposure (exact RTO lines only, excluding Delivered/Unresolved lines inside mixed orders):**
  - `Line RTO Order Value`: **₹72,253,805.79**
  - `Line Sunk Production Cost at RTO`: **₹39,217,992.83**
  - `Line Contribution Exposure at RTO`: **₹33,035,812.96**
- **Caveat:** In Print-on-Demand (POD), custom-printed garments/merchandise have minimal or zero secondary resale value, making sunk `production_cost` on RTO lines (`₹3.92 Cr` line-grain / `₹9.79 Cr` order-grain) a direct cash loss alongside unrecorded two-way logistics charges.

### 6. Minimum Volume Thresholds
- **Courier Performance:** Requires `>= 1,000` terminal lines (excludes `Shadowfax` at `805` terminal lines / `15.28%` RTO to avoid small-sample noise).
- **Geography (States & Cities):** Requires `>= 1,000` terminal orders.
- **Multi-way Risk Segments (`Order Type × Courier × State`):** Requires `>= 500` terminal lines.
