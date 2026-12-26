-- 03_business_questions.sql
-- Exact DuckDB SQL queries backing Q1 through Q12 in outputs/answers_table.csv.

-- Q1: Delivered orders after cleaning (all 16 weeks)
SELECT COUNT(*) AS delivered_orders_all_16w
FROM delivered_orders;

-- Q2: Net GMV (GMV minus refunds) by city since launch, ranked
SELECT
    city,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(SUM(refund_gmv), 2) AS refunded_gmv,
    ROUND(SUM(gmv - refund_gmv), 2) AS net_gmv,
    RANK() OVER (ORDER BY SUM(gmv - refund_gmv) DESC) AS city_rank
FROM delivered_orders
WHERE since_launch = true
GROUP BY city
ORDER BY net_gmv DESC;

-- Q3: Night order share % since launch
SELECT
    COUNT(*) FILTER (WHERE is_night) AS night_orders,
    COUNT(*) AS total_orders,
    ROUND(100.0 * COUNT(*) FILTER (WHERE is_night) / COUNT(*), 4) AS night_order_share_pct
FROM delivered_orders
WHERE since_launch = true;

-- Q4: AOV (GMV) Night vs. Day since launch
SELECT
    CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS daypart,
    COUNT(*) AS orders,
    ROUND(AVG(gmv), 2) AS aov_gmv,
    ROUND(AVG(gmv - discount), 2) AS aov_after_discount,
    ROUND(AVG(gmv - refund_gmv), 2) AS net_aov
FROM delivered_orders
WHERE since_launch = true
GROUP BY is_night
ORDER BY is_night DESC;

-- Q5: On-time % Night vs. Day since launch
SELECT
    CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS daypart,
    COUNT(*) FILTER (WHERE is_on_time) AS on_time_orders,
    COUNT(*) AS total_orders,
    ROUND(100.0 * COUNT(*) FILTER (WHERE is_on_time) / COUNT(*), 4) AS on_time_pct
FROM delivered_orders
WHERE since_launch = true
GROUP BY is_night
ORDER BY is_night DESC;

-- Q6: Contribution margin per order Night vs. Day since launch (including zero-order store-nights)
WITH order_agg AS (
    SELECT
        is_night,
        COUNT(*) AS orders,
        SUM(net_revenue) AS net_revenue,
        SUM(rider_cost_per_order) AS rider_cost,
        SUM(packaging_cost_per_order) AS packaging_cost,
        SUM(cm_before_store_cost) AS cm_before_store_cost
    FROM order_unit_economics
    WHERE since_launch = true
    GROUP BY is_night
),
store_cost AS (
    SELECT SUM(night_store_cost_inr) AS total_night_store_cost
    FROM store_nights
)
SELECT
    CASE WHEN o.is_night THEN 'Night' ELSE 'Day' END AS daypart,
    o.orders,
    ROUND(o.cm_before_store_cost, 2) AS cm_before_store_cost,
    ROUND(CASE WHEN o.is_night THEN sc.total_night_store_cost ELSE 0.0 END, 2) AS night_store_cost,
    ROUND(o.cm_before_store_cost - CASE WHEN o.is_night THEN sc.total_night_store_cost ELSE 0.0 END, 2) AS total_cm,
    ROUND((o.cm_before_store_cost - CASE WHEN o.is_night THEN sc.total_night_store_cost ELSE 0.0 END) / o.orders, 4) AS cm_per_order
FROM order_agg o
CROSS JOIN store_cost sc
ORDER BY o.is_night DESC;

-- Q7: City with most negative contribution margin per night order
WITH city_orders AS (
    SELECT
        city,
        COUNT(*) AS night_orders,
        SUM(cm_before_store_cost) AS cm_before_store_cost
    FROM order_unit_economics
    WHERE is_night = true AND since_launch = true
    GROUP BY city
),
city_store_cost AS (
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
    o.night_orders,
    s.store_nights,
    s.zero_order_store_nights,
    ROUND(o.cm_before_store_cost - s.total_night_store_cost, 2) AS total_night_cm,
    ROUND((o.cm_before_store_cost - s.total_night_store_cost) / o.night_orders, 4) AS night_cm_per_order
FROM city_orders o
JOIN city_store_cost s ON o.city = s.city
ORDER BY night_cm_per_order ASC;

-- Q8: Night repeat rate (% of night customers with >= 2 night orders since launch)
WITH cust_night AS (
    SELECT
        customer_id,
        COUNT(*) AS night_orders
    FROM delivered_orders
    WHERE is_night = true AND since_launch = true
    GROUP BY customer_id
)
SELECT
    COUNT(*) FILTER (WHERE night_orders >= 2) AS repeat_customers,
    COUNT(*) AS total_night_customers,
    ROUND(100.0 * COUNT(*) FILTER (WHERE night_orders >= 2) / COUNT(*), 4) AS night_repeat_rate_pct
FROM cust_night;

-- Q9: Refund rate (refunded GMV / GMV %) Night vs. Day since launch (cohort-attributed to parent order)
SELECT
    CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS daypart,
    ROUND(SUM(refund_gmv), 2) AS refunded_gmv,
    ROUND(SUM(gmv), 2) AS gross_gmv,
    ROUND(100.0 * SUM(refund_gmv) / SUM(gmv), 4) AS refund_rate_pct
FROM delivered_orders
WHERE since_launch = true
GROUP BY is_night
ORDER BY is_night DESC;

-- Q10: Duplicate order rows removed (all raw order_ids)
SELECT
    (SELECT COUNT(*) FROM raw_orders) - (SELECT COUNT(*) FROM dedup_orders) AS duplicate_order_rows_removed;

-- Q11: Raw rows with timestamps stamped in UTC
SELECT COUNT(*) AS raw_rows_utc
FROM stg_orders
WHERE is_utc_raw = true;

-- Q12: Experiment night orders per assigned user (free_delivery vs control) since launch + % lift
WITH user_night AS (
    SELECT
        e.customer_id,
        e.experiment_group,
        COALESCE(n.night_orders, 0) AS night_orders
    FROM dim_experiment e
    LEFT JOIN (
        SELECT customer_id, COUNT(*) AS night_orders
        FROM delivered_orders
        WHERE is_night = true AND since_launch = true
        GROUP BY customer_id
    ) n ON e.customer_id = n.customer_id
),
grp AS (
    SELECT
        experiment_group,
        COUNT(*) AS assigned_users,
        SUM(night_orders) AS night_orders,
        SUM(night_orders)::DOUBLE / COUNT(*) AS orders_per_user
    FROM user_night
    GROUP BY experiment_group
)
SELECT
    t.assigned_users AS treatment_users,
    t.night_orders AS treatment_night_orders,
    ROUND(t.orders_per_user, 6) AS treatment_orders_per_user,
    c.assigned_users AS control_users,
    c.night_orders AS control_night_orders,
    ROUND(c.orders_per_user, 6) AS control_orders_per_user,
    ROUND(100.0 * (t.orders_per_user - c.orders_per_user) / c.orders_per_user, 4) AS lift_pct
FROM grp t
JOIN grp c
    ON t.experiment_group = 'free_delivery'
   AND c.experiment_group = 'control';

