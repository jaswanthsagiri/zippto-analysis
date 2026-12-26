# M7 — AI Collaboration & Critical Judgment Log

This log documents where AI accelerated engineering and analysis, how every quantitative claim was independently verified against DuckDB SQL, and **concrete failure modes caught through human/analytical skepticism**.

## 1. Where AI Accelerated Work
- **Scaffolding & boilerplate:** Rapidly generated the DuckDB staging SQL, modular Python pipeline (`src/pipeline.py`), star-schema Parquet exports, statistical test wrappers (Welch's t-test, CUPED, OLS decay, Holt-Winters backtest), and Streamlit dashboard UI.
- **Exhaustive anomaly scanning:** Generated `src/profile_raw.py` to test city spellings, timestamp formats, orphan foreign keys, duplicate keys, promo compliance, and boundary inclusivity in a single pass rather than piecemeal ad-hoc checks.
- **Documentation & narrative framing:** Structured the 1-page CFO memo, walkthrough defense sheet, and reproducible answers table so every recommendation traces directly back to a numbered query.

## 2. How Outputs Were Verified (Zero Trust Without Proofs)
- **Exact row-count conservation:** Every cleaning step in `src/pipeline.py` asserts exact equality (`340,249` raw → `-3,702` duplicates → `-900` test → `-10,005` refunds → `-8,661` cancelled = `316,981` delivered).
- **Cross-system & FK validation:** Verified 0 city mismatches across `orders`, `stores`, `customers`, and `riders` after canonicalization; 0 orphan FKs after removing `C_TEST_QA`; 0 differing field values among duplicate `order_id`s after normalizing city and UTC→IST.
- **Dual-method statistical cross-checks:** Verified Q12's ITT estimate three ways — Welch's t-test (`+0.09658, p=1.66e-10`), city-stratified estimator (`+0.09649, p=1.72e-10`), CUPED (`+0.09660, p=1.64e-10`), and 2,000-rep bootstrap 95% CI (`[0.0678, 0.1272]`, lift `[10.23%, 20.03%]`).
- **Counterfactual sanity checks:** Verified exact rupee reconciliation between order-level unit economics and the 896-row `store_night_economics` spine (`min=10, max=66, avg=32.75` orders/store-night).

## 3. Concrete Places Naive / AI-Generated Logic Gets It Wrong (Caught & Fixed)

| # | Concrete Failure Mode | Wrong Output (Naive / Initial Draft) | Root Cause | Verified Fix & Impact |
| :-: | :--- | :--- | :--- | :--- |
| **1** | **Deduplicating with `df.drop_duplicates()` (exact row match)** | Removed only **1,133** rows, leaving **2,569 duplicate orders** in the dataset (inflating revenue, order counts, and Q10 error by -69%). | Duplicate `order_id`s frequently appear once in `app` (IST) and once in `legacy_pos` (UTC) or with differing city spellings (`Bombay` vs `Mumbai`). | Deduplicated deterministically on `order_id` (`ROW_NUMBER() OVER (PARTITION BY order_id ...)`), verified `0` post-normalization field diffs → **3,702** duplicate rows removed (`1,133` exact + `2,569` cross-format). |
| **2** | **Parsing `created_at` without converting `legacy_pos` UTC (`Z`) to IST** | Classified **24,093** delivered night orders (missing **5,250** real night orders, **-17.9%**, and misclassifying evening/night orders). | `legacy_pos` accounts for **102,224 raw rows (30.04%)** stamped in UTC (`2026-10-15T19:00:00Z` = `2026-10-16 00:30:00 IST`). `pd.to_datetime()` drops/ignores naive comparison unless shifted `+05:30`. | Explicit `ENDS_WITH(created_at, 'Z')` detection + `+ INTERVAL 330 MINUTE` IST shift before computing `order_hour_ist` and `is_night` → **29,343** true night orders. |
| **3** | **Grouping `REFUNDED` rows by their own `created_at` timestamp** | Reported Night refund rate as **3.71%** and Day as **1.66%** (overstating Night refund rate by **+0.99 pp / +36% relative!**). | Refunds are processed hours or days *after* delivery (even in closed hours 04:00–05:59 IST and on 2026-11-23). **4,303** refunds fell in a different daypart than their parent order, and **33** pre-launch orders were refunded post-launch! | Stripped `-R` suffix (`REGEXP_REPLACE(order_id, '-R$', '')`), joined 100% (10,005/10,005) back to parent delivered order, and used **cohort attribution** → Night **2.72%**, Day **1.81%**. |
| **4** | **Assuming zero-order store-nights or test-duplicate order without checking** | Initial mental draft assumed `917 - 16 = 901` unique test orders and assumed zero-order store-nights existed without checking the spine. | One cancelled test order was *also* duplicated (`16` delivered + `1` cancelled = **17** test dupes → **900** unique test orders). And building the full `16 × 56 = 896` spine proved `min_orders = 10` (**0** zero-order store-nights), though the spine remains essential so any future zero-order night is never dropped. | All counts now computed directly by DuckDB assertions; zero hand-calculated arithmetic enters any deliverable. |

## 4. One Extra Judgment Call Worth Flagging
- **Signup-tenure balance anomaly (`p = 0.0088`):** Automated balance script flagged a 2.95-day mean tenure difference (`201.4` vs. `198.4` days). Instead of either panicking or ignoring it, we tested whether tenure correlates with night ordering (`r = -0.0077, p = 0.116`) — confirming it is a benign chance imbalance that cannot explain the experiment result.

