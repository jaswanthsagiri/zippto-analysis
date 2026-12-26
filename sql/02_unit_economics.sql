-- 02_unit_economics.sql
-- Order-level and store-night-level contribution margin model.
-- Cost assumptions loaded from cost_sheet.json and cost_rider_by_hour.csv:
--   gross_margin_on_goods = 0.22
--   packaging_cost_per_order = 7.0 INR
--   night_store_cost_per_store_per_night_inr = 2300.0 INR
--   Net revenue = 0.22 * (GMV - discount) + delivery_fee
--   CM before night store cost = net_revenue - rider_cost_per_order - packaging_cost_per_order
--   Zero-order store-nights are explicitly modeled in store_nights (16 stores x 56 nights = 896 store-nights).

CREATE OR REPLACE TABLE store_nights AS
WITH nights AS (
    SELECT CAST(d AS DATE) AS night_date
    FROM generate_series(DATE '2026-09-28', DATE '2026-11-22', INTERVAL 1 DAY) AS t(d)
),
night_orders AS (
    SELECT
        store_id,
        order_date_ist AS night_date,
        COUNT(*) AS night_order_count,
        SUM(gmv) AS night_gmv,
        SUM(discount) AS night_discount,
        SUM(delivery_fee) AS night_delivery_fee,
        SUM(refund_gmv) AS night_refund_gmv
    FROM delivered_orders
    WHERE is_night = true
      AND since_launch = true
    GROUP BY store_id, order_date_ist
)
SELECT
    s.store_id,
    s.city,
    n.night_date,
    COALESCE(no.night_order_count, 0)::INTEGER AS night_order_count,
    (COALESCE(no.night_order_count, 0) = 0) AS is_zero_order_night,
    2300.0 AS night_store_cost_inr,
    CASE
        WHEN COALESCE(no.night_order_count, 0) > 0
            THEN 2300.0 / no.night_order_count
        ELSE NULL
    END AS allocated_store_cost_per_order,
    CASE
        WHEN COALESCE(no.night_order_count, 0) = 0 THEN 2300.0
        ELSE 0.0
    END AS unallocated_zero_order_cost_inr,
    COALESCE(no.night_gmv, 0.0) AS night_gmv,
    COALESCE(no.night_discount, 0.0) AS night_discount,
    COALESCE(no.night_delivery_fee, 0.0) AS night_delivery_fee,
    COALESCE(no.night_refund_gmv, 0.0) AS night_refund_gmv
FROM dim_stores s
CROSS JOIN nights n
LEFT JOIN night_orders no
    ON s.store_id = no.store_id
   AND n.night_date = no.night_date
WHERE s.night_enabled = true;

CREATE OR REPLACE TABLE order_unit_economics AS
SELECT
    d.*,
    rc.rider_cost_per_order,
    7.0 AS packaging_cost_per_order,
    -- Cost sheet formula: 22% of (GMV - discount) + delivery fee
    0.22 * (d.gmv - d.discount) AS gross_margin_goods,
    0.22 * (d.gmv - d.discount) + d.delivery_fee AS net_revenue,
    (0.22 * (d.gmv - d.discount) + d.delivery_fee)
        - rc.rider_cost_per_order
        - 7.0 AS cm_before_store_cost,
    CASE
        WHEN d.is_night = true AND d.since_launch = true
            THEN COALESCE(sn.allocated_store_cost_per_order, 0.0)
        ELSE 0.0
    END AS allocated_night_store_cost,
    (0.22 * (d.gmv - d.discount) + d.delivery_fee)
        - rc.rider_cost_per_order
        - 7.0
        - CASE
            WHEN d.is_night = true AND d.since_launch = true
                THEN COALESCE(sn.allocated_store_cost_per_order, 0.0)
            ELSE 0.0
          END AS cm_after_active_store_cost,
    -- Sensitivity: deducting 22% margin reversal on refunded GMV
    (0.22 * (d.gmv - d.discount - d.refund_gmv) + d.delivery_fee)
        - rc.rider_cost_per_order
        - 7.0
        - CASE
            WHEN d.is_night = true AND d.since_launch = true
                THEN COALESCE(sn.allocated_store_cost_per_order, 0.0)
            ELSE 0.0
          END AS cm_after_refund_adj_active_store_cost,
    CASE
        WHEN d.order_hour_ist BETWEEN 0 AND 3 THEN '00-03 (Night)'
        WHEN d.order_hour_ist BETWEEN 6 AND 11 THEN '06-11 (Morning)'
        WHEN d.order_hour_ist BETWEEN 12 AND 16 THEN '12-16 (Afternoon)'
        WHEN d.order_hour_ist BETWEEN 17 AND 21 THEN '17-21 (Evening Peak)'
        WHEN d.order_hour_ist BETWEEN 22 AND 23 THEN '22-23 (Late Evening)'
        ELSE '04-05 (Closed)'
    END AS hour_band
FROM delivered_orders d
LEFT JOIN dim_rider_cost rc
    ON d.order_hour_ist = rc.hour
LEFT JOIN store_nights sn
    ON d.store_id = sn.store_id
   AND d.order_date_ist = sn.night_date
   AND d.is_night = true
   AND d.since_launch = true;

-- Enrich store_nights with store-night contribution margin
CREATE OR REPLACE TABLE store_night_economics AS
SELECT
    sn.*,
    COALESCE(oe.net_revenue, 0.0) AS night_net_revenue,
    COALESCE(oe.rider_cost, 0.0) AS night_rider_cost,
    COALESCE(oe.packaging_cost, 0.0) AS night_packaging_cost,
    COALESCE(oe.cm_before_store_cost, 0.0) AS night_cm_before_store_cost,
    COALESCE(oe.cm_before_store_cost, 0.0) - sn.night_store_cost_inr AS night_cm_total
FROM store_nights sn
LEFT JOIN (
    SELECT
        store_id,
        order_date_ist AS night_date,
        SUM(net_revenue) AS net_revenue,
        SUM(rider_cost_per_order) AS rider_cost,
        SUM(packaging_cost_per_order) AS packaging_cost,
        SUM(cm_before_store_cost) AS cm_before_store_cost
    FROM order_unit_economics
    WHERE is_night = true AND since_launch = true
    GROUP BY store_id, order_date_ist
) oe
    ON sn.store_id = oe.store_id
   AND sn.night_date = oe.night_date;

