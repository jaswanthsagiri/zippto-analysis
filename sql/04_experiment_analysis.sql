-- 04_experiment_analysis.sql
-- User-level experiment table combining assignment, city, pre-period covariates (Weeks 1-8),
-- post-launch night outcomes (Weeks 9-16), and post-launch day spillover outcomes.

CREATE OR REPLACE TABLE experiment_user_summary AS
WITH pre_day AS (
    SELECT
        customer_id,
        COUNT(*) AS pre_day_orders,
        SUM(gmv) AS pre_day_gmv,
        SUM(cm_before_store_cost) AS pre_day_cm
    FROM order_unit_economics
    WHERE since_launch = false
    GROUP BY customer_id
),
post_night AS (
    SELECT
        customer_id,
        COUNT(*) AS post_night_orders,
        SUM(gmv) AS post_night_gmv,
        SUM(discount) AS post_night_discount,
        SUM(delivery_fee) AS post_night_delivery_fee,
        SUM(refund_gmv) AS post_night_refund_gmv,
        SUM(net_revenue) AS post_night_net_revenue,
        SUM(cm_before_store_cost) AS post_night_cm_before_store,
        SUM(cm_after_active_store_cost) AS post_night_cm_after_active_store
    FROM order_unit_economics
    WHERE since_launch = true AND is_night = true
    GROUP BY customer_id
),
post_day AS (
    SELECT
        customer_id,
        COUNT(*) AS post_day_orders,
        SUM(gmv) AS post_day_gmv,
        SUM(cm_before_store_cost) AS post_day_cm
    FROM order_unit_economics
    WHERE since_launch = true AND is_night = false
    GROUP BY customer_id
)
SELECT
    e.customer_id,
    e.experiment_group,
    e.assigned_at,
    c.city,
    c.signup_date,
    COALESCE(pd.pre_day_orders, 0)::INTEGER AS pre_day_orders,
    COALESCE(pd.pre_day_gmv, 0.0) AS pre_day_gmv,
    COALESCE(pd.pre_day_cm, 0.0) AS pre_day_cm,
    COALESCE(pn.post_night_orders, 0)::INTEGER AS post_night_orders,
    (COALESCE(pn.post_night_orders, 0) > 0)::INTEGER AS post_night_converted,
    COALESCE(pn.post_night_gmv, 0.0) AS post_night_gmv,
    COALESCE(pn.post_night_discount, 0.0) AS post_night_discount,
    COALESCE(pn.post_night_delivery_fee, 0.0) AS post_night_delivery_fee,
    COALESCE(pn.post_night_refund_gmv, 0.0) AS post_night_refund_gmv,
    COALESCE(pn.post_night_net_revenue, 0.0) AS post_night_net_revenue,
    COALESCE(pn.post_night_cm_before_store, 0.0) AS post_night_cm_before_store,
    COALESCE(pn.post_night_cm_after_active_store, 0.0) AS post_night_cm_after_active_store,
    COALESCE(pdy.post_day_orders, 0)::INTEGER AS post_day_orders,
    COALESCE(pdy.post_day_gmv, 0.0) AS post_day_gmv,
    COALESCE(pdy.post_day_cm, 0.0) AS post_day_cm
FROM dim_experiment e
JOIN dim_customers c
    ON e.customer_id = c.customer_id
LEFT JOIN pre_day pd
    ON e.customer_id = pd.customer_id
LEFT JOIN post_night pn
    ON e.customer_id = pn.customer_id
LEFT JOIN post_day pdy
    ON e.customer_id = pdy.customer_id;

-- Weekly experiment panel for novelty / decay curve (post-launch weeks 1..8)
CREATE OR REPLACE TABLE experiment_weekly_panel AS
WITH grp_sizes AS (
    SELECT experiment_group, COUNT(*) AS assigned_users
    FROM dim_experiment
    GROUP BY experiment_group
),
wk_agg AS (
    SELECT
        post_launch_week,
        experiment_group,
        COUNT(*) AS night_orders,
        COUNT(DISTINCT customer_id) AS unique_night_buyers,
        SUM(gmv) AS night_gmv,
        SUM(cm_before_store_cost) AS night_cm_before_store,
        SUM(cm_after_active_store_cost) AS night_cm_after_active_store,
        MIN(order_date_ist) AS week_start,
        MAX(order_date_ist) AS week_end
    FROM order_unit_economics
    WHERE since_launch = true AND is_night = true
    GROUP BY post_launch_week, experiment_group
)
SELECT
    w.post_launch_week,
    w.week_start,
    w.week_end,
    w.experiment_group,
    g.assigned_users,
    w.night_orders,
    w.unique_night_buyers,
    w.night_orders::DOUBLE / g.assigned_users AS orders_per_user,
    w.unique_night_buyers::DOUBLE / g.assigned_users AS buyer_rate,
    w.night_gmv / g.assigned_users AS gmv_per_user,
    w.night_cm_before_store / g.assigned_users AS cm_before_store_per_user,
    w.night_cm_before_store / w.night_orders AS cm_before_store_per_order,
    w.night_cm_after_active_store / w.night_orders AS cm_after_active_store_per_order
FROM wk_agg w
JOIN grp_sizes g
    ON w.experiment_group = g.experiment_group
ORDER BY w.post_launch_week, w.experiment_group;

