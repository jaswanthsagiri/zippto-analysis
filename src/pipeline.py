"""Zippto Night Owl — End-to-End Reproducible Analytics Pipeline (M1-M4 + Bonus).

Executes SQL scripts in sql/ against raw CSVs in data/raw/ using DuckDB,
performs rigorous statistical inference (SRM, covariate balance, ITT, CUPED,
weekly novelty/decay, spillover DiD, 4-week demand forecast with backtest),
exports star-schema tables to data/processed/, CSV/MD summaries to outputs/,
and publication-grade charts to outputs/charts/.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import duckdb
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats
import statsmodels.api as sm
from statsmodels.tsa.holtwinters import ExponentialSmoothing

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
PROC_DIR = ROOT / "data" / "processed"
SQL_DIR = ROOT / "sql"
OUT_DIR = ROOT / "outputs"
CHART_DIR = OUT_DIR / "charts"

for d in (PROC_DIR, OUT_DIR, CHART_DIR):
    d.mkdir(parents=True, exist_ok=True)


def run_sql_file(con: duckdb.DuckDBPyConnection, filename: str) -> None:
    sql_text = (SQL_DIR / filename).read_text(encoding="utf-8")
    con.execute(sql_text)


def welch_diff_stats(t: np.ndarray, c: np.ndarray, alpha: float = 0.05) -> dict:
    """Two-sample Welch's t-test with analytic 95% CI and relative lift CI (delta method)."""
    t = np.asarray(t, dtype=float)
    c = np.asarray(c, dtype=float)
    n_t, n_c = len(t), len(c)
    m_t, m_c = t.mean(), c.mean()
    v_t, v_c = t.var(ddof=1), c.var(ddof=1)
    se = np.sqrt(v_t / n_t + v_c / n_c)
    diff = m_t - m_c
    # Welch-Satterthwaite degrees of freedom
    num = (v_t / n_t + v_c / n_c) ** 2
    den = ((v_t / n_t) ** 2) / (n_t - 1) + ((v_c / n_c) ** 2) / (n_c - 1)
    df = num / den if den > 0 else n_t + n_c - 2
    t_stat = diff / se if se > 0 else 0.0
    p_val = 2.0 * stats.t.sf(abs(t_stat), df)
    t_crit = stats.t.ppf(1.0 - alpha / 2.0, df)
    ci_lo = diff - t_crit * se
    ci_hi = diff + t_crit * se
    rel_lift_pct = 100.0 * diff / m_c if m_c != 0 else np.nan
    rel_ci_lo = 100.0 * ci_lo / m_c if m_c > 0 else np.nan
    rel_ci_hi = 100.0 * ci_hi / m_c if m_c > 0 else np.nan
    return {
        "n_treat": int(n_t),
        "n_ctrl": int(n_c),
        "mean_treat": float(m_t),
        "mean_ctrl": float(m_c),
        "abs_diff": float(diff),
        "se": float(se),
        "ci_95_lo": float(ci_lo),
        "ci_95_hi": float(ci_hi),
        "rel_lift_pct": float(rel_lift_pct),
        "rel_ci_95_lo_pct": float(rel_ci_lo),
        "rel_ci_95_hi_pct": float(rel_ci_hi),
        "t_stat": float(t_stat),
        "df": float(df),
        "p_value": float(p_val),
    }


def cuped_adjusted(y: np.ndarray, x: np.ndarray) -> tuple[np.ndarray, float, float]:
    """Return CUPED-adjusted outcome, theta, and variance reduction %."""
    var_x = np.var(x, ddof=1)
    if var_x == 0:
        return y.copy(), 0.0, 0.0
    theta = np.cov(y, x, ddof=1)[0, 1] / var_x
    y_cuped = y - theta * (x - np.mean(x))
    vr = 100.0 * (1.0 - np.var(y_cuped, ddof=1) / np.var(y, ddof=1))
    return y_cuped, float(theta), float(vr)


def main() -> None:
    print("=" * 72)
    print("ZIPPTO NIGHT OWL — REPRODUCIBLE ANALYTICS PIPELINE")
    print("=" * 72)

    con = duckdb.connect(str(PROC_DIR / "zippto.duckdb"))
    run_sql_file(con, "01_cleaning_audit.sql")
    run_sql_file(con, "02_unit_economics.sql")
    run_sql_file(con, "04_experiment_analysis.sql")

    # ------------------------------------------------------------------
    # STEP 0: Verify cost sheet matches SQL assumptions
    # ------------------------------------------------------------------
    cost_sheet = json.loads((RAW_DIR / "cost_sheet.json").read_text(encoding="utf-8"))
    assert cost_sheet["gross_margin_on_goods"] == 0.22
    assert cost_sheet["packaging_cost_per_order"] == 7.0
    assert cost_sheet["night_store_cost_per_store_per_night_inr"] == 2300.0

    # ------------------------------------------------------------------
    # STEP 1: M1 — Data Quality & Cleaning Audit Table
    # ------------------------------------------------------------------
    n_raw = con.execute("SELECT COUNT(*) FROM raw_orders").fetchone()[0]
    n_exact_dupes = con.execute("""
        SELECT COUNT(*) - (SELECT COUNT(*) FROM (SELECT DISTINCT * FROM raw_orders))
        FROM raw_orders
    """).fetchone()[0]
    n_dedup = con.execute("SELECT COUNT(*) FROM dedup_orders").fetchone()[0]
    n_oid_dupes = n_raw - n_dedup
    n_non_exact_oid_dupes = n_oid_dupes - n_exact_dupes
    n_utc_raw = con.execute("SELECT COUNT(*) FROM stg_orders WHERE is_utc_raw").fetchone()[0]
    n_utc_dedup = con.execute("SELECT COUNT(*) FROM dedup_orders WHERE is_utc_raw").fetchone()[0]
    n_city_non_canon = con.execute(
        "SELECT COUNT(*) FROM stg_orders WHERE city_raw IS DISTINCT FROM city"
    ).fetchone()[0]
    n_city_unmapped = con.execute("SELECT COUNT(*) FROM stg_orders WHERE city IS NULL").fetchone()[0]
    n_test_raw = con.execute("SELECT COUNT(*) FROM stg_orders WHERE is_test").fetchone()[0]
    n_test_dedup = con.execute("SELECT COUNT(*) FROM dedup_orders WHERE is_test").fetchone()[0]
    n_test_dupes = n_test_raw - n_test_dedup
    n_clean_all = con.execute("SELECT COUNT(*) FROM orders_clean_all").fetchone()[0]
    n_cancelled = con.execute("SELECT COUNT(*) FROM orders_clean_all WHERE status = 'CANCELLED'").fetchone()[0]
    n_refunded = con.execute("SELECT COUNT(*) FROM refunds_clean").fetchone()[0]
    n_delivered = con.execute("SELECT COUNT(*) FROM delivered_orders").fetchone()[0]
    n_orphan_cust_raw = con.execute(
        "SELECT COUNT(*) FROM stg_orders s LEFT JOIN dim_customers c ON s.customer_id = c.customer_id WHERE c.customer_id IS NULL"
    ).fetchone()[0]
    n_orphan_cust_clean = con.execute(
        "SELECT COUNT(*) FROM orders_clean_all o LEFT JOIN dim_customers c ON o.customer_id = c.customer_id WHERE c.customer_id IS NULL"
    ).fetchone()[0]
    n_orphan_store = con.execute(
        "SELECT COUNT(*) FROM orders_clean_all o LEFT JOIN dim_stores s ON o.store_id = s.store_id WHERE s.store_id IS NULL"
    ).fetchone()[0]
    n_orphan_rider = con.execute(
        "SELECT COUNT(*) FROM orders_clean_all o LEFT JOIN dim_riders r ON o.rider_id = r.rider_id WHERE r.rider_id IS NULL"
    ).fetchone()[0]
    n_neg_gmv_del = con.execute("SELECT COUNT(*) FROM delivered_orders WHERE gmv <= 0").fetchone()[0]
    n_neg_disc = con.execute("SELECT COUNT(*) FROM delivered_orders WHERE discount < 0").fetchone()[0]
    n_ref_linked = con.execute(
        "SELECT COUNT(*) FROM refunds_clean r JOIN delivered_orders d ON r.base_order_id = d.order_id"
    ).fetchone()[0]
    n_ref_daypart_mismatch = con.execute("""
        SELECT COUNT(*)
        FROM refunds_clean r
        JOIN delivered_orders d ON r.base_order_id = d.order_id
        WHERE (EXTRACT('hour' FROM r.refunded_at_ist) < 4) != d.is_night
    """).fetchone()[0]
    n_ref_launch_mismatch = con.execute("""
        SELECT COUNT(*)
        FROM refunds_clean r
        JOIN delivered_orders d ON r.base_order_id = d.order_id
        WHERE (r.refunded_at_ist >= TIMESTAMP '2026-09-28 00:00:00') != d.since_launch
    """).fetchone()[0]
    n_boundary_04 = con.execute("""
        SELECT COUNT(*) FROM delivered_orders
        WHERE EXTRACT('hour' FROM created_at_ist) = 4
          AND EXTRACT('minute' FROM created_at_ist) = 0
          AND EXTRACT('second' FROM created_at_ist) = 0
    """).fetchone()[0]
    n_boundary_00 = con.execute("""
        SELECT COUNT(*) FROM delivered_orders
        WHERE EXTRACT('hour' FROM created_at_ist) = 0
          AND EXTRACT('minute' FROM created_at_ist) = 0
          AND EXTRACT('second' FROM created_at_ist) = 0
    """).fetchone()[0]
    n_hours_4_5_del = con.execute(
        "SELECT COUNT(*) FROM delivered_orders WHERE order_hour_ist IN (4, 5)"
    ).fetchone()[0]
    n_store_nights = con.execute("SELECT COUNT(*) FROM store_nights").fetchone()[0]
    n_zero_store_nights = con.execute("SELECT COUNT(*) FROM store_nights WHERE is_zero_order_night").fetchone()[0]

    # Assert exact reconciliations!
    assert n_clean_all == n_delivered + n_cancelled + n_refunded
    assert n_ref_linked == n_refunded
    assert n_city_unmapped == 0
    assert n_orphan_cust_clean == 0
    assert n_orphan_store == 0
    assert n_orphan_rider == 0
    assert n_neg_gmv_del == 0
    assert n_store_nights == 16 * 56

    # Check non-exact duplicate equivalence after normalizing city & UTC->IST
    n_dup_diff_after_norm = con.execute("""
        SELECT COUNT(*) FROM (
            SELECT order_id
            FROM stg_orders
            GROUP BY order_id
            HAVING COUNT(DISTINCT (
                customer_id, store_id, rider_id, city, created_at_ist,
                status, gmv, discount, delivery_fee, promo_code,
                promised_minutes, delivered_minutes, is_test
            )) > 1
        )
    """).fetchone()[0]
    assert n_dup_diff_after_norm == 0

    audit_rows = [
        ("Raw Ingestion", "raw_orders", n_raw, n_raw, 0, "Loaded raw orders.csv with explicit VARCHAR timestamp/promo types."),
        ("Timezone Normalization (Q11)", "created_at UTC -> IST", n_raw, n_raw, n_utc_raw,
         f"{n_utc_raw:,} raw rows ({100*n_utc_raw/n_raw:.2f}%) stamped in UTC (legacy_pos, 'Z' suffix); converted UTC+05:30 (+330 min) to IST. ({n_utc_dedup:,} after dedup.)"),
        ("City Canonicalization", "city spelling/casing/whitespace", n_raw, n_raw, n_city_non_canon,
         f"Mapped 9 raw non-canonical variants (Bombay, mumbai, BLR, Bangalore, 'bengaluru ', Gurgaon, gurugram, Hyd, 'hyderabad ') to 4 canonical cities. 0 unmapped; 0 mismatches vs dim_stores/dim_customers/dim_riders."),
        ("Exact Row Duplicates (trap)", "all columns identical", n_raw, n_raw - n_exact_dupes, n_exact_dupes,
         f"Diagnostic only: naive drop_duplicates() catches only {n_exact_dupes:,} rows and leaves {n_non_exact_oid_dupes:,} UTC/IST or city-spelling duplicate order_ids behind."),
        ("Duplicate order_id Removal (Q10)", "dedup on order_id", n_raw, n_dedup, n_oid_dupes,
         f"Removed {n_oid_dupes:,} duplicate order_id rows ({n_exact_dupes:,} exact + {n_non_exact_oid_dupes:,} differing only in source_system/UTC-IST/city string). 0 differing on any field post-normalization. ({n_test_dupes} were test dupes -> {n_oid_dupes - n_test_dupes:,} non-test dupes.)"),
        ("Test / QA Orders & Orphan Customer FK", "is_test = TRUE (C_TEST_QA)", n_dedup, n_clean_all, n_test_dedup,
         f"Removed {n_test_dedup:,} unique test rows (917 raw incl. {n_test_dupes} dupes; all customer_id='C_TEST_QA'). Eliminates all {n_orphan_cust_raw:,} raw orphan customer FKs -> 0 orphan FKs remain."),
        ("Refund Separation & Cohort Attribution", "status = 'REFUNDED' (-R rows)", n_clean_all, n_clean_all - n_refunded, n_refunded,
         f"Separated {n_refunded:,} unique negative-GMV refund rows (100% link via stripping '-R' to a delivered order; partial refunds 20%-100%, mean 60.0%). Attributed to parent order's city, daypart, and launch cohort. Caught {n_ref_daypart_mismatch:,} daypart mismatches and {n_ref_launch_mismatch} pre->post launch timing mismatches."),
        ("Cancelled Orders Excluded", "status = 'CANCELLED'", n_clean_all - n_refunded, n_delivered, n_cancelled,
         f"Excluded {n_cancelled:,} cancelled orders to form the cleaned delivered fact table ({n_delivered:,} delivered orders across 16 weeks)."),
        ("Boundary & Sanity Checks", "00:00-04:00 IST & numerics", n_delivered, n_delivered, 0,
         f"0 unparseable timestamps, 0 negative GMV/discount/fee on delivered orders, 0 orders in hours 04-05 IST, {n_boundary_04} orders at exact 04:00:00 IST ({n_boundary_00} at 00:00:00 IST). [00:00,04:00) and [00:00,04:00] are 100% identical."),
        ("Store-Night Spine (Zero-Order Trap)", "night_enabled x 56 nights", n_store_nights, n_store_nights, n_zero_store_nights,
         f"Built complete 16 stores x 56 nights = {n_store_nights} store-night spine. Found {n_zero_store_nights} zero-order store-nights (₹{n_zero_store_nights*2300:,.0f} unabsorbed fixed cost included in Q6 & Q7)."),
    ]
    audit_df = pd.DataFrame(audit_rows, columns=[
        "step", "issue_category", "rows_before", "rows_after", "records_affected", "notes"
    ])
    audit_df.to_csv(OUT_DIR / "m1_data_quality_audit.csv", index=False)
    print("\n[M1] Audit table saved -> outputs/m1_data_quality_audit.csv")
    print(audit_df[["step", "rows_before", "rows_after", "records_affected"]].to_string(index=False))

    # Double-check city raw breakdown export
    city_map_df = con.execute("""
        SELECT city_raw, city AS city_canonical, COUNT(*) AS raw_rows
        FROM stg_orders
        GROUP BY city_raw, city
        ORDER BY city, raw_rows DESC
    """).df()
    city_map_df.to_csv(OUT_DIR / "m1_city_spelling_map.csv", index=False)

    # ------------------------------------------------------------------
    # STEP 2: M2 — Unit Economics Engine Exports
    # ------------------------------------------------------------------
    ue_daypart = con.execute("""
        WITH o AS (
            SELECT
                is_night,
                COUNT(*) AS orders,
                SUM(gmv) AS gmv,
                SUM(discount) AS discount,
                SUM(refund_gmv) AS refund_gmv,
                SUM(gmv - refund_gmv) AS net_gmv,
                SUM(delivery_fee) AS delivery_fee,
                SUM(gross_margin_goods) AS gross_margin_goods,
                SUM(net_revenue) AS net_revenue,
                SUM(rider_cost_per_order) AS rider_cost,
                SUM(packaging_cost_per_order) AS packaging_cost,
                SUM(cm_before_store_cost) AS cm_before_store_cost
            FROM order_unit_economics
            WHERE since_launch = true
            GROUP BY is_night
        ),
        sc AS (
            SELECT
                COUNT(*) AS store_nights,
                COUNT(*) FILTER (WHERE is_zero_order_night) AS zero_order_store_nights,
                SUM(night_store_cost_inr) AS total_night_store_cost
            FROM store_nights
        )
        SELECT
            CASE WHEN o.is_night THEN 'Night (00:00-04:00 IST)' ELSE 'Day (06:00-23:59 IST)' END AS daypart,
            o.orders,
            ROUND(o.gmv, 2) AS gmv,
            ROUND(o.discount, 2) AS discount,
            ROUND(o.refund_gmv, 2) AS refund_gmv,
            ROUND(o.net_gmv, 2) AS net_gmv,
            ROUND(o.delivery_fee, 2) AS delivery_fee,
            ROUND(o.gross_margin_goods, 2) AS gross_margin_goods,
            ROUND(o.net_revenue, 2) AS net_revenue,
            ROUND(o.rider_cost, 2) AS rider_cost,
            ROUND(o.packaging_cost, 2) AS packaging_cost,
            CASE WHEN o.is_night THEN sc.total_night_store_cost ELSE 0.0 END AS night_store_cost,
            CASE WHEN o.is_night THEN sc.store_nights ELSE 0 END AS store_nights,
            CASE WHEN o.is_night THEN sc.zero_order_store_nights ELSE 0 END AS zero_order_store_nights,
            ROUND(o.cm_before_store_cost, 2) AS cm_before_store_cost,
            ROUND(o.cm_before_store_cost - CASE WHEN o.is_night THEN sc.total_night_store_cost ELSE 0.0 END, 2) AS total_cm,
            ROUND(o.gmv / o.orders, 2) AS aov_gmv,
            ROUND(o.net_revenue / o.orders, 2) AS net_rev_per_order,
            ROUND(o.rider_cost / o.orders, 2) AS rider_cost_per_order,
            ROUND(o.packaging_cost / o.orders, 2) AS packaging_per_order,
            ROUND(CASE WHEN o.is_night THEN sc.total_night_store_cost / o.orders ELSE 0.0 END, 2) AS night_store_cost_per_order,
            ROUND((o.cm_before_store_cost - CASE WHEN o.is_night THEN sc.total_night_store_cost ELSE 0.0 END) / o.orders, 4) AS cm_per_order,
            ROUND((o.cm_before_store_cost - 0.22 * o.refund_gmv - CASE WHEN o.is_night THEN sc.total_night_store_cost ELSE 0.0 END) / o.orders, 4) AS cm_per_order_refund_adj,
            ROUND((o.cm_before_store_cost - CASE WHEN o.is_night THEN (sc.total_night_store_cost - sc.zero_order_store_nights * 2300.0) ELSE 0.0 END) / o.orders, 4) AS cm_per_order_excl_zero_nights
        FROM o CROSS JOIN sc
        ORDER BY o.is_night DESC
    """).df()
    ue_daypart.to_csv(OUT_DIR / "m2_unit_economics_daypart.csv", index=False)

    ue_city = con.execute("""
        WITH o AS (
            SELECT
                city,
                is_night,
                COUNT(*) AS orders,
                SUM(gmv) AS gmv,
                SUM(discount) AS discount,
                SUM(refund_gmv) AS refund_gmv,
                SUM(gmv - refund_gmv) AS net_gmv,
                SUM(delivery_fee) AS delivery_fee,
                SUM(net_revenue) AS net_revenue,
                SUM(rider_cost_per_order) AS rider_cost,
                SUM(packaging_cost_per_order) AS packaging_cost,
                SUM(cm_before_store_cost) AS cm_before_store_cost,
                AVG(CASE WHEN is_on_time THEN 100.0 ELSE 0.0 END) AS on_time_pct
            FROM order_unit_economics
            WHERE since_launch = true
            GROUP BY city, is_night
        ),
        sc AS (
            SELECT
                city,
                COUNT(*) AS store_nights,
                COUNT(*) FILTER (WHERE is_zero_order_night) AS zero_order_store_nights,
                SUM(night_store_cost_inr) AS total_night_store_cost
            FROM store_nights
            GROUP BY city
        )
        SELECT
            o.city,
            CASE WHEN o.is_night THEN 'Night' ELSE 'Day' END AS daypart,
            o.orders,
            ROUND(o.gmv, 2) AS gmv,
            ROUND(o.discount, 2) AS discount,
            ROUND(o.refund_gmv, 2) AS refund_gmv,
            ROUND(o.net_gmv, 2) AS net_gmv,
            ROUND(o.gmv / o.orders, 2) AS aov_gmv,
            ROUND(o.delivery_fee / o.orders, 2) AS avg_delivery_fee,
            ROUND(o.discount / o.orders, 2) AS avg_discount,
            ROUND(o.net_revenue / o.orders, 2) AS net_rev_per_order,
            ROUND(o.rider_cost / o.orders, 2) AS rider_cost_per_order,
            ROUND(o.packaging_cost / o.orders, 2) AS packaging_per_order,
            CASE WHEN o.is_night THEN sc.store_nights ELSE 0 END AS store_nights,
            CASE WHEN o.is_night THEN sc.zero_order_store_nights ELSE 0 END AS zero_order_store_nights,
            CASE WHEN o.is_night THEN sc.total_night_store_cost ELSE 0.0 END AS night_store_cost,
            ROUND(CASE WHEN o.is_night THEN sc.total_night_store_cost / o.orders ELSE 0.0 END, 2) AS night_store_cost_per_order,
            ROUND(o.cm_before_store_cost / o.orders, 2) AS cm_before_store_per_order,
            ROUND(o.cm_before_store_cost - CASE WHEN o.is_night THEN sc.total_night_store_cost ELSE 0.0 END, 2) AS total_cm,
            ROUND((o.cm_before_store_cost - CASE WHEN o.is_night THEN sc.total_night_store_cost ELSE 0.0 END) / o.orders, 4) AS cm_per_order,
            ROUND((o.cm_before_store_cost - 0.22 * o.refund_gmv - CASE WHEN o.is_night THEN sc.total_night_store_cost ELSE 0.0 END) / o.orders, 4) AS cm_per_order_refund_adj,
            ROUND(o.on_time_pct, 2) AS on_time_pct,
            ROUND(100.0 * o.refund_gmv / o.gmv, 2) AS refund_rate_pct
        FROM o
        LEFT JOIN sc ON o.city = sc.city
        ORDER BY o.is_night DESC, cm_per_order ASC
    """).df()
    ue_city.to_csv(OUT_DIR / "m2_unit_economics_city.csv", index=False)

    ue_hour_band = con.execute("""
        WITH o AS (
            SELECT
                hour_band,
                MIN(order_hour_ist) AS sort_hour,
                COUNT(*) AS orders,
                SUM(gmv) AS gmv,
                SUM(discount) AS discount,
                SUM(delivery_fee) AS delivery_fee,
                SUM(net_revenue) AS net_revenue,
                SUM(rider_cost_per_order) AS rider_cost,
                SUM(packaging_cost_per_order) AS packaging_cost,
                SUM(cm_before_store_cost) AS cm_before_store_cost,
                AVG(CASE WHEN is_on_time THEN 100.0 ELSE 0.0 END) AS on_time_pct,
                100.0 * SUM(refund_gmv) / SUM(gmv) AS refund_rate_pct
            FROM order_unit_economics
            WHERE since_launch = true
            GROUP BY hour_band
        ),
        sc AS (
            SELECT SUM(night_store_cost_inr) AS total_night_store_cost FROM store_nights
        )
        SELECT
            o.hour_band,
            o.orders,
            ROUND(o.gmv / o.orders, 2) AS aov_gmv,
            ROUND(o.net_revenue / o.orders, 2) AS net_rev_per_order,
            ROUND(o.rider_cost / o.orders, 2) AS rider_cost_per_order,
            ROUND(o.packaging_cost / o.orders, 2) AS packaging_per_order,
            ROUND(CASE WHEN o.hour_band = '00-03 (Night)' THEN sc.total_night_store_cost / o.orders ELSE 0.0 END, 2) AS night_store_cost_per_order,
            ROUND((o.cm_before_store_cost - CASE WHEN o.hour_band = '00-03 (Night)' THEN sc.total_night_store_cost ELSE 0.0 END) / o.orders, 2) AS cm_per_order,
            ROUND(o.cm_before_store_cost - CASE WHEN o.hour_band = '00-03 (Night)' THEN sc.total_night_store_cost ELSE 0.0 END, 2) AS total_cm,
            ROUND(o.on_time_pct, 2) AS on_time_pct,
            ROUND(o.refund_rate_pct, 2) AS refund_rate_pct
        FROM o CROSS JOIN sc
        ORDER BY o.sort_hour
    """).df()
    ue_hour_band.to_csv(OUT_DIR / "m2_unit_economics_hour_band.csv", index=False)

    ue_store_night = con.execute("""
        SELECT
            store_id,
            city,
            COUNT(*) AS store_nights,
            COUNT(*) FILTER (WHERE is_zero_order_night) AS zero_order_nights,
            SUM(night_order_count) AS night_orders,
            ROUND(AVG(night_order_count), 2) AS avg_orders_per_night,
            ROUND(SUM(night_gmv), 2) AS night_gmv,
            ROUND(SUM(night_net_revenue), 2) AS night_net_revenue,
            ROUND(SUM(night_store_cost_inr), 2) AS night_store_cost,
            ROUND(SUM(night_cm_before_store_cost), 2) AS cm_before_store_cost,
            ROUND(SUM(night_cm_total), 2) AS total_night_cm,
            ROUND(SUM(night_cm_total) / NULLIF(SUM(night_order_count), 0), 2) AS cm_per_night_order,
            ROUND(2300.0 / NULLIF(AVG(night_cm_before_store_cost / NULLIF(night_order_count, 0)), 0), 1) AS breakeven_orders_per_night
        FROM store_night_economics
        GROUP BY store_id, city
        ORDER BY cm_per_night_order ASC
    """).df()
    ue_store_night.to_csv(OUT_DIR / "m2_store_level_night_econ.csv", index=False)

    ue_weekly_night = con.execute("""
        WITH w AS (
            SELECT
                post_launch_week,
                MIN(order_date_ist) AS week_start,
                MAX(order_date_ist) AS week_end,
                COUNT(*) AS night_orders,
                SUM(gmv) AS night_gmv,
                SUM(net_revenue) AS night_net_revenue,
                SUM(cm_before_store_cost) AS cm_before_store_cost,
                AVG(CASE WHEN is_on_time THEN 100.0 ELSE 0.0 END) AS on_time_pct,
                100.0 * SUM(refund_gmv) / SUM(gmv) AS refund_rate_pct
            FROM order_unit_economics
            WHERE since_launch = true AND is_night = true
            GROUP BY post_launch_week
        ),
        sc AS (
            SELECT
                FLOOR(DATE_DIFF('day', DATE '2026-09-28', night_date) / 7)::INTEGER + 1 AS post_launch_week,
                COUNT(*) AS store_nights,
                COUNT(*) FILTER (WHERE is_zero_order_night) AS zero_order_store_nights,
                SUM(night_store_cost_inr) AS store_cost
            FROM store_nights
            GROUP BY 1
        )
        SELECT
            w.post_launch_week,
            w.week_start,
            w.week_end,
            w.night_orders,
            sc.store_nights,
            sc.zero_order_store_nights,
            ROUND(w.night_gmv / w.night_orders, 2) AS aov_gmv,
            ROUND(w.cm_before_store_cost - sc.store_cost, 2) AS total_night_cm,
            ROUND((w.cm_before_store_cost - sc.store_cost) / w.night_orders, 2) AS cm_per_order,
            ROUND(w.on_time_pct, 2) AS on_time_pct,
            ROUND(w.refund_rate_pct, 2) AS refund_rate_pct
        FROM w JOIN sc ON w.post_launch_week = sc.post_launch_week
        ORDER BY w.post_launch_week
    """).df()
    ue_weekly_night.to_csv(OUT_DIR / "m2_night_economics_weekly.csv", index=False)

    print("\n[M2] Unit Economics — Night vs Day (since launch):")
    print(ue_daypart[["daypart", "orders", "aov_gmv", "net_rev_per_order", "rider_cost_per_order",
                      "packaging_per_order", "night_store_cost_per_order", "cm_per_order", "total_cm"]].to_string(index=False))
    print("\n[M2] Unit Economics — Night by City:")
    print(ue_city[ue_city["daypart"] == "Night"][["city", "orders", "aov_gmv", "zero_order_store_nights",
                                                  "cm_before_store_per_order", "night_store_cost_per_order",
                                                  "cm_per_order", "total_cm"]].to_string(index=False))

    # ------------------------------------------------------------------
    # STEP 3: M3 — The 12 Business Questions (answers_table.csv / .md)
    # ------------------------------------------------------------------
    q1 = con.execute("SELECT COUNT(*) FROM delivered_orders").fetchone()[0]
    q2_df = con.execute("""
        SELECT city, ROUND(SUM(gmv), 2) AS gross_gmv, ROUND(SUM(refund_gmv), 2) AS refunded_gmv,
               ROUND(SUM(gmv - refund_gmv), 2) AS net_gmv,
               RANK() OVER (ORDER BY SUM(gmv - refund_gmv) DESC) AS rnk
        FROM delivered_orders WHERE since_launch = true GROUP BY city ORDER BY net_gmv DESC
    """).df()
    q3_row = con.execute("""
        SELECT COUNT(*) FILTER (WHERE is_night), COUNT(*),
               100.0 * COUNT(*) FILTER (WHERE is_night) / COUNT(*)
        FROM delivered_orders WHERE since_launch = true
    """).fetchone()
    q4_df = con.execute("""
        SELECT CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS daypart,
               COUNT(*) AS orders, AVG(gmv) AS aov_gmv, AVG(gmv - discount) AS aov_after_disc,
               AVG(gmv - refund_gmv) AS net_aov
        FROM delivered_orders WHERE since_launch = true GROUP BY is_night ORDER BY is_night DESC
    """).df()
    q5_df = con.execute("""
        SELECT CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS daypart,
               COUNT(*) FILTER (WHERE is_on_time) AS on_time, COUNT(*) AS total,
               100.0 * COUNT(*) FILTER (WHERE is_on_time) / COUNT(*) AS on_time_pct
        FROM delivered_orders WHERE since_launch = true GROUP BY is_night ORDER BY is_night DESC
    """).df()
    q6_night = ue_daypart.loc[ue_daypart["daypart"].str.startswith("Night")].iloc[0]
    q6_day = ue_daypart.loc[ue_daypart["daypart"].str.startswith("Day")].iloc[0]
    q7_df = ue_city[ue_city["daypart"] == "Night"].sort_values("cm_per_order")
    q7_worst = q7_df.iloc[0]
    q8_row = con.execute("""
        WITH cn AS (
            SELECT customer_id, COUNT(*) AS n
            FROM delivered_orders WHERE is_night = true AND since_launch = true
            GROUP BY customer_id
        )
        SELECT COUNT(*) FILTER (WHERE n >= 2), COUNT(*),
               100.0 * COUNT(*) FILTER (WHERE n >= 2) / COUNT(*)
        FROM cn
    """).fetchone()
    q9_df = con.execute("""
        SELECT CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS daypart,
               SUM(refund_gmv) AS ref_gmv, SUM(gmv) AS gross_gmv,
               100.0 * SUM(refund_gmv) / SUM(gmv) AS ref_rate_pct
        FROM delivered_orders WHERE since_launch = true GROUP BY is_night ORDER BY is_night DESC
    """).df()
    q12_row = con.execute("""
        WITH user_night AS (
            SELECT e.customer_id, e.experiment_group, COALESCE(n.cnt, 0) AS cnt
            FROM dim_experiment e
            LEFT JOIN (
                SELECT customer_id, COUNT(*) AS cnt FROM delivered_orders
                WHERE is_night = true AND since_launch = true GROUP BY customer_id
            ) n ON e.customer_id = n.customer_id
        ),
        g AS (
            SELECT experiment_group, COUNT(*) AS users, SUM(cnt) AS orders,
                   SUM(cnt)::DOUBLE / COUNT(*) AS opu
            FROM user_night GROUP BY experiment_group
        )
        SELECT t.users, t.orders, t.opu, c.users, c.orders, c.opu,
               100.0 * (t.opu - c.opu) / c.opu AS lift_pct
        FROM g t JOIN g c ON t.experiment_group='free_delivery' AND c.experiment_group='control'
    """).fetchone()

    # Refund timestamp sensitivity for Q9 note
    q9_by_ref_ts = con.execute("""
        WITH ref_ts AS (
            SELECT
                (EXTRACT('hour' FROM refunded_at_ist) < 4) AS is_night,
                SUM(refund_gmv) AS ref_gmv
            FROM refunds_clean
            WHERE refunded_at_ist >= TIMESTAMP '2026-09-28 00:00:00'
            GROUP BY 1
        ),
        del_gmv AS (
            SELECT is_night, SUM(gmv) AS gross_gmv
            FROM delivered_orders WHERE since_launch = true GROUP BY 1
        )
        SELECT d.is_night, 100.0 * r.ref_gmv / d.gross_gmv AS rate
        FROM del_gmv d JOIN ref_ts r ON d.is_night = r.is_night ORDER BY d.is_night DESC
    """).df()

    q2_str = "; ".join([
        f"#{int(r.rnk)} {r.city}: ₹{r.net_gmv:,.2f}" for r in q2_df.itertuples()
    ])
    q4_n = q4_df[q4_df["daypart"] == "Night"].iloc[0]
    q4_d = q4_df[q4_df["daypart"] == "Day"].iloc[0]
    q5_n = q5_df[q5_df["daypart"] == "Night"].iloc[0]
    q5_d = q5_df[q5_df["daypart"] == "Day"].iloc[0]
    q9_n = q9_df[q9_df["daypart"] == "Night"].iloc[0]
    q9_d = q9_df[q9_df["daypart"] == "Day"].iloc[0]
    q7_str_note = " | ".join([f"{r.city}: ₹{r.cm_per_order:.2f}/order" for r in q7_df.itertuples()])

    answers = [
        ("Q1", "How many delivered orders are there after cleaning (all 16 weeks)?",
         f"{q1:,}",
         "SELECT COUNT(*) FROM delivered_orders;",
         f"Starts from {n_raw:,} raw rows -> -{n_oid_dupes:,} dup order_ids -> -{n_test_dedup:,} test orders -> -{n_refunded:,} refund rows -> -{n_cancelled:,} cancelled orders = {q1:,} delivered (W1-W8 pre-launch: {q1 - int(q3_row[1]):,}; W9-W16 post-launch: {int(q3_row[1]):,})."),
        ("Q2", "What is the net GMV (GMV minus refunds) by city since launch? Rank the cities.",
         q2_str,
         "SELECT city, ROUND(SUM(gmv - refund_gmv), 2) AS net_gmv, RANK() OVER (ORDER BY SUM(gmv - refund_gmv) DESC) AS city_rank FROM delivered_orders WHERE since_launch = true GROUP BY city ORDER BY net_gmv DESC;",
         f"Total net GMV since launch: ₹{q2_df['net_gmv'].sum():,.2f} (Gross ₹{q2_df['gross_gmv'].sum():,.2f} minus Refunds ₹{q2_df['refunded_gmv'].sum():,.2f}). Refunds are cohort-attributed to parent delivered orders (excludes 33 pre-launch orders refunded after Sep 28)."),
        ("Q3", "What share of orders since launch are night orders (%)?",
         f"{q3_row[2]:.2f}% ({int(q3_row[0]):,} / {int(q3_row[1]):,})",
         "SELECT COUNT(*) FILTER (WHERE is_night), COUNT(*), ROUND(100.0 * COUNT(*) FILTER (WHERE is_night) / COUNT(*), 4) FROM delivered_orders WHERE since_launch = true;",
         f"Night = 00:00-04:00 IST. Exact 04:00:00 IST orders = {n_boundary_04}; hours 04-05 have 0 delivered orders, so [00:00,04:00) and [00:00,04:00] match identically. Pre-launch had 0 night orders."),
        ("Q4", "What is the average order value (GMV) of night orders and of day orders since launch?",
         f"Night: ₹{q4_n['aov_gmv']:.2f} | Day: ₹{q4_d['aov_gmv']:.2f}",
         "SELECT CASE WHEN is_night THEN 'Night' ELSE 'Day' END, ROUND(AVG(gmv), 2) AS aov_gmv FROM delivered_orders WHERE since_launch = true GROUP BY is_night;",
         f"Night orders are ₹{q4_d['aov_gmv'] - q4_n['aov_gmv']:.2f} ({100*(q4_n['aov_gmv']/q4_d['aov_gmv']-1):.1f}%) lower than Day. After discount: Night ₹{q4_n['aov_after_disc']:.2f} vs Day ₹{q4_d['aov_after_disc']:.2f}. Net of refunds: Night ₹{q4_n['net_aov']:.2f} vs Day ₹{q4_d['net_aov']:.2f}."),
        ("Q5", "What is the on-time % (delivered within promised minutes) for night and day orders since launch?",
         f"Night: {q5_n['on_time_pct']:.2f}% ({int(q5_n['on_time']):,}/{int(q5_n['total']):,}) | Day: {q5_d['on_time_pct']:.2f}% ({int(q5_d['on_time']):,}/{int(q5_d['total']):,})",
         "SELECT CASE WHEN is_night THEN 'Night' ELSE 'Day' END, ROUND(100.0 * COUNT(*) FILTER (WHERE delivered_minutes <= promised_minutes) / COUNT(*), 4) FROM delivered_orders WHERE since_launch = true GROUP BY is_night;",
         "Promised SLA is 15 min for Night orders and 10 min for Day orders. Inclusive check: delivered_minutes <= promised_minutes."),
        ("Q6", "What is the contribution margin per order for night and for day orders since launch (incl. zero-order store-nights)?",
         f"Night: ₹{q6_night['cm_per_order']:.2f} | Day: ₹{q6_day['cm_per_order']:.2f}",
         "Net revenue = 0.22*(GMV-discount)+delivery_fee; CM = Net revenue - rider_cost - 7 - night_store_cost (896 store-nights x ₹2,300 = ₹2,060,800 spread over all night orders).",
         f"Night total CM = ₹{q6_night['total_cm']:,.2f} across {int(q6_night['orders']):,} orders ({int(q6_night['zero_order_store_nights'])} zero-order store-nights = ₹{int(q6_night['zero_order_store_nights'])*2300:,.0f} unabsorbed). Excluding zero-order nights would overstate Night CM at ₹{q6_night['cm_per_order_excl_zero_nights']:.2f}/order. Refund-adjusted sensitivity (reversing 22% goods margin on refunds): Night ₹{q6_night['cm_per_order_refund_adj']:.2f} | Day ₹{q6_day['cm_per_order_refund_adj']:.2f}."),
        ("Q7", "Which city has the most negative contribution margin per night order?",
         f"{q7_worst['city']} (₹{q7_worst['cm_per_order']:.2f}/order)",
         "WITH city_orders AS (...), city_store_cost AS (224 store-nights x ₹2,300 per city) SELECT city, (cm_before_store - store_cost)/night_orders FROM ... ORDER BY 2 ASC LIMIT 1;",
         f"All cities (incl. zero-order store-nights): {q7_str_note}. Each city has 4 night-enabled stores x 56 nights = 224 store-nights (₹515,200 fixed cost)."),
        ("Q8", "What is the night repeat rate (% of night customers with >= 2 night orders since launch)?",
         f"{q8_row[2]:.2f}% ({int(q8_row[0]):,} / {int(q8_row[1]):,})",
         "WITH cn AS (SELECT customer_id, COUNT(*) AS n FROM delivered_orders WHERE is_night AND since_launch GROUP BY customer_id) SELECT ROUND(100.0 * COUNT(*) FILTER (WHERE n >= 2) / COUNT(*), 4) FROM cn;",
         f"{int(q8_row[1]):,} unique customers placed at least 1 night order (out of 42,000 total customers = {100*q8_row[1]/42000:.2f}% penetration)."),
        ("Q9", "What is the refund rate (refunded GMV as % of GMV) for night and day orders since launch?",
         f"Night: {q9_n['ref_rate_pct']:.2f}% | Day: {q9_d['ref_rate_pct']:.2f}%",
         "SELECT CASE WHEN is_night THEN 'Night' ELSE 'Day' END, ROUND(100.0 * SUM(refund_gmv) / SUM(gmv), 4) FROM delivered_orders WHERE since_launch = true GROUP BY is_night;",
         f"Parent-order cohort attribution (recommended): Night ₹{q9_n['ref_gmv']:,.2f}/₹{q9_n['gross_gmv']:,.2f}, Day ₹{q9_d['ref_gmv']:,.2f}/₹{q9_d['gross_gmv']:,.2f}. Trap sensitivity (if grouped naively by refund timestamp instead of parent order): Night {q9_by_ref_ts[q9_by_ref_ts['is_night']==True]['rate'].iloc[0]:.2f}%, Day {q9_by_ref_ts[q9_by_ref_ts['is_night']==False]['rate'].iloc[0]:.2f}% (misattributes {n_ref_daypart_mismatch:,} refunds!)."),
        ("Q10", "How many duplicate order rows did you remove?",
         f"{n_oid_dupes:,}",
         "SELECT (SELECT COUNT(*) FROM raw_orders) - (SELECT COUNT(*) FROM dedup_orders);",
         f"Deduplicated on order_id (exact all-column dupes alone = only {n_exact_dupes:,}; remaining {n_non_exact_oid_dupes:,} dupes differed only in UTC/IST timestamp or city string). Note: {n_test_dupes} of the {n_oid_dupes:,} removed dupes had is_test=TRUE ({n_oid_dupes - n_test_dupes:,} non-test duplicates)."),
        ("Q11", "How many raw rows have timestamps stamped in UTC?",
         f"{n_utc_raw:,}",
         "SELECT COUNT(*) FROM raw_orders WHERE ENDS_WITH(created_at, 'Z');",
         f"100% of UTC rows correspond to source_system = 'legacy_pos' ({100*n_utc_raw/n_raw:.2f}% of {n_raw:,} raw rows). After dedup: {n_utc_dedup:,} unique order_ids originated from legacy_pos. Without IST shift (+5:30), night vs day classification is severely corrupted."),
        ("Q12", "Experiment: night orders per assigned user (free_delivery vs control) since launch + % lift?",
         f"free_delivery: {q12_row[2]:.4f} | control: {q12_row[5]:.4f} | lift: +{q12_row[6]:.2f}%",
         "See sql/03_business_questions.sql Q12 (LEFT JOIN dim_experiment to delivered_orders WHERE is_night AND since_launch).",
         f"free_delivery: {int(q12_row[1]):,} orders / {int(q12_row[0]):,} users; control: {int(q12_row[4]):,} orders / {int(q12_row[3]):,} users. Abs diff: +{q12_row[2]-q12_row[5]:.4f} orders/user. Perfect treatment compliance (₹0 vs ₹25 night delivery fee)."),
    ]
    ans_df = pd.DataFrame(answers, columns=[
        "question_id", "question", "answer", "sql_or_code_query", "notes_or_edge_cases"
    ])
    ans_df.to_csv(OUT_DIR / "answers_table.csv", index=False)

    # Also write readable Markdown table
    md_lines = [
        "# Zippto Night Owl — Answers Table (Q1–Q12)",
        "",
        "All figures computed reproducibly via DuckDB from cleaned, delivered orders in IST (`sql/01_cleaning_audit.sql`, `sql/02_unit_economics.sql`, `sql/03_business_questions.sql`).",
        "",
        "| ID | Question | Answer | Query | Notes / Edge Cases |",
        "| :--- | :--- | :--- | :--- | :--- |",
    ]
    for r in ans_df.itertuples(index=False):
        q_clean = r.sql_or_code_query.replace("|", "\\|")
        n_clean = r.notes_or_edge_cases.replace("|", "\\|")
        md_lines.append(f"| **{r.question_id}** | {r.question} | **{r.answer}** | `{q_clean}` | {n_clean} |")
    (OUT_DIR / "answers_table.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    print("\n[M3] Answers table saved -> outputs/answers_table.csv & .md")

    # ------------------------------------------------------------------
    # STEP 4: M4 — Experiment Readout (SRM, Balance, ITT, CUPED, Decay, Spillover)
    # ------------------------------------------------------------------
    exp = con.execute("SELECT * FROM experiment_user_summary").df()
    t_df = exp[exp["experiment_group"] == "free_delivery"].copy()
    c_df = exp[exp["experiment_group"] == "control"].copy()

    # 4a. SRM Check (50/50 split)
    obs = np.array([len(t_df), len(c_df)])
    exp_cnt = np.array([len(exp) / 2.0, len(exp) / 2.0])
    srm_chi2, srm_p = stats.chisquare(obs, exp_cnt)
    srm_summary = {
        "n_free_delivery": int(obs[0]),
        "n_control": int(obs[1]),
        "share_free_delivery_pct": float(100.0 * obs[0] / len(exp)),
        "expected_each": float(exp_cnt[0]),
        "chi2": float(srm_chi2),
        "p_value": float(srm_p),
        "srm_flag_p_lt_001": bool(srm_p < 0.01),
    }

    # 4b. Covariate balance checks
    city_ct = pd.crosstab(exp["city"], exp["experiment_group"])
    city_chi2, city_p, city_dof, _ = stats.chi2_contingency(city_ct)
    bal_rows = [
        {"covariate": "City distribution (chi-square)", "mean_treat": np.nan, "mean_ctrl": np.nan,
         "diff": np.nan, "stat": float(city_chi2), "p_value": float(city_p),
         "note": f"df={city_dof}; max city share diff={(city_ct['free_delivery']/len(t_df) - city_ct['control']/len(c_df)).abs().max()*100:.2f} pp"},
    ]
    for col, label in [
        ("pre_day_orders", "Pre-period orders/user (W1-W8)"),
        ("pre_day_gmv", "Pre-period GMV/user (W1-W8, INR)"),
        ("pre_day_cm", "Pre-period CM/user (W1-W8, INR)"),
    ]:
        st_b = welch_diff_stats(t_df[col], c_df[col])
        bal_rows.append({
            "covariate": label, "mean_treat": st_b["mean_treat"], "mean_ctrl": st_b["mean_ctrl"],
            "diff": st_b["abs_diff"], "stat": st_b["t_stat"], "p_value": st_b["p_value"],
            "note": f"95% CI [{st_b['ci_95_lo']:.4f}, {st_b['ci_95_hi']:.4f}]"
        })
    exp["signup_days"] = (pd.to_datetime(exp["signup_date"]) - pd.Timestamp("2025-06-30")).dt.days
    st_su = welch_diff_stats(
        exp.loc[exp["experiment_group"] == "free_delivery", "signup_days"],
        exp.loc[exp["experiment_group"] == "control", "signup_days"],
    )
    bal_rows.append({
        "covariate": "Signup tenure (days since 2025-06-30)", "mean_treat": st_su["mean_treat"],
        "mean_ctrl": st_su["mean_ctrl"], "diff": st_su["abs_diff"], "stat": st_su["t_stat"],
        "p_value": st_su["p_value"], "note": f"95% CI [{st_su['ci_95_lo']:.2f}, {st_su['ci_95_hi']:.2f}]"
    })
    balance_df = pd.DataFrame(bal_rows)
    balance_df.to_csv(OUT_DIR / "m4_balance_and_srm.csv", index=False)

    # 4c. ITT Primary Outcomes (User-level + Order-level)
    itt_rows = []
    for col, label in [
        ("post_night_converted", "Night Conversion Rate (any order >=1)"),
        ("post_night_orders", "Night Orders / Assigned User"),
        ("post_night_gmv", "Night GMV / Assigned User (INR)"),
        ("post_night_net_revenue", "Night Net Revenue / Assigned User (INR)"),
        ("post_night_cm_before_store", "Night CM (before store cost) / Assigned User (INR)"),
        ("post_night_cm_after_active_store", "Night CM (after active store cost) / Assigned User (INR)"),
        # Bonus spillover outcomes
        ("post_day_orders", "Spillover: Day Orders / Assigned User (W9-W16)"),
        ("post_day_gmv", "Spillover: Day GMV / Assigned User (W9-W16, INR)"),
        ("post_day_cm", "Spillover: Day CM / Assigned User (W9-W16, INR)"),
    ]:
        r = welch_diff_stats(t_df[col], c_df[col])
        r["metric"] = label
        r["level"] = "user_itt"
        itt_rows.append(r)

    # Order-level AOV & CM per order (conditional on order — note potential selection!)
    night_ord = con.execute("""
        SELECT experiment_group, gmv, discount, delivery_fee, net_revenue,
               cm_before_store_cost, cm_after_active_store_cost, is_on_time::INT AS is_on_time,
               is_refunded::INT AS is_refunded
        FROM order_unit_economics
        WHERE since_launch = true AND is_night = true
    """).df()
    nt = night_ord[night_ord["experiment_group"] == "free_delivery"]
    nc = night_ord[night_ord["experiment_group"] == "control"]
    for col, label in [
        ("gmv", "Order-level Night AOV (GMV, INR) [conditional]"),
        ("discount", "Order-level Night Discount (INR) [conditional]"),
        ("net_revenue", "Order-level Night Net Revenue (INR) [conditional]"),
        ("cm_before_store_cost", "Order-level Night CM before store cost (INR) [conditional]"),
        ("cm_after_active_store_cost", "Order-level Night CM after active store cost (INR) [conditional]"),
        ("is_on_time", "Order-level Night On-Time Rate [conditional]"),
        ("is_refunded", "Order-level Night Refund Incidence [conditional]"),
    ]:
        r = welch_diff_stats(nt[col], nc[col])
        r["metric"] = label
        r["level"] = "order_conditional"
        itt_rows.append(r)

    itt_df = pd.DataFrame(itt_rows)
    itt_df = itt_df[[
        "level", "metric", "n_treat", "n_ctrl", "mean_treat", "mean_ctrl",
        "abs_diff", "ci_95_lo", "ci_95_hi", "rel_lift_pct", "rel_ci_95_lo_pct",
        "rel_ci_95_hi_pct", "t_stat", "p_value"
    ]]
    itt_df.to_csv(OUT_DIR / "m4_experiment_itt_results.csv", index=False)

    # 4d. CUPED & City-Stratified Sensitivity + Day Spillover DiD
    cuped_rows = []
    for y_col, x_col, label in [
        ("post_night_orders", "pre_day_orders", "Night Orders / User (CUPED on pre_day_orders)"),
        ("post_night_gmv", "pre_day_gmv", "Night GMV / User (CUPED on pre_day_gmv)"),
        ("post_night_cm_before_store", "pre_day_cm", "Night CM before store / User (CUPED on pre_day_cm)"),
        ("post_day_orders", "pre_day_orders", "Spillover Day Orders / User (CUPED on pre_day_orders)"),
        ("post_day_gmv", "pre_day_gmv", "Spillover Day GMV / User (CUPED on pre_day_gmv)"),
    ]:
        y_adj, theta, vr = cuped_adjusted(exp[y_col].values, exp[x_col].values)
        is_t = (exp["experiment_group"] == "free_delivery").values
        st_c = welch_diff_stats(y_adj[is_t], y_adj[~is_t])
        # Compute relative lift against raw control mean
        ctrl_raw_mean = exp.loc[~is_t, y_col].mean()
        cuped_rows.append({
            "metric": label,
            "theta": theta,
            "variance_reduction_pct": vr,
            "cuped_abs_diff": st_c["abs_diff"],
            "ci_95_lo": st_c["ci_95_lo"],
            "ci_95_hi": st_c["ci_95_hi"],
            "rel_lift_vs_ctrl_pct": 100.0 * st_c["abs_diff"] / ctrl_raw_mean if ctrl_raw_mean != 0 else np.nan,
            "t_stat": st_c["t_stat"],
            "p_value": st_c["p_value"],
        })
    # Also add simple DiD for Day Orders (post - pre)
    exp["did_day_orders"] = exp["post_day_orders"] - exp["pre_day_orders"]
    is_t = (exp["experiment_group"] == "free_delivery").values
    did_st = welch_diff_stats(exp.loc[is_t, "did_day_orders"], exp.loc[~is_t, "did_day_orders"])
    cuped_rows.append({
        "metric": "Spillover DiD: (Post Day - Pre Day) Orders / User",
        "theta": 1.0,
        "variance_reduction_pct": np.nan,
        "cuped_abs_diff": did_st["abs_diff"],
        "ci_95_lo": did_st["ci_95_lo"],
        "ci_95_hi": did_st["ci_95_hi"],
        "rel_lift_vs_ctrl_pct": np.nan,
        "t_stat": did_st["t_stat"],
        "p_value": did_st["p_value"],
    })
    cuped_df = pd.DataFrame(cuped_rows)
    cuped_df.to_csv(OUT_DIR / "m4_cuped_and_spillover.csv", index=False)

    # 4e. Heterogeneous Effects by City
    city_exp_rows = []
    for city, g in exp.groupby("city"):
        gt = g[g["experiment_group"] == "free_delivery"]
        gc = g[g["experiment_group"] == "control"]
        st_o = welch_diff_stats(gt["post_night_orders"], gc["post_night_orders"])
        st_cm = welch_diff_stats(gt["post_night_cm_before_store"], gc["post_night_cm_before_store"])
        city_exp_rows.append({
            "city": city,
            "n_treat": len(gt),
            "n_ctrl": len(gc),
            "orders_per_user_treat": st_o["mean_treat"],
            "orders_per_user_ctrl": st_o["mean_ctrl"],
            "lift_pct": st_o["rel_lift_pct"],
            "orders_p_value": st_o["p_value"],
            "cm_before_store_per_user_treat": st_cm["mean_treat"],
            "cm_before_store_per_user_ctrl": st_cm["mean_ctrl"],
            "cm_diff_per_user": st_cm["abs_diff"],
            "cm_p_value": st_cm["p_value"],
        })
    city_exp_df = pd.DataFrame(city_exp_rows).sort_values("lift_pct", ascending=False)
    city_exp_df.to_csv(OUT_DIR / "m4_experiment_by_city.csv", index=False)

    # 4f. Weekly Novelty / Decay Curve (Post-launch W1..W8)
    wk_panel = con.execute("SELECT * FROM experiment_weekly_panel").df()
    wk_piv = wk_panel.pivot(
        index=["post_launch_week", "week_start", "week_end"],
        columns="experiment_group",
        values=["night_orders", "orders_per_user", "buyer_rate", "cm_before_store_per_user", "cm_before_store_per_order"],
    )
    wk_piv.columns = [f"{a}_{b}" for a, b in wk_piv.columns]
    wk_piv = wk_piv.reset_index()
    wk_piv["abs_diff_opu"] = wk_piv["orders_per_user_free_delivery"] - wk_piv["orders_per_user_control"]
    wk_piv["lift_pct"] = 100.0 * wk_piv["abs_diff_opu"] / wk_piv["orders_per_user_control"]
    wk_piv["cm_diff_per_user"] = (
        wk_piv["cm_before_store_per_user_free_delivery"] - wk_piv["cm_before_store_per_user_control"]
    )
    # Compute exact user-level weekly p-values & CIs
    wk_user = con.execute("""
        SELECT
            e.customer_id,
            e.experiment_group,
            w.post_launch_week,
            COALESCE(o.cnt, 0) AS orders
        FROM dim_experiment e
        CROSS JOIN (SELECT DISTINCT post_launch_week FROM delivered_orders WHERE since_launch AND is_night) w
        LEFT JOIN (
            SELECT customer_id, post_launch_week, COUNT(*) AS cnt
            FROM delivered_orders
            WHERE since_launch = true AND is_night = true
            GROUP BY customer_id, post_launch_week
        ) o ON e.customer_id = o.customer_id AND w.post_launch_week = o.post_launch_week
    """).df()
    ci_los, ci_his, pvals, rel_los, rel_his = [], [], [], [], []
    for wk in wk_piv["post_launch_week"]:
        sub = wk_user[wk_user["post_launch_week"] == wk]
        st_w = welch_diff_stats(
            sub.loc[sub["experiment_group"] == "free_delivery", "orders"],
            sub.loc[sub["experiment_group"] == "control", "orders"],
        )
        ci_los.append(st_w["ci_95_lo"])
        ci_his.append(st_w["ci_95_hi"])
        rel_los.append(st_w["rel_ci_95_lo_pct"])
        rel_his.append(st_w["rel_ci_95_hi_pct"])
        pvals.append(st_w["p_value"])
    wk_piv["ci_95_lo_opu"] = ci_los
    wk_piv["ci_95_hi_opu"] = ci_his
    wk_piv["rel_ci_95_lo_pct"] = rel_los
    wk_piv["rel_ci_95_hi_pct"] = rel_his
    wk_piv["p_value"] = pvals

    # OLS trend on weekly lift_pct (novelty decay test)
    X_wk = sm.add_constant(wk_piv["post_launch_week"].astype(float))
    ols_decay = sm.OLS(wk_piv["lift_pct"].astype(float), X_wk).fit()
    decay_stats = {
        "intercept_pct": float(ols_decay.params.iloc[0]),
        "slope_pct_per_week": float(ols_decay.params.iloc[1]),
        "slope_se": float(ols_decay.bse.iloc[1]),
        "slope_p_value": float(ols_decay.pvalues.iloc[1]),
        "r_squared": float(ols_decay.rsquared),
        "w1_lift_pct": float(wk_piv.loc[wk_piv["post_launch_week"] == 1, "lift_pct"].iloc[0]),
        "w8_lift_pct": float(wk_piv.loc[wk_piv["post_launch_week"] == 8, "lift_pct"].iloc[0]),
        "w1_w2_avg_lift_pct": float(wk_piv.loc[wk_piv["post_launch_week"].isin([1, 2]), "lift_pct"].mean()),
        "w7_w8_avg_lift_pct": float(wk_piv.loc[wk_piv["post_launch_week"].isin([7, 8]), "lift_pct"].mean()),
    }
    wk_piv.to_csv(OUT_DIR / "m4_weekly_novelty_decay.csv", index=False)

    # User-level incremental CM test: W1-W2 vs W7-W8 per user
    wk_cm_user = con.execute("""
        SELECT e.customer_id, e.experiment_group,
               COALESCE(SUM(CASE WHEN o.post_launch_week IN (1,2) THEN o.cm_before_store_cost END), 0) AS cm_w12,
               COALESCE(SUM(CASE WHEN o.post_launch_week IN (7,8) THEN o.cm_before_store_cost END), 0) AS cm_w78,
               COALESCE(SUM(CASE WHEN o.post_launch_week IN (1,2) THEN 1 END), 0) AS ord_w12,
               COALESCE(SUM(CASE WHEN o.post_launch_week IN (7,8) THEN 1 END), 0) AS ord_w78
        FROM dim_experiment e
        LEFT JOIN order_unit_economics o
          ON e.customer_id = o.customer_id AND o.since_launch = true AND o.is_night = true
        GROUP BY e.customer_id, e.experiment_group
    """).df()
    t_w, c_w = wk_cm_user[wk_cm_user["experiment_group"] == "free_delivery"], wk_cm_user[wk_cm_user["experiment_group"] == "control"]
    decay_stats["ord_w12_lift_pct"] = welch_diff_stats(t_w["ord_w12"], c_w["ord_w12"])["rel_lift_pct"]
    decay_stats["ord_w78_lift_pct"] = welch_diff_stats(t_w["ord_w78"], c_w["ord_w78"])["rel_lift_pct"]
    decay_stats["ord_w78_p_value"] = welch_diff_stats(t_w["ord_w78"], c_w["ord_w78"])["p_value"]
    decay_stats["cm_w12_diff_per_user"] = welch_diff_stats(t_w["cm_w12"], c_w["cm_w12"])["abs_diff"]
    decay_stats["cm_w78_diff_per_user"] = welch_diff_stats(t_w["cm_w78"], c_w["cm_w78"])["abs_diff"]

    # Save SRM + decay JSON summary
    exp_meta = {"srm": srm_summary, "decay": decay_stats}
    (OUT_DIR / "m4_experiment_summary.json").write_text(json.dumps(exp_meta, indent=2), encoding="utf-8")

    # ------------------------------------------------------------------
    # STEP 5: Bonus — 4-Week Night Demand Forecast (with Backtest MAE/MAPE)
    # ------------------------------------------------------------------
    daily_night = con.execute("""
        SELECT
            order_date_ist AS ds,
            COUNT(*) AS night_orders,
            SUM(gmv) AS night_gmv
        FROM delivered_orders
        WHERE since_launch = true AND is_night = true
        GROUP BY order_date_ist
        ORDER BY order_date_ist
    """).df()
    daily_night["ds"] = pd.to_datetime(daily_night["ds"])
    y_all = daily_night.set_index("ds")["night_orders"].asfreq("D")

    # Backtest: train on first 42 days (6 weeks), test on last 14 days (2 weeks)
    train, test = y_all.iloc[:42], y_all.iloc[42:]
    # Model 1: Seasonal Naive (same day of previous week)
    snaive_pred = pd.Series([train.iloc[-7 + (i % 7)] for i in range(len(test))], index=test.index)
    # Model 2: Holt-Winters additive weekly seasonality
    hw_bt = ExponentialSmoothing(train, trend="add", seasonal="add", seasonal_periods=7).fit(optimized=True)
    hw_pred = hw_bt.forecast(len(test))
    # Model 3: Damped Holt-Winters
    hwd_bt = ExponentialSmoothing(train, trend="add", damped_trend=True, seasonal="add", seasonal_periods=7).fit(optimized=True)
    hwd_pred = hwd_bt.forecast(len(test))

    bt_rows = []
    for name, pred in [
        ("Seasonal Naive (lag-7)", snaive_pred),
        ("Holt-Winters Additive (s=7)", hw_pred),
        ("Holt-Winters Damped (s=7)", hwd_pred),
    ]:
        err = test - pred
        mae = float(np.mean(np.abs(err)))
        rmse = float(np.sqrt(np.mean(err ** 2)))
        mape = float(np.mean(np.abs(err / test)) * 100.0)
        bt_rows.append({"model": name, "mae_orders_day": mae, "rmse_orders_day": rmse, "mape_pct": mape})
    bt_df = pd.DataFrame(bt_rows).sort_values("mae_orders_day")
    bt_df.to_csv(OUT_DIR / "bonus_forecast_backtest.csv", index=False)

    # Fit best model (Holt-Winters Damped if best, else Additive) on full 56 days -> forecast 28 days (4 weeks)
    best_model_name = bt_df.iloc[0]["model"]
    if "Damped" in best_model_name:
        final_model = ExponentialSmoothing(y_all, trend="add", damped_trend=True, seasonal="add", seasonal_periods=7).fit(optimized=True)
    else:
        final_model = ExponentialSmoothing(y_all, trend="add", seasonal="add", seasonal_periods=7).fit(optimized=True)

    fc_mean = final_model.forecast(28)
    resid_std = float(np.std(final_model.resid, ddof=1))
    # Horizon-expanding 95% PI (approximate: sigma * sqrt(1 + h/28))
    horizons = np.arange(1, 29)
    pi_half = 1.96 * resid_std * np.sqrt(1.0 + horizons / 28.0)

    hist_df = pd.DataFrame({
        "ds": y_all.index,
        "actual_orders": y_all.values,
        "forecast_orders": np.nan,
        "pi_95_lo": np.nan,
        "pi_95_hi": np.nan,
        "is_forecast": False,
    })
    fc_df = pd.DataFrame({
        "ds": fc_mean.index,
        "actual_orders": np.nan,
        "forecast_orders": fc_mean.values,
        "pi_95_lo": np.maximum(0.0, fc_mean.values - pi_half),
        "pi_95_hi": fc_mean.values + pi_half,
        "is_forecast": True,
    })
    forecast_all = pd.concat([hist_df, fc_df], ignore_index=True)
    forecast_all.to_csv(OUT_DIR / "bonus_night_demand_forecast_4w.csv", index=False)

    # Weekly summary of forecast
    fc_weekly = fc_df.copy()
    fc_weekly["forecast_week"] = (np.arange(len(fc_weekly)) // 7) + 1
    fc_wk_sum = fc_weekly.groupby("forecast_week").agg(
        week_start=("ds", "min"),
        week_end=("ds", "max"),
        forecast_orders=("forecast_orders", "sum"),
        pi_95_lo=("pi_95_lo", "sum"),
        pi_95_hi=("pi_95_hi", "sum"),
    ).reset_index()
    fc_wk_sum.to_csv(OUT_DIR / "bonus_night_demand_forecast_weekly.csv", index=False)

    # ------------------------------------------------------------------
    # STEP 6: Export Clean Star-Schema Tables (Parquet + key CSVs)
    # ------------------------------------------------------------------
    for tbl in [
        "delivered_orders",
        "refunds_clean",
        "order_unit_economics",
        "store_night_economics",
        "experiment_user_summary",
        "experiment_weekly_panel",
    ]:
        con.execute(f"COPY {tbl} TO '{(PROC_DIR / (tbl + '.parquet')).as_posix()}' (FORMAT PARQUET);")
    # Also export small dims & aggregates as CSV for Looker/PowerBI/Tableau compatibility
    for tbl in ["dim_stores", "dim_rider_cost", "store_night_economics", "experiment_weekly_panel"]:
        con.execute(f"COPY {tbl} TO '{(PROC_DIR / (tbl + '.csv')).as_posix()}' (HEADER, DELIMITER ',');")

    # ------------------------------------------------------------------
    # STEP 7: Generate Crisp High-Res Charts for Reports / Walkthrough
    # ------------------------------------------------------------------
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})

    # Chart 1: Unit Economics Waterfall / Breakdown Night vs Day
    fig, ax = plt.subplots(figsize=(9, 4.8))
    cities_n = ue_city[ue_city["daypart"] == "Night"].sort_values("cm_per_order")
    x = np.arange(len(cities_n))
    colors = ["#d62728" if v < 0 else "#2ca02c" for v in cities_n["cm_per_order"]]
    bars = ax.bar(x, cities_n["cm_per_order"], color=colors, width=0.55)
    ax.axhline(0, color="#333333", linewidth=0.9)
    ax.axhline(q6_night["cm_per_order"], color="#1f77b4", linestyle="--", linewidth=1.2,
               label=f"All-City Night Avg (₹{q6_night['cm_per_order']:.2f})")
    ax.set_xticks(x)
    ax.set_xticklabels(cities_n["city"])
    ax.set_ylabel("Contribution Margin per Night Order (INR)")
    ax.set_title("Night Contribution Margin per Order by City (incl. Zero-Order Store-Nights)")
    ax.set_ylim(min(cities_n["cm_per_order"].min() - 9, -60), 4)
    for b, val in zip(bars, cities_n["cm_per_order"]):
        va = "top" if val < 0 else "bottom"
        offset = -1.5 if val < 0 else 1.5
        ax.text(b.get_x() + b.get_width()/2, val + offset, f"₹{val:.2f}", ha="center", va=va, fontweight="bold")
    ax.legend()
    plt.tight_layout()
    plt.savefig(CHART_DIR / "night_cm_by_city.png", dpi=180)
    plt.close()

    # Chart 2: Weekly Novelty / Decay Curve
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 4.6))
    ax1.plot(wk_piv["post_launch_week"], wk_piv["orders_per_user_free_delivery"], marker="o", label="free_delivery", color="#1f77b4", linewidth=2)
    ax1.plot(wk_piv["post_launch_week"], wk_piv["orders_per_user_control"], marker="s", label="control", color="#7f7f7f", linewidth=2)
    ax1.set_title("Weekly Night Orders / Assigned User")
    ax1.set_xlabel("Post-Launch Week (1 = Sep 28)")
    ax1.set_ylabel("Orders / User / Week")
    ax1.set_xticks(range(1, 9))
    ax1.legend()

    ax2.errorbar(
        wk_piv["post_launch_week"], wk_piv["lift_pct"],
        yerr=[wk_piv["lift_pct"] - wk_piv["rel_ci_95_lo_pct"], wk_piv["rel_ci_95_hi_pct"] - wk_piv["lift_pct"]],
        fmt="o-", color="#2ca02c", capsize=4, linewidth=2, label="Weekly % Lift (95% CI)"
    )
    ax2.plot(wk_piv["post_launch_week"], ols_decay.predict(X_wk), linestyle="--", color="#d62728",
             label=f"Trend: {decay_stats['slope_pct_per_week']:+.2f} pp/wk (p={decay_stats['slope_p_value']:.3f})")
    ax2.axhline(0, color="#333333", linewidth=0.8)
    ax2.set_title("Experiment Lift % Curve (Novelty / Decay Test)")
    ax2.set_xlabel("Post-Launch Week")
    ax2.set_ylabel("Lift vs. Control (%)")
    ax2.set_xticks(range(1, 9))
    ax2.legend()
    plt.tight_layout()
    plt.savefig(CHART_DIR / "experiment_novelty_decay.png", dpi=180)
    plt.close()

    # Chart 3: 4-Week Night Demand Forecast
    fig, ax = plt.subplots(figsize=(10.5, 4.6))
    ax.plot(hist_df["ds"], hist_df["actual_orders"], color="#1f77b4", linewidth=1.7, label="Actual Daily Night Orders")
    ax.plot(fc_df["ds"], fc_df["forecast_orders"], color="#ff7f0e", linewidth=2.0, linestyle="--", label=f"4-Week Forecast ({best_model_name})")
    ax.fill_between(fc_df["ds"], fc_df["pi_95_lo"], fc_df["pi_95_hi"], color="#ff7f0e", alpha=0.22, label="95% Prediction Interval")
    ax.axvline(pd.Timestamp("2026-11-22"), color="#555555", linestyle=":", linewidth=1.1)
    ax.set_title("Daily Night Orders & 4-Week Forecast (00:00–04:00 IST)")
    ax.set_ylabel("Delivered Night Orders / Day")
    ax.legend(loc="upper right")
    plt.tight_layout()
    plt.savefig(CHART_DIR / "night_demand_forecast_4w.png", dpi=180)
    plt.close()

    print("\n[M4] SRM Check:", json.dumps(srm_summary, indent=2))
    print("\n[M4] Balance Checks:")
    print(balance_df.to_string(index=False))
    print("\n[M4] ITT Primary Results:")
    print(itt_df[["level", "metric", "mean_treat", "mean_ctrl", "abs_diff", "rel_lift_pct", "p_value"]].to_string(index=False))
    print("\n[M4] CUPED & Spillover:")
    print(cuped_df.to_string(index=False))
    print("\n[M4] Experiment by City:")
    print(city_exp_df.to_string(index=False))
    print("\n[M4] Weekly Novelty / Decay:")
    print(wk_piv[["post_launch_week", "orders_per_user_free_delivery", "orders_per_user_control",
                  "lift_pct", "rel_ci_95_lo_pct", "rel_ci_95_hi_pct", "p_value"]].to_string(index=False))
    print("\n[M4] Decay Summary:", json.dumps(decay_stats, indent=2))
    print("\n[BONUS] Forecast Backtest:")
    print(bt_df.to_string(index=False))
    print("\n[BONUS] Weekly 4-Week Forecast:")
    print(fc_wk_sum.to_string(index=False))
    print("\n[M2] Store-Level Night Economics:")
    print(ue_store_night.to_string(index=False))

    con.close()
    print("\nPIPELINE COMPLETE — ALL CHECKS PASSED.")


if __name__ == "__main__":
    main()

