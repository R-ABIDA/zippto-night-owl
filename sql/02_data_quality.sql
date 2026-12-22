-- ============================================================================
-- Zippto Night Owl — Data Quality Audit Queries (02_data_quality.sql)
-- ============================================================================
-- Run against raw_orders prior to cleaning to surface every planted DQ issue.
-- ============================================================================

-- 1. Raw row count and unique order_id count
SELECT
    COUNT(*)                                       AS raw_rows,
    COUNT(DISTINCT order_id)                       AS unique_order_ids,
    COUNT(*) - COUNT(DISTINCT order_id)            AS duplicate_order_id_rows
FROM raw_orders;

-- 2. Duplicate breakdown by status and test flag
WITH ranked AS (
    SELECT
        *,
        ROW_NUMBER() OVER (
            PARTITION BY order_id
            ORDER BY CASE WHEN source_system = 'app' THEN 0 ELSE 1 END,
                     CASE WHEN city IN ('Bengaluru','Mumbai','Gurugram','Hyderabad') THEN 0 ELSE 1 END
        ) AS rn
    FROM raw_orders
)
SELECT
    status,
    is_test,
    COUNT(*) AS duplicate_rows_removed
FROM ranked
WHERE rn > 1
GROUP BY status, is_test
ORDER BY status, is_test;

-- 3. City spelling inconsistencies (13 raw values -> 4 canonical cities)
SELECT
    city AS raw_city,
    COUNT(*) AS raw_rows,
    CASE
        WHEN LOWER(TRIM(city)) IN ('bengaluru', 'bangalore', 'blr') THEN 'Bengaluru'
        WHEN LOWER(TRIM(city)) IN ('mumbai', 'bombay')              THEN 'Mumbai'
        WHEN LOWER(TRIM(city)) IN ('gurugram', 'gurgaon')           THEN 'Gurugram'
        WHEN LOWER(TRIM(city)) IN ('hyderabad', 'hyd')              THEN 'Hyderabad'
        ELSE 'UNMAPPED'
    END AS normalized_city
FROM raw_orders
GROUP BY city
ORDER BY normalized_city, raw_rows DESC;

-- 4. Mixed UTC vs IST timestamps by source_system
SELECT
    source_system,
    COUNT(*) AS total_rows,
    SUM(CASE WHEN created_at LIKE '%Z' THEN 1 ELSE 0 END) AS rows_with_utc_z_suffix,
    MIN(created_at) AS min_raw_ts,
    MAX(created_at) AS max_raw_ts
FROM raw_orders
GROUP BY source_system;

-- 5. Negative GMV / refund rows check
SELECT
    status,
    COUNT(*) AS row_count,
    SUM(CASE WHEN gmv < 0 THEN 1 ELSE 0 END) AS negative_gmv_rows,
    SUM(CASE WHEN order_id LIKE '%-R' THEN 1 ELSE 0 END) AS suffix_r_rows,
    SUM(CASE WHEN delivered_minutes IS NULL THEN 1 ELSE 0 END) AS null_delivered_minutes
FROM raw_orders
GROUP BY status
ORDER BY status;

-- 6. Test / QA orders check
SELECT
    is_test,
    COUNT(*) AS raw_rows,
    COUNT(DISTINCT order_id) AS unique_order_ids,
    COUNT(DISTINCT customer_id) AS unique_customers,
    SUM(CASE WHEN discount > gmv THEN 1 ELSE 0 END) AS discount_gt_gmv_rows
FROM raw_orders
GROUP BY is_test;

-- 7. Foreign key orphan check against dimension tables
SELECT
    SUM(CASE WHEN c.customer_id IS NULL THEN 1 ELSE 0 END) AS orphan_customers,
    SUM(CASE WHEN s.store_id    IS NULL THEN 1 ELSE 0 END) AS orphan_stores,
    SUM(CASE WHEN r.rider_id    IS NULL THEN 1 ELSE 0 END) AS orphan_riders
FROM raw_orders o
LEFT JOIN dim_customers c ON o.customer_id = c.customer_id
LEFT JOIN dim_stores    s ON o.store_id    = s.store_id
LEFT JOIN dim_riders    r ON o.rider_id    = r.rider_id;

