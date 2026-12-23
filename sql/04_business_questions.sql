-- ============================================================================
-- Zippto Night Owl — The 12 Business Questions (04_business_questions.sql)
-- ============================================================================
-- Dialect: PostgreSQL 15+ (canonical BOOLEAN literals: TRUE / FALSE).
-- All aggregate store-night fixed costs come directly from fact_store_nights,
-- which explicitly preserves zero-order store-nights.
-- Note: src/db.py automatically adapts TRUE/FALSE when running on SQLite fallback.
-- ============================================================================

-- Q1: How many delivered orders are there after cleaning (all 16 weeks)?
SELECT COUNT(*) AS delivered_orders_all_16_weeks
FROM fact_delivered_orders;

-- Q2: Net GMV (GMV minus refunds) by city since launch, ranked highest to lowest
SELECT
    city,
    COUNT(*)                                   AS delivered_orders,
    ROUND(SUM(gmv)::NUMERIC, 2)                AS gross_gmv_inr,
    ROUND(SUM(refund_amount_inr)::NUMERIC, 2)  AS refunded_gmv_inr,
    ROUND(SUM(net_gmv)::NUMERIC, 2)            AS net_gmv_inr,
    RANK() OVER (ORDER BY SUM(net_gmv) DESC)   AS gmv_rank
FROM fact_delivered_orders
WHERE is_since_launch = TRUE
GROUP BY city
ORDER BY net_gmv_inr DESC;

-- Q3: Night order share (%) since launch
SELECT
    SUM(CASE WHEN is_night_order = TRUE THEN 1 ELSE 0 END) AS night_orders,
    COUNT(*)                                               AS total_orders_since_launch,
    ROUND((100.0 * SUM(CASE WHEN is_night_order = TRUE THEN 1 ELSE 0 END) / COUNT(*))::NUMERIC, 4) AS night_order_share_pct
FROM fact_delivered_orders
WHERE is_since_launch = TRUE;

-- Q4: Average order value (GMV) for night and day orders since launch
SELECT
    CASE WHEN is_night_order = TRUE THEN 'Night' ELSE 'Day' END AS order_period,
    COUNT(*)                            AS orders,
    ROUND(AVG(gmv)::NUMERIC, 2)         AS avg_order_value_gmv_inr,
    ROUND(AVG(net_gmv)::NUMERIC, 2)     AS avg_net_gmv_inr
FROM fact_delivered_orders
WHERE is_since_launch = TRUE
GROUP BY is_night_order
ORDER BY is_night_order DESC;

-- Q5: On-time delivery % (delivered within promised minutes) for night and day since launch
SELECT
    CASE WHEN is_night_order = TRUE THEN 'Night' ELSE 'Day' END AS order_period,
    SUM(CASE WHEN is_on_time = TRUE THEN 1 ELSE 0 END) AS on_time_orders,
    COUNT(*)                                           AS total_eligible_orders,
    ROUND((100.0 * SUM(CASE WHEN is_on_time = TRUE THEN 1 ELSE 0 END) / COUNT(*))::NUMERIC, 2) AS on_time_pct
FROM fact_delivered_orders
WHERE is_since_launch = TRUE
GROUP BY is_night_order
ORDER BY is_night_order DESC;

-- Q6: Contribution margin per order for night and day since launch
-- Includes FULL fixed store-night cost from fact_store_nights (including zero-order nights)
WITH order_totals AS (
    SELECT
        is_night_order,
        COUNT(*)                         AS orders,
        SUM(net_revenue_inr)             AS net_revenue_inr,
        SUM(rider_cost_inr)              AS rider_cost_inr,
        SUM(packaging_cost_inr)          AS packaging_cost_inr
    FROM fact_delivered_orders
    WHERE is_since_launch = TRUE
    GROUP BY is_night_order
),
store_night_total AS (
    SELECT SUM(store_night_cost_inr) AS total_night_store_cost_inr
    FROM fact_store_nights
)
SELECT
    CASE WHEN o.is_night_order = TRUE THEN 'Night' ELSE 'Day' END AS order_period,
    o.orders,
    ROUND(o.net_revenue_inr::NUMERIC, 2)    AS net_revenue_inr,
    ROUND(o.rider_cost_inr::NUMERIC, 2)     AS rider_cost_inr,
    ROUND(o.packaging_cost_inr::NUMERIC, 2) AS packaging_cost_inr,
    ROUND((CASE WHEN o.is_night_order = TRUE THEN sn.total_night_store_cost_inr ELSE 0 END)::NUMERIC, 2) AS night_store_cost_inr,
    ROUND((
        o.net_revenue_inr - o.rider_cost_inr - o.packaging_cost_inr
        - CASE WHEN o.is_night_order = TRUE THEN sn.total_night_store_cost_inr ELSE 0 END
    )::NUMERIC, 2) AS total_contribution_inr,
    ROUND((
        (o.net_revenue_inr - o.rider_cost_inr - o.packaging_cost_inr
         - CASE WHEN o.is_night_order = TRUE THEN sn.total_night_store_cost_inr ELSE 0 END) / o.orders
    )::NUMERIC, 2) AS contribution_margin_per_order_inr
FROM order_totals o
CROSS JOIN store_night_total sn
ORDER BY o.is_night_order DESC;

-- Q7: Worst-performing night city (most negative contribution margin per night order)
-- Pulls full fixed store cost per city from fact_store_nights (includes zero-order nights)
WITH city_orders AS (
    SELECT
        city,
        COUNT(*)                AS night_orders,
        SUM(net_revenue_inr)    AS net_revenue_inr,
        SUM(rider_cost_inr)     AS rider_cost_inr,
        SUM(packaging_cost_inr) AS packaging_cost_inr
    FROM fact_delivered_orders
    WHERE is_since_launch = TRUE AND is_night_order = TRUE
    GROUP BY city
),
city_store_cost AS (
    SELECT city, SUM(store_night_cost_inr) AS night_store_cost_inr
    FROM fact_store_nights
    GROUP BY city
)
SELECT
    c.city,
    COALESCE(c.night_orders, 0)                                     AS night_orders,
    ROUND(COALESCE(c.net_revenue_inr, 0)::NUMERIC, 2)               AS net_revenue_inr,
    ROUND(COALESCE(c.rider_cost_inr, 0)::NUMERIC, 2)                AS rider_cost_inr,
    ROUND(COALESCE(c.packaging_cost_inr, 0)::NUMERIC, 2)            AS packaging_cost_inr,
    ROUND(s.night_store_cost_inr::NUMERIC, 2)                       AS night_store_cost_inr,
    ROUND((COALESCE(c.net_revenue_inr, 0) - COALESCE(c.rider_cost_inr, 0) - COALESCE(c.packaging_cost_inr, 0) - s.night_store_cost_inr)::NUMERIC, 2) AS total_contribution_inr,
    ROUND(((COALESCE(c.net_revenue_inr, 0) - COALESCE(c.rider_cost_inr, 0) - COALESCE(c.packaging_cost_inr, 0) - s.night_store_cost_inr) / NULLIF(c.night_orders, 0))::NUMERIC, 2) AS cm_per_night_order_inr
FROM city_store_cost s
LEFT JOIN city_orders c ON c.city = s.city
ORDER BY cm_per_night_order_inr ASC NULLS FIRST;

-- Q8: Night repeat rate (% of night customers since launch with 2+ night orders)
WITH cust_night AS (
    SELECT customer_id, COUNT(*) AS night_order_count
    FROM fact_delivered_orders
    WHERE is_since_launch = TRUE AND is_night_order = TRUE
    GROUP BY customer_id
)
SELECT
    SUM(CASE WHEN night_order_count >= 2 THEN 1 ELSE 0 END) AS repeat_night_customers,
    COUNT(*)                                                AS total_night_customers,
    ROUND((100.0 * SUM(CASE WHEN night_order_count >= 2 THEN 1 ELSE 0 END) / COUNT(*))::NUMERIC, 2) AS night_repeat_rate_pct
FROM cust_night;

-- Q9: Refund rate (refunded GMV as % of GMV) for night and day since launch
SELECT
    CASE WHEN is_night_order = TRUE THEN 'Night' ELSE 'Day' END AS order_period,
    ROUND(SUM(refund_amount_inr)::NUMERIC, 2) AS refunded_gmv_inr,
    ROUND(SUM(gmv)::NUMERIC, 2)               AS gross_gmv_inr,
    ROUND((100.0 * SUM(refund_amount_inr) / SUM(gmv))::NUMERIC, 2) AS refund_rate_pct
FROM fact_delivered_orders
WHERE is_since_launch = TRUE
GROUP BY is_night_order
ORDER BY is_night_order DESC;

-- Q10: Duplicate order rows removed during cleaning
SELECT COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_order_rows_removed
FROM raw_orders;

-- Q11: Raw rows with timestamps stamped in UTC
SELECT COUNT(*) AS raw_utc_timestamp_rows
FROM raw_orders
WHERE source_system = 'legacy_pos' OR created_at LIKE '%Z';

-- Q12: Experiment — night orders per assigned user & % lift (user-level denominator)
WITH assigned AS (
    SELECT experiment_group, COUNT(*) AS assigned_users
    FROM experiment_assignment
    GROUP BY experiment_group
),
night_orders AS (
    SELECT
        e.experiment_group,
        COUNT(o.order_id) AS night_orders
    FROM experiment_assignment e
    LEFT JOIN fact_delivered_orders o
        ON e.customer_id = o.customer_id
       AND o.is_since_launch = TRUE
       AND o.is_night_order = TRUE
    GROUP BY e.experiment_group
),
rates AS (
    SELECT
        a.experiment_group,
        a.assigned_users,
        n.night_orders,
        1.0 * n.night_orders / a.assigned_users AS rate
    FROM assigned a
    JOIN night_orders n ON a.experiment_group = n.experiment_group
),
ctrl AS (
    SELECT rate AS control_rate FROM rates WHERE experiment_group = 'control'
)
SELECT
    r.experiment_group,
    r.assigned_users,
    r.night_orders,
    ROUND(r.rate::NUMERIC, 6) AS night_orders_per_assigned_user,
    ROUND((100.0 * (r.rate - c.control_rate) / c.control_rate)::NUMERIC, 2) AS lift_vs_control_pct
FROM rates r
CROSS JOIN ctrl c
ORDER BY r.experiment_group DESC;
