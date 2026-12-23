-- ============================================================================
-- Zippto Night Owl — Detailed Unit Economics Queries (05_unit_economics.sql)
-- ============================================================================
-- Dialect: PostgreSQL 15+ (canonical BOOLEAN literals: TRUE / FALSE).
-- All fixed store-night costs reconcile to fact_store_nights (including zero-order nights).
-- ============================================================================

-- 1. Hourly contribution margin (post-launch)
SELECT
    order_hour,
    hour_band,
    CASE WHEN is_night_order = TRUE THEN 'Night' ELSE 'Day' END AS day_or_night,
    COUNT(*)                                          AS orders,
    ROUND(AVG(gmv)::NUMERIC, 2)                       AS avg_gmv_inr,
    ROUND(AVG(discount)::NUMERIC, 2)                  AS avg_discount_inr,
    ROUND(AVG(delivery_fee)::NUMERIC, 2)              AS avg_delivery_fee_inr,
    ROUND(AVG(net_revenue_inr)::NUMERIC, 2)           AS avg_net_revenue_inr,
    ROUND(AVG(rider_cost_inr)::NUMERIC, 2)            AS avg_rider_cost_inr,
    ROUND(AVG(packaging_cost_inr)::NUMERIC, 2)        AS avg_packaging_cost_inr,
    ROUND(AVG(night_store_cost_alloc_inr)::NUMERIC, 2) AS avg_night_store_cost_inr,
    ROUND(AVG(contribution_margin_inr)::NUMERIC, 2)   AS avg_cm_per_order_inr,
    ROUND(SUM(contribution_margin_inr)::NUMERIC, 2)   AS total_cm_inr,
    ROUND((100.0 * SUM(CASE WHEN contribution_margin_inr > 0 THEN 1 ELSE 0 END) / COUNT(*))::NUMERIC, 2) AS pct_profitable_orders
FROM fact_delivered_orders
WHERE is_since_launch = TRUE
GROUP BY order_hour, hour_band, is_night_order
ORDER BY order_hour;

-- 2. Store-night utilization summary (explicitly audits zero-order nights)
SELECT
    city,
    COUNT(*)                                                       AS total_store_nights,
    SUM(CASE WHEN is_zero_order_night = TRUE THEN 1 ELSE 0 END)    AS zero_order_store_nights,
    SUM(night_orders)                                              AS total_night_orders,
    ROUND(AVG(night_orders)::NUMERIC, 2)                           AS avg_orders_per_store_night,
    ROUND(SUM(store_night_cost_inr)::NUMERIC, 2)                   AS total_store_night_cost_inr,
    ROUND(SUM(unused_store_night_cost_inr)::NUMERIC, 2)            AS unused_cost_inr
FROM fact_store_nights
GROUP BY city
ORDER BY avg_orders_per_store_night ASC;

-- 3. Weekly night contribution margin trend (joins full fact_store_nights cost per week)
WITH weekly_orders AS (
    SELECT
        week_number,
        COUNT(*)                 AS night_orders,
        SUM(net_revenue_inr)     AS net_revenue_inr,
        SUM(rider_cost_inr)      AS rider_cost_inr,
        SUM(packaging_cost_inr)  AS packaging_cost_inr
    FROM fact_delivered_orders
    WHERE is_since_launch = TRUE AND is_night_order = TRUE
    GROUP BY week_number
),
weekly_store_cost AS (
    SELECT
        week_number,
        SUM(store_night_cost_inr)        AS night_store_cost_inr,
        SUM(unused_store_night_cost_inr) AS unused_store_cost_inr
    FROM fact_store_nights
    GROUP BY week_number
)
SELECT
    s.week_number,
    COALESCE(o.night_orders, 0)                                     AS night_orders,
    ROUND(COALESCE(o.net_revenue_inr, 0)::NUMERIC, 2)               AS net_revenue_inr,
    ROUND(COALESCE(o.rider_cost_inr, 0)::NUMERIC, 2)                AS rider_cost_inr,
    ROUND(COALESCE(o.packaging_cost_inr, 0)::NUMERIC, 2)            AS packaging_cost_inr,
    ROUND(s.night_store_cost_inr::NUMERIC, 2)                       AS night_store_cost_inr,
    ROUND(s.unused_store_cost_inr::NUMERIC, 2)                      AS unused_store_cost_inr,
    ROUND((COALESCE(o.net_revenue_inr, 0) - COALESCE(o.rider_cost_inr, 0) - COALESCE(o.packaging_cost_inr, 0) - s.night_store_cost_inr)::NUMERIC, 2) AS total_cm_inr,
    ROUND(((COALESCE(o.net_revenue_inr, 0) - COALESCE(o.rider_cost_inr, 0) - COALESCE(o.packaging_cost_inr, 0) - s.night_store_cost_inr) / NULLIF(o.night_orders, 0))::NUMERIC, 2) AS avg_cm_per_order_inr
FROM weekly_store_cost s
LEFT JOIN weekly_orders o ON o.week_number = s.week_number
ORDER BY s.week_number;

-- 4. City x Hour Band unit economics matrix (post-launch)
SELECT
    city,
    hour_band,
    COUNT(*)                                        AS orders,
    ROUND(AVG(net_revenue_inr)::NUMERIC, 2)         AS avg_net_revenue_inr,
    ROUND(AVG(contribution_margin_inr)::NUMERIC, 2) AS avg_cm_per_order_inr,
    ROUND(SUM(contribution_margin_inr)::NUMERIC, 2) AS total_cm_inr
FROM fact_delivered_orders
WHERE is_since_launch = TRUE
GROUP BY city, hour_band
ORDER BY city, hour_band;
