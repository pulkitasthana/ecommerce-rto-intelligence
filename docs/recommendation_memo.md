# Executive Recommendation Memo

**To:** Head of National E-commerce Operations & Fulfilment  
**From:** Data Analytics & Fulfilment Intelligence  
**Date:** December 8, 2026  
**Subject:** 2025 RTO Exposure Diagnosis, Rejection of Blanket COD Bans & Pre-Dispatch ML, and Recommended Consolidation Pilot  

---

## 1. Executive Decision Summary

Across **636,120 unique orders** (`1,000,000` line items, **₹104.17 Cr** gross order value) in the 2025 Oowia India dataset, the **order-level Terminal RTO Rate is 27.95%** (`65,229` RTO vs. `168,183` Delivered, excluding `402,708` Unresolved orders), while the **line-level Terminal RTO Rate is 17.30%** (`69,346` RTO vs. `331,471` Delivered lines).

**Primary Strategic Recommendations:**
1. **Do NOT implement a blanket COD restriction or fee:** COD Terminal RTO (**27.71%**) is marginally *lower* than Prepaid (**28.02%**). Restricting COD would jeopardize **24.89%** of order volume (`158,353` orders) without reducing return rates.
2. **Do NOT deploy pre-dispatch ML RTO scoring:** Chronological validation (`Oct–Dec 2025` out-of-time test) proves that once a structural `line_count` rollup effect is controlled for, pre-dispatch order attributes carry **zero predictive lift** (`PR-AUC = 0.1752` vs. `0.1755` base rate; `ROC-AUC = 0.4978`).
3. **Launch a 60-day Multi-Line Shipment Consolidation & High-Exposure Lane SLA Pilot:** Focus operational effort on the **113,669 orders currently split across multiple couriers**, courier SLA enforcement in top-exposure corridors (`BlueDart Air` / `Delhivery Surface` in `Maharashtra`, `Tamil Nadu`, `Rajasthan`, `Karnataka`), and closing the `63.31%` unresolved tracking blind spot.

---

## 2. Diagnostic Evidence

### A. Payment Mode Parity Rejects COD-Focused Interventions
| Payment Mode | Total Orders | Delivered | RTO | Unresolved | Terminal RTO Rate |
| --- | ---: | ---: | ---: | ---: | ---: |
| **Prepaid** | 477,767 (75.11%) | 126,096 | 49,096 | 302,575 | **28.02%** |
| **COD** | 158,353 (24.89%) | 42,087 | 16,133 | 100,133 | **27.71%** |

RTO behaviour is virtually invariant across payment modes, seasons (`27.45%–28.58%` monthly range), product categories (`17.05%–17.83%` line RTO), and print processes (`16.92%–17.68%` line RTO).

### B. Multi-Line Split Shipments Amplify Order-Level Failure
- `159,397` orders (`25.06%`) contain `2–15` line items, and **`113,669` orders are split across multiple couriers** (`151,246` across multiple AWBs).
- Because each shipment line faces an independent ~`17.30%` terminal RTO probability, multi-line orders compound the probability of at least one failed leg: terminal RTO rises from **17.26%** (`1`-line orders) to **54.96%** (`2`-line), **83.90%** (`3`-line), **94.98%** (`4`-line), and **99.55%** (`5+`-line orders).

### C. Why Pre-Dispatch ML Was Rejected
- On all terminal orders (`n = 58,879` Oct–Dec test), Logistic Regression (`PR-AUC = 0.6619`) and Random Forest (`PR-AUC = 0.6602`) appeared to beat the baseline (`0.2833`), but feature importances showed `line_count` alone drove the gain (`LR |coef| = 2.6802` vs. `<= 0.1115` for all courier, state, and payment features).
- That lift is an artifact of evaluating terminal status at order grain (`any line RTO` vs. `all lines Delivered`). On single-line orders (`n = 48,035` test), Logistic Regression scored **PR-AUC = 0.1752** (`lift = -0.0003`, **ROC-AUC = 0.4978**), confirming pre-dispatch ML cannot profitably screen orders.

### D. Concentrated Financial Exposure by Courier, State & Product
- **Couriers (`>= 1,000` terminal lines):** `BlueDart Air` carries `60.14%` of terminal volume (`240,586` lines, `17.29%` RTO, **₹1.98 Cr** line contribution exposure). `Delhivery Air` posts the highest rate (**17.81%**), while `IndiaPost` (**15.51%**) and `XpressBees` (**15.63%**) are lowest among qualifying carriers.
- **Geographies:** `Maharashtra` (`₹98.87L` order exposure, `28.14%` RTO; `Mumbai` `28.99%`), `Tamil Nadu` (`₹75.91L`, `27.23%`), `Rajasthan` (`₹59.78L`, `28.21%`; `Jaipur` `29.14%`), and `Karnataka` (`₹58.66L`, `28.03%`) account for **35.82%** of all RTO orders.
- **Categories & Processes:** `KID` (`₹62.56L`), `HOO` (`₹50.55L`), `SWE` (`₹42.61L`), and `DTG LIGHT` (`₹104.16L`) / `DTG DARK` (`₹81.29L`) concentrate the largest print-on-demand dollar exposure.

---

## 3. Scenario-Based RTO Economic Exposure Formula

Because forward/reverse courier tariffs, COD fees, and POD salvage recovery are not recorded in the raw dataset, total economic loss from RTO lines ($N_{\text{RTO}} = 69,346$ lines) is modeled transparently using observed accounting figures plus two explicit operational parameters:

$$\text{Economic RTO Loss} = \text{Lost Contribution Proxy} + (1 - r_{\text{salvage}})\cdot \text{Sunk Production Cost} + N_{\text{RTO}}\cdot c_{\text{2way}}$$

Using observed **line-level** RTO totals (`Lost Contribution Proxy = ₹3.30 Cr`, `Sunk Production Cost = ₹3.92 Cr`, $N_{\text{RTO}} = 69,346$ lines):

| Scenario (Illustrative Assumptions) | Salvage Recovery ($r_{\text{salvage}}$) | Two-Way Freight ($c_{\text{2way}}$ / RTO line) | Lost Margin + Sunk POD Cost | Two-Way Logistics Burn | **Total Annual RTO Economic Loss** |
| --- | ---: | ---: | ---: | ---: | ---: |
| **Conservative (Low Freight / 10% Salvage)** | 10% | ₹120 | ₹6.83 Cr | ₹0.83 Cr | **₹7.66 Cr** |
| **Base POD Case (0% Custom Salvage)** | 0% | ₹160 | ₹7.23 Cr | ₹1.11 Cr | **₹8.34 Cr** |
| **Stress Case (0% Salvage / High Reverse Air)** | 0% | ₹220 | ₹7.23 Cr | ₹1.53 Cr | **₹8.75 Cr** |

*Note: At order grain (`65,229` orders flagged RTO, including mixed orders with some delivered lines), gross order value at risk reaches `₹18.05 Cr` (`₹8.26 Cr` margin + `₹9.79 Cr` production cost). Line-level values above avoid double-counting delivered items inside mixed orders.*

Under the Base POD Case (`₹8.34 Cr`), **each 1 percentage-point reduction in line-level Terminal RTO Rate** (from `17.30%` to `16.30%`, eliminating ~`4,008` RTO lines) recovers approximately **₹48.2 Lakhs annually** in preserved contribution, avoided print waste, and two-way freight.

---

## 4. Honest Assumptions & Limitations
1. **Static Snapshot & Unresolved Backlog:** `63.31%` of orders (`402,708`) are `Unresolved` (`In Production`, `Ready For Despatch`, `Despatched`, `In Transition`, `Reached Location`). Terminal RTO assumes unresolved cohorts experience similar failure rates once closed.
2. **Synthetic Benchmark Dataset:** While structurally realistic, uniform RTO rates across payment modes, months, and SKUs indicate synthetic generation; operational pilots must validate findings on live ERP/WMS feeds.
3. **Missing Cost Ledger & NDR Telemetry:** Actual courier rate cards, NDR attempt counts, and cancellation reason codes are absent and must be instrumented before scaling courier reallocation.

---

## 5. Recommended Controlled Pilot (Next 60 Days)
1. **Multi-Line Order Consolidation (Hub-and-Hold Test):** For multi-SKU orders (`113,669` currently split across couriers), test holding complete orders up to a `24`-hour print-batch SLA to ship under a single AWB/courier in `Maharashtra` and `Tamil Nadu` (measuring impact on customer-level split delivery and partial-order RTO).
2. **High-Exposure Lane & NDR Intervention:** Audit `Delhivery Air` (`17.81%` RTO) and `Prepaid × Delhivery Surface × Maharashtra` (`18.48%` RTO) alongside `BlueDart Air` in `Maharashtra`/`Tamil Nadu` (`₹31.70L` combined line exposure); test automated WhatsApp/IVR address confirmation on `Reached Location` / NDR exceptions rather than pre-dispatch blocking.
3. **Telemetry & Financial Instrumentation:** Log exact forward/reverse AWB freight charges, NDR reason codes, and final disposition updates for the `In Production` / `In Transition` pipeline before committing to carrier mix shifts.
