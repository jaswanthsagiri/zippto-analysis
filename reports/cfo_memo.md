# MEMORANDUM — Zippto Night Owl: Post-Launch Review & Decision

**To:** Chief Financial Officer  
**From:** Principal Data Analyst & Analytics Engineering  
**Date:** 26 December 2026 (Data: 16 weeks ending 22 Nov 2026; 8 post-launch weeks)  
**Subject:** **Decision: TARGET — End Night Free Delivery Immediately & Consolidate Low-Density Stores**

---

## Executive Decision: **TARGET (Do Not Scale Unchanged; Do Not Sunset Core)**

Sunset the **free-delivery night subsidy immediately** (restore the ₹25 night delivery fee), **keep all 4 night-enabled stores open in Bengaluru and Mumbai**, and **pilot consolidating Gurugram and Hyderabad from 4 to 2 night-enabled dark stores** (16 → 12 total). Taken together, this flips Night Owl from a **₹-631.5k loss** over 8 weeks (₹-4.10M/yr run-rate) to a projected **+₹147.2k profit** (≈ **+₹0.96M/yr**), a **+₹5.06M/yr contribution-margin swing**.

## 3 Data-Backed Findings

1. **Night Owl is margin-negative overall (₹-21.52/order vs. Day +₹97.17/order), driven by fixed store costs + low density — not broken variable economics.**  
   Across 29,343 cleaned night orders (16.89% of post-launch volume; 896 store-nights × ₹2,300 = ₹2.06M fixed cost; 0 zero-order store-nights), night AOV is 17.4% lower than Day (₹475.08 vs. ₹575.30) and rider cost is 66.6% higher (₹58.00 vs. ₹34.81). Still, variable CM *before* dark-store cost is **+₹61.99/order at the ₹25 fee** (break-even: **37.1 orders/store-night**), making **Bengaluru** (`42.6` control-rate orders/night) profitable immediately and **Mumbai** (`36.7`) nearly break-even — while **Hyderabad** (`₹-52.14/order`, 22.6 orders/night) and **Gurugram** (`₹-50.65/order`, 23.4 orders/night) absorb 84% of total losses (₹529.3k of ₹631.5k).

2. **The free-delivery experiment failed on both ROI and persistence.**  
   SRM passed (21,098 vs. 20,902; `p = 0.339`) and pre-period covariates are balanced (orders `p = 0.826`, GMV `p = 0.534`, city `p = 0.492`). Although headline 8-week lift was **+14.85% night orders/user** (`0.7467` vs. `0.6501`, `p = 1.66e-10`), **lift decayed sharply at -4.26 pp/week (`p = 0.0022`, R² = 0.81)**: from **+36.6%** in Week 1 down to **+7.5%** in Week 7 (`p = 0.062`) and **-0.03%** in Week 8 (`p = 0.994`). Combined W7–W8 lift (`+3.67%`, `p = 0.229`) is indistinguishable from zero. Meanwhile, waiving ₹25 cut variable CM by **-₹24.73/order (-39.9%)** and **-₹12.48/user (-31.0%, `p = 5.5e-48`)**, pushing break-even from **37.1 to 61.7 orders/store-night**, with no AOV lift (`+₹0.99`, `p = 0.707`) and no significant day-order spillover (`+0.033`, `p = 0.275`; DiD `p = 0.125`).

3. **Demand is sticky enough to retain — and 4-week volume is stable.**  
   Night repeat rate is **85.72%** (7,687 of 8,968 night buyers placed ≥2 orders), on-time rate beats Day (**80.31%** vs. 66.58% on a 15-min vs. 10-min SLA), and **00:00–02:00 IST drives 71.8%** of night volume (03:00–04:00 is only 10.1%). Damped Holt-Winters forecast (backtest MAPE **3.12%**) projects steady **~3,536–3,544 orders/week** (95% PI: 3,111–3,961) — meaning profitability must come from **pricing + store footprint**, not waiting for organic growth.

## 8-Week & Annualized Scenario Summary (Cleaned Data; Cost-Sheet Formula)

| Strategic Option | Active Night Stores | Pricing | 8-Week Night CM | Annualized Run-Rate |
| :--- | :---: | :---: | :---: | :---: |
| Status Quo (50/50 Experiment) | 16 | ₹0 / ₹25 | **₹-631,513** | **₹-4.10M** |
| End Free Delivery Only | 16 | ₹25 fee | ₹-368,029 | ₹-2.39M |
| **TARGET (Recommended)** | **12** (Ben 4, Mum 4, Hyd 2, Gur 2) | **₹25 fee** | **+₹147,171** | **+₹0.96M** |
| Exit Hyd & Gur Completely | 8 (Ben 4, Mum 4) | ₹25 fee | +₹69,344 | +₹0.45M |

*Refund sensitivity:* Reversing 22% goods margin on refunds (2.72% night refund rate vs. 1.81% day) lowers Night CM by ₹2.84/order (from ₹-21.52 to ₹-24.36) — **does not change the ranking or decision**.

## Top 3 Risks & Operational Guardrails

| Risk | Guardrail / Trigger Before Full Rollout |
| :--- | :--- |
| **Catchment loss on Hyd/Gur consolidation** (counterfactual assumes 100% order transfer to 2 remaining hubs) | Pilot 4→2 consolidation for **4 weeks**; require **≥85% order retention** and **on-time SLA ≥75%** (down from 80.3% buffer). If retention <75%, exit city night hours instead. |
| **Price elasticity surprise when ending ₹0 fee** (customers conditioned by 8-week promo) | Monitor weekly control-adjusted churn for 4 weeks; **auto-pause** only if total night orders fall **>15% below control baseline** (2,650 orders/wk). Never reinstate blanket ₹0 fee — test **MOV ≥₹599** or **₹15 fee** only. |
| **Elevated night refund rate (2.72% vs. 1.81% Day) & 03:00–04:00 tail** | Audit top-refund SKUs and stores (SHYD02/SHYD00/SGUR00); pilot trimming 03:00–04:00 IST (10.1% of volume) in low-density hubs if SLA or margin slips below **₹0/order**. |

---
*All metrics computed reproducibly from raw v1.1 data via DuckDB (`sql/`, `src/pipeline.py`, `outputs/answers_table.md`). Full unit economics and statistical tests available in the Streamlit dashboard (`app.py`).*

