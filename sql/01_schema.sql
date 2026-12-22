-- ============================================================================
-- Zippto Night Owl — PostgreSQL Schema Definition (01_schema.sql)
-- ============================================================================
-- Supports full raw-to-analytical lineage:
--   1. Raw staging tables (untouched source files)
--   2. Dimension & cost reference tables
--   3. Cleaned & reconciled analytical tables
-- ============================================================================

-- Raw staging table mirroring orders.csv exactly
DROP TABLE IF EXISTS fact_delivered_orders CASCADE;
DROP TABLE IF EXISTS fact_store_nights CASCADE;
DROP TABLE IF EXISTS clean_refunds CASCADE;
DROP TABLE IF EXISTS clean_orders_all CASCADE;
DROP TABLE IF EXISTS raw_orders CASCADE;
DROP TABLE IF EXISTS experiment_assignment CASCADE;
DROP TABLE IF EXISTS cost_rider_by_hour CASCADE;
DROP TABLE IF EXISTS cost_parameters CASCADE;
DROP TABLE IF EXISTS dim_riders CASCADE;
DROP TABLE IF EXISTS dim_stores CASCADE;
DROP TABLE IF EXISTS dim_customers CASCADE;

CREATE TABLE dim_customers (
    customer_id  VARCHAR(32) PRIMARY KEY,
    city         VARCHAR(32) NOT NULL,
    signup_date  DATE        NOT NULL
);

CREATE TABLE dim_stores (
    store_id       VARCHAR(16) PRIMARY KEY,
    city           VARCHAR(32) NOT NULL,
    night_enabled  BOOLEAN     NOT NULL
);

CREATE TABLE dim_riders (
    rider_id  VARCHAR(16) PRIMARY KEY,
    city      VARCHAR(32) NOT NULL
);

CREATE TABLE experiment_assignment (
    customer_id       VARCHAR(32) PRIMARY KEY REFERENCES dim_customers(customer_id),
    experiment_group  VARCHAR(32) NOT NULL CHECK (experiment_group IN ('free_delivery', 'control')),
    assigned_at       DATE        NOT NULL
);

CREATE TABLE cost_rider_by_hour (
    hour                  SMALLINT      PRIMARY KEY CHECK (hour BETWEEN 0 AND 23),
    rider_cost_per_order  NUMERIC(10,2) NOT NULL CHECK (rider_cost_per_order >= 0)
);

-- Mirrors cost_sheet.json
CREATE TABLE cost_parameters (
    param_key    VARCHAR(64) PRIMARY KEY,
    param_value  NUMERIC(12,4) NOT NULL,
    notes        TEXT
);

INSERT INTO cost_parameters (param_key, param_value, notes) VALUES
    ('gross_margin_on_goods',                    0.2200, '22% gross margin on (GMV - discount)'),
    ('packaging_cost_per_order',                 7.0000, 'INR packaging cost per delivered order'),
    ('night_store_cost_per_store_per_night_inr', 2300.0000, 'INR fixed cost per night-enabled store per night (00:00-04:00 IST)');

-- Raw orders staging table (keep strings for dirty city/timestamp inspection)
CREATE TABLE raw_orders (
    order_id           VARCHAR(32)   NOT NULL,
    customer_id        VARCHAR(32)   NOT NULL,
    store_id           VARCHAR(16)   NOT NULL,
    rider_id           VARCHAR(16)   NOT NULL,
    city               VARCHAR(64)   NOT NULL,
    created_at         VARCHAR(64)   NOT NULL,
    source_system      VARCHAR(32)   NOT NULL,
    status             VARCHAR(32)   NOT NULL,
    gmv                NUMERIC(12,2) NOT NULL,
    discount           NUMERIC(12,2) NOT NULL,
    delivery_fee       NUMERIC(12,2) NOT NULL,
    promo_code         VARCHAR(32),
    promised_minutes   SMALLINT      NOT NULL,
    delivered_minutes  NUMERIC(6,2),
    is_test            BOOLEAN       NOT NULL
);

CREATE INDEX idx_raw_orders_order_id ON raw_orders(order_id);
CREATE INDEX idx_raw_orders_source   ON raw_orders(source_system);

-- Cleaned refunds table (deduplicated negative rows linked to parent delivered orders)
CREATE TABLE clean_refunds (
    refund_order_id       VARCHAR(32)   PRIMARY KEY,
    parent_order_id       VARCHAR(32)   NOT NULL,
    customer_id           VARCHAR(32)   NOT NULL REFERENCES dim_customers(customer_id),
    store_id              VARCHAR(16)   NOT NULL REFERENCES dim_stores(store_id),
    rider_id              VARCHAR(16)   NOT NULL REFERENCES dim_riders(rider_id),
    city                  VARCHAR(32)   NOT NULL,
    original_timestamp    VARCHAR(64)   NOT NULL,
    timezone_source       VARCHAR(8)    NOT NULL CHECK (timezone_source IN ('UTC', 'IST')),
    refund_timestamp_ist  TIMESTAMP     NOT NULL,
    refund_amount_inr     NUMERIC(12,2) NOT NULL CHECK (refund_amount_inr >= 0)
);

-- Complete store-night calendar (retains zero-order store-nights explicitly)
CREATE TABLE fact_store_nights (
    store_id                      VARCHAR(16)   NOT NULL REFERENCES dim_stores(store_id),
    city                          VARCHAR(32)   NOT NULL,
    night_date                    DATE          NOT NULL,
    week_number                   SMALLINT      NOT NULL,
    night_orders                  INTEGER       NOT NULL DEFAULT 0,
    night_gmv                     NUMERIC(14,2) NOT NULL DEFAULT 0,
    night_net_gmv                 NUMERIC(14,2) NOT NULL DEFAULT 0,
    is_zero_order_night           BOOLEAN       NOT NULL,
    store_night_cost_inr          NUMERIC(12,2) NOT NULL,
    allocated_cost_per_order_inr  NUMERIC(12,4),
    used_store_night_cost_inr     NUMERIC(12,2) NOT NULL,
    unused_store_night_cost_inr   NUMERIC(12,2) NOT NULL,
    PRIMARY KEY (store_id, night_date)
);

-- Cleaned & enriched non-test orders (all non-refund statuses)
CREATE TABLE clean_orders_all (
    order_id                  VARCHAR(32)   PRIMARY KEY,
    customer_id               VARCHAR(32)   NOT NULL REFERENCES dim_customers(customer_id),
    store_id                  VARCHAR(16)   NOT NULL REFERENCES dim_stores(store_id),
    rider_id                  VARCHAR(16)   NOT NULL REFERENCES dim_riders(rider_id),
    city_raw                  VARCHAR(64)   NOT NULL,
    city                      VARCHAR(32)   NOT NULL,
    original_timestamp        VARCHAR(64)   NOT NULL,
    timezone_source           VARCHAR(8)    NOT NULL CHECK (timezone_source IN ('UTC', 'IST')),
    normalized_timestamp_ist  TIMESTAMP     NOT NULL,
    order_date_ist            DATE          NOT NULL,
    order_hour                SMALLINT      NOT NULL CHECK (order_hour BETWEEN 0 AND 23),
    hour_band                 VARCHAR(32)   NOT NULL,
    is_night_order            BOOLEAN       NOT NULL,
    is_since_launch           BOOLEAN       NOT NULL,
    week_number               SMALLINT      NOT NULL,
    source_system             VARCHAR(32)   NOT NULL,
    status                    VARCHAR(32)   NOT NULL CHECK (status IN ('DELIVERED', 'CANCELLED')),
    gmv                       NUMERIC(12,2) NOT NULL,
    discount                  NUMERIC(12,2) NOT NULL,
    delivery_fee              NUMERIC(12,2) NOT NULL,
    promo_code                VARCHAR(32),
    promised_minutes          SMALLINT      NOT NULL,
    delivered_minutes         NUMERIC(6,2),
    refund_amount_inr         NUMERIC(12,2) NOT NULL DEFAULT 0,
    net_gmv                   NUMERIC(12,2) NOT NULL,
    night_enabled             BOOLEAN       NOT NULL,
    experiment_group          VARCHAR(32)   NOT NULL,
    rider_cost_inr            NUMERIC(10,2) NOT NULL
);

-- Delivered-only analytical fact table with unit economics
CREATE TABLE fact_delivered_orders (
    order_id                      VARCHAR(32)   PRIMARY KEY,
    customer_id                   VARCHAR(32)   NOT NULL REFERENCES dim_customers(customer_id),
    store_id                      VARCHAR(16)   NOT NULL REFERENCES dim_stores(store_id),
    rider_id                      VARCHAR(16)   NOT NULL REFERENCES dim_riders(rider_id),
    city                          VARCHAR(32)   NOT NULL,
    normalized_timestamp_ist      TIMESTAMP     NOT NULL,
    order_date_ist                DATE          NOT NULL,
    order_hour                    SMALLINT      NOT NULL CHECK (order_hour BETWEEN 0 AND 23),
    hour_band                     VARCHAR(32)   NOT NULL,
    is_night_order                BOOLEAN       NOT NULL,
    is_since_launch               BOOLEAN       NOT NULL,
    week_number                   SMALLINT      NOT NULL,
    gmv                           NUMERIC(12,2) NOT NULL,
    discount                      NUMERIC(12,2) NOT NULL,
    delivery_fee                  NUMERIC(12,2) NOT NULL,
    promo_code                    VARCHAR(32),
    promised_minutes              SMALLINT      NOT NULL,
    delivered_minutes             NUMERIC(6,2)  NOT NULL,
    is_on_time                    BOOLEAN       NOT NULL,
    refund_amount_inr             NUMERIC(12,2) NOT NULL DEFAULT 0,
    net_gmv                       NUMERIC(12,2) NOT NULL,
    experiment_group              VARCHAR(32)   NOT NULL,
    gross_margin_on_goods_inr     NUMERIC(12,4) NOT NULL,
    net_revenue_inr               NUMERIC(12,4) NOT NULL,
    rider_cost_inr                NUMERIC(10,2) NOT NULL,
    packaging_cost_inr            NUMERIC(10,2) NOT NULL,
    night_store_cost_alloc_inr    NUMERIC(12,4) NOT NULL DEFAULT 0,
    contribution_margin_inr       NUMERIC(12,4) NOT NULL,
    cm_refund_margin_adj_inr      NUMERIC(12,4) NOT NULL,
    cm_full_refund_adj_inr        NUMERIC(12,4) NOT NULL
);

CREATE INDEX idx_fact_deliv_cust_period ON fact_delivered_orders(customer_id, is_since_launch, is_night_order);
CREATE INDEX idx_fact_deliv_city_period ON fact_delivered_orders(city, is_since_launch, is_night_order);
CREATE INDEX idx_fact_deliv_exp         ON fact_delivered_orders(experiment_group, is_since_launch, is_night_order);

