-- 01_cleaning_audit.sql
-- Staging, canonicalization, timezone normalization (UTC -> IST), deduplication, and refund linkage.
-- DuckDB SQL dialect.

CREATE OR REPLACE TABLE raw_orders AS
SELECT *
FROM read_csv(
    'data/raw/orders.csv',
    header = true,
    types = {
        'order_id': 'VARCHAR',
        'customer_id': 'VARCHAR',
        'store_id': 'VARCHAR',
        'rider_id': 'VARCHAR',
        'city': 'VARCHAR',
        'created_at': 'VARCHAR',
        'source_system': 'VARCHAR',
        'status': 'VARCHAR',
        'gmv': 'DOUBLE',
        'discount': 'DOUBLE',
        'delivery_fee': 'DOUBLE',
        'promo_code': 'VARCHAR',
        'promised_minutes': 'INTEGER',
        'delivered_minutes': 'DOUBLE',
        'is_test': 'BOOLEAN'
    }
);

CREATE OR REPLACE TABLE dim_customers AS
SELECT * FROM read_csv_auto('data/raw/customers.csv');

CREATE OR REPLACE TABLE dim_stores AS
SELECT * FROM read_csv_auto('data/raw/stores.csv');

CREATE OR REPLACE TABLE dim_riders AS
SELECT * FROM read_csv_auto('data/raw/riders.csv');

CREATE OR REPLACE TABLE dim_experiment AS
SELECT * FROM read_csv_auto('data/raw/experiment_assignment.csv');

CREATE OR REPLACE TABLE dim_rider_cost AS
SELECT * FROM read_csv_auto('data/raw/cost_rider_by_hour.csv');

-- Stage and standardize raw orders without dropping rows yet
CREATE OR REPLACE TABLE stg_orders AS
SELECT
    order_id,
    customer_id,
    store_id,
    rider_id,
    city AS city_raw,
    CASE LOWER(TRIM(city))
        WHEN 'bengaluru' THEN 'Bengaluru'
        WHEN 'bangalore' THEN 'Bengaluru'
        WHEN 'blr' THEN 'Bengaluru'
        WHEN 'mumbai' THEN 'Mumbai'
        WHEN 'bombay' THEN 'Mumbai'
        WHEN 'gurugram' THEN 'Gurugram'
        WHEN 'gurgaon' THEN 'Gurugram'
        WHEN 'hyderabad' THEN 'Hyderabad'
        WHEN 'hyd' THEN 'Hyderabad'
        ELSE NULL
    END AS city,
    created_at AS created_at_raw,
    source_system,
    ENDS_WITH(created_at, 'Z') AS is_utc_raw,
    CASE
        WHEN ENDS_WITH(created_at, 'Z')
            THEN CAST(REPLACE(REPLACE(created_at, 'T', ' '), 'Z', '') AS TIMESTAMP) + INTERVAL 330 MINUTE
        ELSE CAST(created_at AS TIMESTAMP)
    END AS created_at_ist,
    status,
    gmv,
    discount,
    delivery_fee,
    COALESCE(NULLIF(TRIM(promo_code), ''), 'NONE') AS promo_code,
    promised_minutes,
    delivered_minutes,
    is_test
FROM raw_orders;

-- Deduplicate on order_id (deterministic: prefer native app IST row, then earliest timestamp)
CREATE OR REPLACE TABLE dedup_orders AS
SELECT * EXCLUDE (rn)
FROM (
    SELECT
        *,
        ROW_NUMBER() OVER (
            PARTITION BY order_id
            ORDER BY CASE WHEN source_system = 'app' THEN 0 ELSE 1 END,
                     created_at_ist,
                     city_raw
        ) AS rn
    FROM stg_orders
)
WHERE rn = 1;

-- Exclude test / QA orders (is_test = TRUE, all customer_id = 'C_TEST_QA')
CREATE OR REPLACE TABLE orders_clean_all AS
SELECT
    *,
    CAST(created_at_ist AS DATE) AS order_date_ist,
    EXTRACT('hour' FROM created_at_ist)::INTEGER AS order_hour_ist,
    (EXTRACT('hour' FROM created_at_ist) >= 0 AND EXTRACT('hour' FROM created_at_ist) < 4) AS is_night,
    (created_at_ist >= TIMESTAMP '2026-09-28 00:00:00') AS since_launch,
    (FLOOR(DATE_DIFF('day', DATE '2026-08-03', CAST(created_at_ist AS DATE)) / 7)::INTEGER + 1) AS week_num,
    CASE
        WHEN created_at_ist >= TIMESTAMP '2026-09-28 00:00:00'
            THEN (FLOOR(DATE_DIFF('day', DATE '2026-09-28', CAST(created_at_ist AS DATE)) / 7)::INTEGER + 1)
        ELSE NULL
    END AS post_launch_week
FROM dedup_orders
WHERE is_test = false;

-- Refund table linked cleanly by base_order_id (stripping '-R')
CREATE OR REPLACE TABLE refunds_clean AS
SELECT
    order_id AS refund_order_id,
    REGEXP_REPLACE(order_id, '-R$', '') AS base_order_id,
    created_at_ist AS refunded_at_ist,
    ABS(gmv) AS refund_gmv,
    city AS refund_city
FROM orders_clean_all
WHERE status = 'REFUNDED';

-- Cleaned delivered orders fact table joined with cohort-attributed refund amounts
CREATE OR REPLACE TABLE delivered_orders AS
SELECT
    o.order_id,
    o.customer_id,
    o.store_id,
    o.rider_id,
    o.city,
    o.created_at_ist,
    o.order_date_ist,
    o.order_hour_ist,
    o.is_night,
    o.since_launch,
    o.week_num,
    o.post_launch_week,
    o.source_system,
    o.is_utc_raw,
    o.gmv,
    o.discount,
    o.delivery_fee,
    o.promo_code,
    o.promised_minutes,
    o.delivered_minutes,
    (o.delivered_minutes <= o.promised_minutes) AS is_on_time,
    COALESCE(r.refund_gmv, 0.0) AS refund_gmv,
    (r.refund_gmv IS NOT NULL) AS is_refunded,
    r.refunded_at_ist,
    (o.gmv - COALESCE(r.refund_gmv, 0.0)) AS net_gmv,
    s.night_enabled,
    e.experiment_group,
    e.assigned_at
FROM orders_clean_all o
LEFT JOIN (
    SELECT
        base_order_id,
        SUM(refund_gmv) AS refund_gmv,
        MIN(refunded_at_ist) AS refunded_at_ist
    FROM refunds_clean
    GROUP BY base_order_id
) r
    ON o.order_id = r.base_order_id
LEFT JOIN dim_stores s
    ON o.store_id = s.store_id
LEFT JOIN dim_experiment e
    ON o.customer_id = e.customer_id
WHERE o.status = 'DELIVERED';

