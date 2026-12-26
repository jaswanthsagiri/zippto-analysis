# Walkthrough Defense Prep Sheet — Zippto Night Owl

Quick-reference guide for defending methodology, numbers, and decisions live.

---

## 1. The Toughest Cleaning Call

**Answer:** **Deduplication + Refund Cohort Attribution (paired with UTC→IST normalization).**
- **Two-trap deduplication (Q10 = 3,702):** Running naive `drop_duplicates()` removes only **1,133** rows because **2,569** duplicate `order_id`s appear across `app` (IST) and `legacy_pos` (UTC) or with differing city spellings (`BLR` vs. `Bengaluru`, `Bombay` vs. `Mumbai`). We verified programmatically that after normalizing `city` and shifting `Z` timestamps `+05:30` to IST, **0 out of 3,702** duplicate `order_id`s differ on any column — proving safe deterministic deduplication on `order_id`.
- **Order-of-operations transparency:** Dedup-first removes **3,702** dupes (incl. 17 test dupes) then **900** unique test rows (`C_TEST_QA`). Test-first removes 917 test rows then 3,685 non-test dupes. Both yield the exact same **316,981** delivered orders.
- **Refund cohort attribution (Q9 = 2.72% night vs. 1.81% day):** Every refund row ends in `-R` and is a partial refund (20%–100% of GMV, mean 60.0%). Grouping refunds by *refund timestamp* instead of *parent order timestamp* misclassifies **4,303** refunds across day/night (and pulls **33** pre-launch orders into post-launch), inflating Night refund rate from **2.72% to 3.71%**. We stripped `-R`, linked 100% (10,005/10,005) to parent delivered orders, and reported both figures transparently.
- **Timestamp & window sensitivity:** `102,224` raw rows (30.04%) are UTC (`legacy_pos`). Without `+05:30`, night volume is understated by 5,250 orders (24,093 vs. 29,343). There are `0` delivered orders at exact `04:00:00 IST` (and `0` in hours 04–05), so `[00:00, 04:00)` and `[00:00, 04:00]` are identical.

---

## 2. Exact Margin Formula & Reconciliation

From `cost_sheet.json` and `cost_rider_by_hour.csv`:

$$\text{Net Revenue} = 0.22 \times (\text{GMV} - \text{Discount}) + \text{Delivery Fee}$$

$$\text{CM}_{\text{before store}} = \text{Net Revenue} - \text{Rider Cost}_{\text{hour}} - ₹7.00$$

$$\text{CM}_{\text{night, total}} = \sum_{\text{night orders}} \text{CM}_{\text{before store}} - \left(\underbrace{16 \times 56}_{896\text{ store-nights}} \times ₹2,300\right)$$

- **Rider cost by hour:** `₹58` (00:00–03:59), `₹42` (04:00–05:59 & 22:00–23:59), `₹34` (06:00–21:59).
- **Store-night spine:** Explicit `CROSS JOIN` of all 16 `night_enabled = TRUE` stores × 56 post-launch nights (`2026-09-28` to `2026-11-22`) = **896 store-nights = ₹2,060,800** fixed cost (₹515,200/city). Actual data has **0 zero-order store-nights** (`min = 10, max = 66, avg = 32.75`), so active-only and spine-inclusive match at **₹-21.52/order** (total **₹-631,513.43**) — while guaranteeing zero-order nights are never dropped if volume softens.
- **Exact bridge (Night vs. Day, per delivered order):**
  - **Night:** ₹475.08 GMV → ₹102.13 goods margin + ₹11.58 delivery fee = **₹113.71** net rev − **₹58.00** rider − **₹7.00** pack − **₹70.23** store = **₹-21.52/order**.
  - **Day:** ₹575.30 GMV → ₹123.99 goods margin + ₹15.00 delivery fee = **₹138.99** net rev − **₹34.81** rider − **₹7.00** pack − **₹0.00** store = **₹+97.17/order**.
- **Refund-adjusted sensitivity:** Reversing 22% goods margin on refunded GMV gives Night **₹-24.36/order** (-₹2.84) and Day **₹+94.88/order** (-₹2.29). Decision unchanged.

---

## 3. Three Ways the Experiment Result Could Be Wrong

1. **SUTVA / Store-capacity interference (Spillover & congestion):**  
   Treatment (`free_delivery`) and control users share the **same 16 dark stores and 240 riders**. Because free delivery drove +36.6% lift in W1, extra treatment orders could crowd out or slow control orders — distorting the control baseline (or making control artificially lower/higher). *Evidence check:* On-time rate is virtually identical (`80.36%` vs `80.26%`, `p = 0.82`), suggesting limited congestion, though shared-store capacity still limits clean counterfactual scaling.
2. **Novelty & intertemporal pull-forward vs. true permanent lift (and duration mismatch):**  
   Weekly lift decayed sharply from **+36.6% (W1) to -0.03% (W8)** (`slope = -4.26 pp/wk, p = 0.0022`). An 8-week snapshot mixes temporary promo curiosity with steady-state behavior. Conversely, if **ending** free delivery causes asymmetric backlash/churn below the original control baseline (loss aversion / price anchoring), our 100% control-pricing counterfactual (`+₹147.2k/8w` with consolidation) would be overly optimistic.
3. **Chance covariate imbalance + unmeasured household/multi-account leakage (and day GMV spillover):**  
   Although SRM passed (`p = 0.339`), pre-period orders (`p = 0.826`), GMV (`p = 0.534`), and city (`p = 0.492`) balanced, **signup tenure** differed slightly (`+2.95 days`, `p = 0.0088`). Checking outcome correlation (`r = -0.0077, p = 0.116`) mitigates concern, and CUPED/stratification confirm the headline estimate. Still, **unobserved covariates** (device sharing, multi-account households switching to the free-delivery account, or seasonality during Oct–Nov festive weeks) could shift treatment attribution. Note also that CUPED Day GMV/user showed a marginal `+₹33.89` (`p = 0.020`) — worth monitoring if it represents real cross-daypart retention (though it is far below the margin loss at night? Wait: let's verify! Day CM/user difference was `+₹5.01, p = 0.106` vs Night CM/user `-₹12.48, p = 5.5e-48` — still net negative even if taken at face value!).

---

## 4. Quick Numbers Cheat Sheet
- **Q1** Delivered orders (16w): `316,981` | **Q3** Night share: `16.89%` (`29,343 / 173,726`)
- **Q2** Net GMV rank (since launch): `#1 Bengaluru ₹32.12M`, `#2 Mumbai ₹29.16M`, `#3 Gurugram ₹17.02M`, `#4 Hyderabad ₹16.82M`
- **Q4** AOV: Night `₹475.08` vs Day `₹575.30` | **Q5** On-time: Night `80.31%` vs Day `66.58%`
- **Q6** CM/order: Night `₹-21.52` vs Day `₹+97.17` | **Q7** Worst city: `Hyderabad ₹-52.14/order`
- **Q8** Night repeat rate: `85.72%` (`7,687 / 8,968`) | **Q9** Refund rate: Night `2.72%` vs Day `1.81%`
- **Q10** Dupes removed: `3,702` | **Q11** Raw UTC rows: `102,224`
- **Q12** Exp lift: `0.7467 vs 0.6501` (`+14.85%`, `p = 1.66e-10`), W8 lift `-0.03%` (`p = 0.994`), CM/user `-₹12.48` (`-30.96%`).
- **Profitable store today:** `SBEN01` (Bengaluru, 46.2 orders/night, `+₹0.25/order`, `+₹636.62`).
- **Forecast (Damped Holt-Winters, MAPE 3.12%):** `~3,536–3,544` night orders/week over next 4 weeks.

