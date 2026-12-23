-- ============================================================================
-- Zippto Night Owl — Free-Delivery Experiment Queries (06_experiment_analysis.sql)
-- ============================================================================
-- Dialect: PostgreSQL 15+ (canonical BOOLEAN literals: TRUE / FALSE).
-- Unit of randomization: customer_id (42,000 assigned users on 2026-09-28).
-- All denominators use experiment_assignment, NOT order-level rows.
-- ============================================================================

-- 1. Randomization balance check (city distribution + pre-launch history)
WITH pre_launch_user AS (
    SELECT
        customer_id,
        COUNT(*) AS pre_orders,
        SUM(gmv) AS pre_gmv
    FROM fact_delivered_orders
    WHERE is_since_launch = FALSE
    GROUP BY customer_id
)
SELECT
    e.experiment_group,
    c.city,
    COUNT(*)                                            AS assigned_users,
    ROUND(AVG(COALESCE(p.pre_orders, 0))::NUMERIC, 4)   AS avg_pre_launch_orders,
    ROUND(AVG(COALESCE(p.pre_gmv, 0))::NUMERIC, 2)      AS avg_pre_launch_gmv
FROM experiment_assignment e
JOIN dim_customers c        ON e.customer_id = c.customer_id
LEFT JOIN pre_launch_user p ON e.customer_id = p.customer_id
GROUP BY e.experiment_group, c.city
ORDER BY c.city, e.experiment_group;

-- 2. User-level post-launch outcomes summary (night, day, total)
WITH user_post AS (
    SELECT
        e.customer_id,
        e.experiment_group,
        SUM(CASE WHEN o.is_night_order = TRUE  THEN 1 ELSE 0 END)                          AS night_orders,
        SUM(CASE WHEN o.is_night_order = FALSE THEN 1 ELSE 0 END)                          AS day_orders,
        COUNT(o.order_id)                                                                  AS total_orders,
        SUM(CASE WHEN o.is_night_order = TRUE  THEN o.gmv ELSE 0 END)                      AS night_gmv,
        SUM(CASE WHEN o.is_night_order = TRUE  THEN o.delivery_fee ELSE 0 END)             AS night_delivery_fee,
        SUM(CASE WHEN o.is_night_order = TRUE  THEN o.contribution_margin_inr ELSE 0 END)  AS night_cm_inr,
        SUM(COALESCE(o.contribution_margin_inr, 0))                                        AS total_cm_inr
    FROM experiment_assignment e
    LEFT JOIN fact_delivered_orders o
        ON e.customer_id = o.customer_id
       AND o.is_since_launch = TRUE
    GROUP BY e.customer_id, e.experiment_group
)
SELECT
    experiment_group,
    COUNT(*)                                                                               AS assigned_users,
    SUM(CASE WHEN night_orders >= 1 THEN 1 ELSE 0 END)                                     AS night_converters,
    ROUND((100.0 * SUM(CASE WHEN night_orders >= 1 THEN 1 ELSE 0 END) / COUNT(*))::NUMERIC, 3) AS night_conversion_pct,
    ROUND(AVG(night_orders)::NUMERIC, 5)                                                   AS night_orders_per_user,
    ROUND(AVG(day_orders)::NUMERIC, 5)                                                     AS day_orders_per_user,
    ROUND(AVG(total_orders)::NUMERIC, 5)                                                   AS total_orders_per_user,
    ROUND(AVG(night_cm_inr)::NUMERIC, 2)                                                   AS night_cm_per_user_inr,
    ROUND(AVG(total_cm_inr)::NUMERIC, 2)                                                   AS total_cm_per_user_inr
FROM user_post
GROUP BY experiment_group
ORDER BY experiment_group DESC;

-- 3. Weekly novelty-effect tracking (night orders per assigned user by week)
WITH group_sizes AS (
    SELECT experiment_group, COUNT(*) AS assigned_users
    FROM experiment_assignment
    GROUP BY experiment_group
),
weekly_orders AS (
    SELECT
        o.week_number,
        e.experiment_group,
        COUNT(*)                         AS night_orders,
        COUNT(DISTINCT o.customer_id)    AS active_night_users,
        AVG(o.gmv)                       AS night_aov_inr,
        SUM(o.contribution_margin_inr)   AS night_total_cm_inr
    FROM fact_delivered_orders o
    JOIN experiment_assignment e ON o.customer_id = e.customer_id
    WHERE o.is_since_launch = TRUE AND o.is_night_order = TRUE
    GROUP BY o.week_number, e.experiment_group
)
SELECT
    w.week_number,
    w.experiment_group,
    w.night_orders,
    ROUND((1.0 * w.night_orders / g.assigned_users)::NUMERIC, 5)            AS night_orders_per_user,
    ROUND((100.0 * w.active_night_users / g.assigned_users)::NUMERIC, 3)    AS weekly_night_conv_pct,
    ROUND(w.night_aov_inr::NUMERIC, 2)                                      AS night_aov_inr,
    ROUND((w.night_total_cm_inr / g.assigned_users)::NUMERIC, 2)            AS night_cm_per_user_inr
FROM weekly_orders w
JOIN group_sizes g ON w.experiment_group = g.experiment_group
ORDER BY w.week_number, w.experiment_group DESC;
