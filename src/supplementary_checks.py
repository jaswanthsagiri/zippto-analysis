"""Supplementary analyses: breakeven, counterfactual store consolidation,
bootstrap 95% CIs, city-stratified ITT, repeat distribution, and tenure check."""

from pathlib import Path
import duckdb
import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parent.parent
con = duckdb.connect(str(ROOT / "data" / "processed" / "zippto.duckdb"), read_only=True)
OUT = ROOT / "outputs"

print("=== STORE-NIGHT ORDER COUNT MIN/MAX ===")
print(con.execute(
    "SELECT MIN(night_order_count) AS min_ord, MAX(night_order_count) AS max_ord, "
    "ROUND(AVG(night_order_count), 2) AS avg_ord, COUNT(*) AS store_nights "
    "FROM store_night_economics"
).df().to_string(index=False))

print("\n=== BREAKEVEN ORDERS/NIGHT BY GROUP ===")
grp = con.execute("""
    SELECT experiment_group, COUNT(*) AS orders,
           ROUND(AVG(gmv), 2) AS aov,
           ROUND(AVG(discount), 2) AS avg_disc,
           ROUND(AVG(delivery_fee), 2) AS avg_fee,
           ROUND(AVG(cm_before_store_cost), 4) AS var_cm_per_order,
           ROUND(2300.0 / AVG(cm_before_store_cost), 2) AS breakeven_orders_per_night
    FROM order_unit_economics WHERE since_launch AND is_night
    GROUP BY experiment_group
""").df()
print(grp.to_string(index=False))
grp.to_csv(OUT / "m2_breakeven_by_group.csv", index=False)

print("\n=== CITY COUNTERFACTUAL: END FREE DELIVERY (100% CONTROL PRICING) ===")
city_sn = con.execute("""
    SELECT city, COUNT(*) AS store_nights, SUM(night_order_count) AS orders,
           AVG(night_order_count) AS avg_orders_per_store_night,
           COUNT(DISTINCT store_id) AS stores
    FROM store_night_economics GROUP BY city
""").df()
city_ctrl = con.execute("""
    SELECT city, AVG(cm_before_store_cost) AS ctrl_var_cm,
           COUNT(*) AS ctrl_orders
    FROM order_unit_economics WHERE since_launch AND is_night AND experiment_group='control'
    GROUP BY city
""").df()
c_users = con.execute("""
    SELECT c.city,
           SUM(CASE WHEN e.experiment_group='control' THEN 1 ELSE 0 END) AS ctrl_users,
           COUNT(*) AS total_users
    FROM dim_customers c JOIN dim_experiment e ON c.customer_id = e.customer_id
    GROUP BY c.city
""").df()
m = city_sn.merge(city_ctrl, on="city").merge(c_users, on="city")
m["ctrl_orders_scaled"] = m["ctrl_orders"] * (m["total_users"] / m["ctrl_users"])
m["ctrl_orders_per_store_night"] = m["ctrl_orders_scaled"] / m["store_nights"]
m["ctrl_cm_per_order_4_stores"] = m["ctrl_var_cm"] - 2300.0 / m["ctrl_orders_per_store_night"]
m["ctrl_total_cm_8w_4_stores"] = m["ctrl_orders_scaled"] * m["ctrl_cm_per_order_4_stores"]
m["ctrl_total_cm_8w_2_stores"] = m["ctrl_orders_scaled"] * m["ctrl_var_cm"] - (2300.0 * 2 * 56)
m["ctrl_cm_per_order_2_stores"] = m["ctrl_total_cm_8w_2_stores"] / m["ctrl_orders_scaled"]
print(m[[
    "city", "avg_orders_per_store_night", "ctrl_var_cm", "ctrl_orders_per_store_night",
    "ctrl_cm_per_order_4_stores", "ctrl_total_cm_8w_4_stores",
    "ctrl_cm_per_order_2_stores", "ctrl_total_cm_8w_2_stores"
]].round(2).to_string(index=False))
m.to_csv(OUT / "m2_city_counterfactuals.csv", index=False)

# Target scenario: Keep 4 stores in Bengaluru & Mumbai at Rs 25 fee; consolidate Hyd & Gur 4->2 stores at Rs 25 fee
actual_total = con.execute("""
    SELECT SUM(night_cm_total) FROM store_night_economics
""").fetchone()[0]
all_ctrl_4s = m["ctrl_total_cm_8w_4_stores"].sum()
target_bm4_hg2 = (
    m.loc[m["city"].isin(["Bengaluru", "Mumbai"]), "ctrl_total_cm_8w_4_stores"].sum()
    + m.loc[m["city"].isin(["Hyderabad", "Gurugram"]), "ctrl_total_cm_8w_2_stores"].sum()
)
target_bm4_only = m.loc[m["city"].isin(["Bengaluru", "Mumbai"]), "ctrl_total_cm_8w_4_stores"].sum()
print(f"\n8-week Night CM scenarios:")
print(f"  Actual (50/50 exp, 16 stores):            ₹{actual_total:,.2f} (annualized: ₹{actual_total*6.5:,.0f})")
print(f"  End free delivery (16 stores, ₹25 fee):   ₹{all_ctrl_4s:,.2f} (annualized: ₹{all_ctrl_4s*6.5:,.0f})")
print(f"  End FD + Hyd/Gur 4->2 stores (12 stores): ₹{target_bm4_hg2:,.2f} (annualized: ₹{target_bm4_hg2*6.5:,.0f})")
print(f"  End FD + Bengaluru & Mumbai only (8 str): ₹{target_bm4_only:,.2f} (annualized: ₹{target_bm4_only*6.5:,.0f})")

print("\n=== REPEAT ORDER DISTRIBUTION (NIGHT, SINCE LAUNCH) ===")
rep = con.execute("""
    WITH cn AS (SELECT customer_id, COUNT(*) AS n FROM delivered_orders WHERE since_launch AND is_night GROUP BY 1)
    SELECT CASE WHEN n=1 THEN '1' WHEN n=2 THEN '2' WHEN n=3 THEN '3' WHEN n BETWEEN 4 AND 5 THEN '4-5' ELSE '6+' END AS bucket,
           COUNT(*) AS customers, ROUND(100.0*COUNT(*)/SUM(COUNT(*)) OVER(), 2) AS pct
    FROM cn GROUP BY 1 ORDER BY MIN(n)
""").df()
print(rep.to_string(index=False))

print("\n=== BOOTSTRAP 95% CI (2,000 REPS) ===")
exp = con.execute(
    "SELECT experiment_group, post_night_orders, post_night_cm_before_store, city, signup_date "
    "FROM experiment_user_summary"
).df()
rng = np.random.default_rng(42)
t_o = exp.loc[exp["experiment_group"] == "free_delivery", "post_night_orders"].values
c_o = exp.loc[exp["experiment_group"] == "control", "post_night_orders"].values
t_cm = exp.loc[exp["experiment_group"] == "free_delivery", "post_night_cm_before_store"].values
c_cm = exp.loc[exp["experiment_group"] == "control", "post_night_cm_before_store"].values
diffs_o, diffs_lift, diffs_cm = [], [], []
for _ in range(2000):
    bt_o = rng.choice(t_o, len(t_o), replace=True).mean()
    bc_o = rng.choice(c_o, len(c_o), replace=True).mean()
    bt_cm = rng.choice(t_cm, len(t_cm), replace=True).mean()
    bc_cm = rng.choice(c_cm, len(c_cm), replace=True).mean()
    diffs_o.append(bt_o - bc_o)
    diffs_lift.append(100.0 * (bt_o - bc_o) / bc_o)
    diffs_cm.append(bt_cm - bc_cm)
print(f"  Orders/user diff 95% boot CI: [{np.percentile(diffs_o, 2.5):.4f}, {np.percentile(diffs_o, 97.5):.4f}]")
print(f"  Orders/user % lift 95% boot CI: [{np.percentile(diffs_lift, 2.5):.2f}%, {np.percentile(diffs_lift, 97.5):.2f}%]")
print(f"  CM before store/user diff 95% boot CI: [₹{np.percentile(diffs_cm, 2.5):.2f}, ₹{np.percentile(diffs_cm, 97.5):.2f}]")

print("\n=== CITY-STRATIFIED ITT ORDERS/USER ===")
w_diff, w_var = 0.0, 0.0
for city, g in exp.groupby("city"):
    w = len(g) / len(exp)
    gt = g.loc[g["experiment_group"] == "free_delivery", "post_night_orders"].values
    gc = g.loc[g["experiment_group"] == "control", "post_night_orders"].values
    w_diff += w * (gt.mean() - gc.mean())
    w_var += (w ** 2) * (gt.var(ddof=1) / len(gt) + gc.var(ddof=1) / len(gc))
se = np.sqrt(w_var)
z = w_diff / se
print(f"  Stratified diff: {w_diff:.5f}, SE: {se:.5f}, 95% CI: [{w_diff-1.96*se:.5f}, {w_diff+1.96*se:.5f}], p={2*stats.norm.sf(abs(z)):.3e}")

print("\n=== SIGNUP TENURE CORRELATION WITH NIGHT ORDERS ===")
exp["days"] = (pd.to_datetime(exp["signup_date"]) - pd.Timestamp("2025-06-30")).dt.days
r_val, p_val = stats.pearsonr(exp["days"], exp["post_night_orders"])
print(f"  Pearson r = {r_val:.5f}, p = {p_val:.4f}")

print("\n=== NIGHT ORDER HOURLY SHARE & CM BEFORE STORE BY HOUR ===")
hr = con.execute("""
    SELECT order_hour_ist, COUNT(*) AS orders,
           ROUND(100.0*COUNT(*)/SUM(COUNT(*)) OVER(), 2) AS pct_of_night,
           ROUND(AVG(gmv), 2) AS aov,
           ROUND(AVG(cm_before_store_cost), 2) AS cm_before_store
    FROM order_unit_economics WHERE since_launch AND is_night
    GROUP BY order_hour_ist ORDER BY order_hour_ist
""").df()
print(hr.to_string(index=False))

print("\n=== WHAT IF NAIVE ANALYST DID NOT CONVERT UTC TO IST? ===")
naive = con.execute("""
    SELECT COUNT(*) AS naive_night_orders
    FROM stg_orders
    WHERE is_test = false AND status = 'DELIVERED'
      AND CAST(REPLACE(REPLACE(created_at_raw, 'T', ' '), 'Z', '') AS TIMESTAMP) >= TIMESTAMP '2026-09-28 00:00:00'
      AND EXTRACT('hour' FROM CAST(REPLACE(REPLACE(created_at_raw, 'T', ' '), 'Z', '') AS TIMESTAMP)) < 4
""").fetchone()[0]
print(f"  Naive (no UTC->IST conversion, no dedup) night orders: {naive:,} vs True cleaned: 29,343")

con.close()

