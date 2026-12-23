-- ============================================================================
-- Zippto Night Owl — Reproducible Cleaning & Store-Night Pipeline (03_cleaning.sql)
-- ============================================================================
-- Dialect: PostgreSQL 15+ (idempotent; explicit column lists on every INSERT)
-- Implements:
--   1. UTC -> Asia/Kolkata (IST) timestamp normalization for legacy_pos rows
--   2. City spelling normalization (13 variants -> 4 canonical names)
--   3. Deterministic deduplication by order_id (preferring native IST 'app' row)
--   4. Refund separation and reconciliation by parent_order_id (no double count)
--   5. Test order exclusion (is_test = FALSE)
--   6. Complete store-night calendar (CROSS JOIN) preserving zero-order nights
--   7. Delivered-order unit economics fact table
-- ============================================================================

-- Safe to rerun: clear derived tables in reverse foreign-key dependency order
TRUNCATE TABLE fact_delivered_orders, fact_store_nights, clean_orders_all, clean_refunds;

-- Step 1: Standardize timestamps & cities, deduplicate on order_id, extract refunds
WITH standardized AS (
    SELECT
        r.order_id,
        r.customer_id,
        r.store_id,
        r.rider_id,
        r.city AS city_raw,
        CASE
            WHEN LOWER(TRIM(r.city)) IN ('bengaluru', 'bangalore', 'blr') THEN 'Bengaluru'
            WHEN LOWER(TRIM(r.city)) IN ('mumbai', 'bombay')              THEN 'Mumbai'
            WHEN LOWER(TRIM(r.city)) IN ('gurugram', 'gurgaon')           THEN 'Gurugram'
            WHEN LOWER(TRIM(r.city)) IN ('hyderabad', 'hyd')              THEN 'Hyderabad'
            ELSE NULL
        END AS city,
        r.created_at AS original_timestamp,
        CASE
            WHEN r.source_system = 'legacy_pos' OR r.created_at LIKE '%Z' THEN 'UTC'
            ELSE 'IST'
        END AS timezone_source,
        CASE
            WHEN r.source_system = 'legacy_pos' OR r.created_at LIKE '%Z'
                THEN (r.created_at::TIMESTAMPTZ AT TIME ZONE 'Asia/Kolkata')
            ELSE r.created_at::TIMESTAMP
        END AS normalized_timestamp_ist,
        r.source_system,
        r.status,
        r.gmv,
        r.discount,
        r.delivery_fee,
        r.promo_code,
        r.promised_minutes,
        r.delivered_minutes,
        r.is_test,
        ROW_NUMBER() OVER (
            PARTITION BY r.order_id
            ORDER BY
                CASE WHEN r.source_system = 'app' THEN 0 ELSE 1 END,
                CASE WHEN r.city IN ('Bengaluru','Mumbai','Gurugram','Hyderabad') THEN 0 ELSE 1 END,
                r.created_at ASC
        ) AS rn
    FROM raw_orders r
),
deduped AS (
    SELECT * FROM standardized WHERE rn = 1
)
INSERT INTO clean_refunds (
    refund_order_id,
    parent_order_id,
    customer_id,
    store_id,
    rider_id,
    city,
    original_timestamp,
    timezone_source,
    refund_timestamp_ist,
    refund_amount_inr
)
SELECT
    order_id AS refund_order_id,
    REGEXP_REPLACE(order_id, '-R$', '') AS parent_order_id,
    customer_id,
    store_id,
    rider_id,
    city,
    original_timestamp,
    timezone_source,
    normalized_timestamp_ist AS refund_timestamp_ist,
    ABS(gmv) AS refund_amount_inr
FROM deduped
WHERE (status = 'REFUNDED' OR gmv < 0 OR order_id LIKE '%-R')
  AND is_test = FALSE;

-- Step 2: Build clean_orders_all (non-refund, non-test, deduplicated, linked to refunds)
WITH standardized AS (
    SELECT
        r.order_id, r.customer_id, r.store_id, r.rider_id,
        r.city AS city_raw,
        CASE
            WHEN LOWER(TRIM(r.city)) IN ('bengaluru', 'bangalore', 'blr') THEN 'Bengaluru'
            WHEN LOWER(TRIM(r.city)) IN ('mumbai', 'bombay')              THEN 'Mumbai'
            WHEN LOWER(TRIM(r.city)) IN ('gurugram', 'gurgaon')           THEN 'Gurugram'
            WHEN LOWER(TRIM(r.city)) IN ('hyderabad', 'hyd')              THEN 'Hyderabad'
            ELSE NULL
        END AS city,
        r.created_at AS original_timestamp,
        CASE WHEN r.source_system = 'legacy_pos' OR r.created_at LIKE '%Z' THEN 'UTC' ELSE 'IST' END AS timezone_source,
        CASE
            WHEN r.source_system = 'legacy_pos' OR r.created_at LIKE '%Z'
                THEN (r.created_at::TIMESTAMPTZ AT TIME ZONE 'Asia/Kolkata')
            ELSE r.created_at::TIMESTAMP
        END AS normalized_timestamp_ist,
        r.source_system, r.status, r.gmv, r.discount, r.delivery_fee,
        r.promo_code, r.promised_minutes, r.delivered_minutes, r.is_test,
        ROW_NUMBER() OVER (
            PARTITION BY r.order_id
            ORDER BY
                CASE WHEN r.source_system = 'app' THEN 0 ELSE 1 END,
                CASE WHEN r.city IN ('Bengaluru','Mumbai','Gurugram','Hyderabad') THEN 0 ELSE 1 END,
                r.created_at ASC
        ) AS rn
    FROM raw_orders r
),
refund_agg AS (
    SELECT parent_order_id AS order_id, SUM(refund_amount_inr) AS refund_amount_inr
    FROM clean_refunds
    GROUP BY parent_order_id
)
INSERT INTO clean_orders_all (
    order_id,
    customer_id,
    store_id,
    rider_id,
    city_raw,
    city,
    original_timestamp,
    timezone_source,
    normalized_timestamp_ist,
    order_date_ist,
    order_hour,
    hour_band,
    is_night_order,
    is_since_launch,
    week_number,
    source_system,
    status,
    gmv,
    discount,
    delivery_fee,
    promo_code,
    promised_minutes,
    delivered_minutes,
    refund_amount_inr,
    net_gmv,
    night_enabled,
    experiment_group,
    rider_cost_inr
)
SELECT
    d.order_id,
    d.customer_id,
    d.store_id,
    d.rider_id,
    d.city_raw,
    COALESCE(d.city, s.city) AS city,
    d.original_timestamp,
    d.timezone_source,
    d.normalized_timestamp_ist,
    d.normalized_timestamp_ist::DATE AS order_date_ist,
    EXTRACT(HOUR FROM d.normalized_timestamp_ist)::SMALLINT AS order_hour,
    CASE
        WHEN EXTRACT(HOUR FROM d.normalized_timestamp_ist) BETWEEN 0  AND 3  THEN '00:00-03:59 (Night)'
        WHEN EXTRACT(HOUR FROM d.normalized_timestamp_ist) BETWEEN 4  AND 5  THEN '04:00-05:59 (Closed)'
        WHEN EXTRACT(HOUR FROM d.normalized_timestamp_ist) BETWEEN 6  AND 11 THEN '06:00-11:59 (Morning)'
        WHEN EXTRACT(HOUR FROM d.normalized_timestamp_ist) BETWEEN 12 AND 17 THEN '12:00-17:59 (Afternoon)'
        ELSE '18:00-23:59 (Evening)'
    END AS hour_band,
    (EXTRACT(HOUR FROM d.normalized_timestamp_ist) BETWEEN 0 AND 3) AS is_night_order,
    (d.normalized_timestamp_ist >= TIMESTAMP '2026-09-28 00:00:00')   AS is_since_launch,
    ((d.normalized_timestamp_ist::DATE - DATE '2026-08-03') / 7 + 1)::SMALLINT AS week_number,
    d.source_system,
    d.status,
    d.gmv,
    d.discount,
    d.delivery_fee,
    d.promo_code,
    d.promised_minutes,
    d.delivered_minutes,
    COALESCE(ra.refund_amount_inr, 0) AS refund_amount_inr,
    d.gmv - COALESCE(ra.refund_amount_inr, 0) AS net_gmv,
    s.night_enabled,
    COALESCE(e.experiment_group, 'UNASSIGNED') AS experiment_group,
    rc.rider_cost_per_order AS rider_cost_inr
FROM standardized d
LEFT JOIN refund_agg ra            ON d.order_id = ra.order_id
LEFT JOIN dim_stores s             ON d.store_id = s.store_id
LEFT JOIN experiment_assignment e  ON d.customer_id = e.customer_id
LEFT JOIN cost_rider_by_hour rc    ON EXTRACT(HOUR FROM d.normalized_timestamp_ist)::SMALLINT = rc.hour
WHERE d.rn = 1
  AND d.is_test = FALSE
  AND d.status IN ('DELIVERED', 'CANCELLED')
  AND d.gmv >= 0
  AND d.order_id NOT LIKE '%-R';

-- Step 3: Complete store-night calendar (16 night-enabled stores x 56 nights = 896 rows)
-- Retains zero-order store-nights via CROSS JOIN + LEFT JOIN so fixed costs are NEVER understated.
WITH calendar_dates AS (
    SELECT generate_series(DATE '2026-09-28', DATE '2026-11-22', INTERVAL '1 day')::DATE AS night_date
),
night_counts AS (
    SELECT
        store_id,
        order_date_ist AS night_date,
        COUNT(*) AS night_orders,
        SUM(gmv) AS night_gmv,
        SUM(net_gmv) AS night_net_gmv
    FROM clean_orders_all
    WHERE status = 'DELIVERED'
      AND is_since_launch = TRUE
      AND is_night_order = TRUE
    GROUP BY store_id, order_date_ist
),
night_cost AS (
    SELECT param_value AS cost_inr
    FROM cost_parameters
    WHERE param_key = 'night_store_cost_per_store_per_night_inr'
)
INSERT INTO fact_store_nights (
    store_id,
    city,
    night_date,
    week_number,
    night_orders,
    night_gmv,
    night_net_gmv,
    is_zero_order_night,
    store_night_cost_inr,
    allocated_cost_per_order_inr,
    used_store_night_cost_inr,
    unused_store_night_cost_inr
)
SELECT
    s.store_id,
    s.city,
    c.night_date,
    ((c.night_date - DATE '2026-08-03') / 7 + 1)::SMALLINT AS week_number,
    COALESCE(nc.night_orders, 0) AS night_orders,
    COALESCE(nc.night_gmv, 0) AS night_gmv,
    COALESCE(nc.night_net_gmv, 0) AS night_net_gmv,
    (COALESCE(nc.night_orders, 0) = 0) AS is_zero_order_night,
    p.cost_inr AS store_night_cost_inr,
    CASE WHEN COALESCE(nc.night_orders, 0) > 0 THEN p.cost_inr / nc.night_orders ELSE NULL END AS allocated_cost_per_order_inr,
    CASE WHEN COALESCE(nc.night_orders, 0) > 0 THEN p.cost_inr ELSE 0 END AS used_store_night_cost_inr,
    CASE WHEN COALESCE(nc.night_orders, 0) = 0 THEN p.cost_inr ELSE 0 END AS unused_store_night_cost_inr
FROM dim_stores s
CROSS JOIN calendar_dates c
CROSS JOIN night_cost p
LEFT JOIN night_counts nc ON s.store_id = nc.store_id AND c.night_date = nc.night_date
WHERE s.night_enabled = TRUE;

-- Step 4: Delivered-order analytical fact table with unit economics
WITH params AS (
    SELECT
        MAX(CASE WHEN param_key = 'gross_margin_on_goods'    THEN param_value END) AS gm_rate,
        MAX(CASE WHEN param_key = 'packaging_cost_per_order' THEN param_value END) AS pkg_cost
    FROM cost_parameters
)
INSERT INTO fact_delivered_orders (
    order_id,
    customer_id,
    store_id,
    rider_id,
    city,
    normalized_timestamp_ist,
    order_date_ist,
    order_hour,
    hour_band,
    is_night_order,
    is_since_launch,
    week_number,
    gmv,
    discount,
    delivery_fee,
    promo_code,
    promised_minutes,
    delivered_minutes,
    is_on_time,
    refund_amount_inr,
    net_gmv,
    experiment_group,
    gross_margin_on_goods_inr,
    net_revenue_inr,
    rider_cost_inr,
    packaging_cost_inr,
    night_store_cost_alloc_inr,
    contribution_margin_inr,
    cm_refund_margin_adj_inr,
    cm_full_refund_adj_inr
)
SELECT
    o.order_id,
    o.customer_id,
    o.store_id,
    o.rider_id,
    o.city,
    o.normalized_timestamp_ist,
    o.order_date_ist,
    o.order_hour,
    o.hour_band,
    o.is_night_order,
    o.is_since_launch,
    o.week_number,
    o.gmv,
    o.discount,
    o.delivery_fee,
    o.promo_code,
    o.promised_minutes,
    o.delivered_minutes,
    (o.delivered_minutes <= o.promised_minutes) AS is_on_time,
    o.refund_amount_inr,
    o.net_gmv,
    o.experiment_group,
    p.gm_rate * (o.gmv - o.discount) AS gross_margin_on_goods_inr,
    p.gm_rate * (o.gmv - o.discount) + o.delivery_fee AS net_revenue_inr,
    o.rider_cost_inr,
    p.pkg_cost AS packaging_cost_inr,
    CASE WHEN o.is_since_launch = TRUE AND o.is_night_order = TRUE THEN COALESCE(sn.allocated_cost_per_order_inr, 0) ELSE 0 END AS night_store_cost_alloc_inr,
    (p.gm_rate * (o.gmv - o.discount) + o.delivery_fee)
        - o.rider_cost_inr
        - p.pkg_cost
        - CASE WHEN o.is_since_launch = TRUE AND o.is_night_order = TRUE THEN COALESCE(sn.allocated_cost_per_order_inr, 0) ELSE 0 END
        AS contribution_margin_inr,
    (p.gm_rate * (o.net_gmv - o.discount) + o.delivery_fee)
        - o.rider_cost_inr
        - p.pkg_cost
        - CASE WHEN o.is_since_launch = TRUE AND o.is_night_order = TRUE THEN COALESCE(sn.allocated_cost_per_order_inr, 0) ELSE 0 END
        AS cm_refund_margin_adj_inr,
    (p.gm_rate * (o.gmv - o.discount) + o.delivery_fee)
        - o.refund_amount_inr
        - o.rider_cost_inr
        - p.pkg_cost
        - CASE WHEN o.is_since_launch = TRUE AND o.is_night_order = TRUE THEN COALESCE(sn.allocated_cost_per_order_inr, 0) ELSE 0 END
        AS cm_full_refund_adj_inr
FROM clean_orders_all o
CROSS JOIN params p
LEFT JOIN fact_store_nights sn
    ON o.store_id = sn.store_id
   AND o.order_date_ist = sn.night_date
   AND o.is_night_order = TRUE
WHERE o.status = 'DELIVERED';
