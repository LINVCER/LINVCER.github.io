-- =============================================================================
-- order-analytics 数据库初始化脚本
-- =============================================================================

CREATE SCHEMA IF NOT EXISTS analytics;
SET search_path TO analytics;

-- ── 作业运行记录表 ────────────────────────────────────────────────────────────
CREATE TABLE job_runs (
    id          BIGSERIAL PRIMARY KEY,
    job_type    VARCHAR(32) NOT NULL,
    status      VARCHAR(32) NOT NULL,
    started_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    finished_at TIMESTAMPTZ,
    message     TEXT
);

-- ── 汇总 KPI（单行） ─────────────────────────────────────────────────────────
CREATE TABLE summary (
    id                  BOOLEAN PRIMARY KEY DEFAULT TRUE,
    total_orders        BIGINT NOT NULL DEFAULT 0,
    total_revenue       NUMERIC(18, 2) NOT NULL DEFAULT 0,
    avg_order_value     NUMERIC(18, 2) NOT NULL DEFAULT 0,
    unique_restaurants  BIGINT NOT NULL DEFAULT 0,
    unique_customers    BIGINT NOT NULL DEFAULT 0,
    avg_rating          DOUBLE PRECISION,
    delivery_rate       DOUBLE PRECISION,
    sla_rate            DOUBLE PRECISION,   -- KPT < 60分钟订单占比
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT summary_single_row CHECK (id)
);

-- ── 月度订单趋势 ──────────────────────────────────────────────────────────────
CREATE TABLE monthly_stats (
    month           DATE PRIMARY KEY,
    order_count     BIGINT NOT NULL,
    total_revenue   NUMERIC(18, 2) NOT NULL,
    avg_order_value NUMERIC(18, 2) NOT NULL,
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ── 城市分布统计 ──────────────────────────────────────────────────────────────
CREATE TABLE city_stats (
    city            TEXT PRIMARY KEY,
    order_count     BIGINT NOT NULL,
    total_revenue   NUMERIC(18, 2) NOT NULL,
    avg_rating      DOUBLE PRECISION,
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ── Top 餐厅排行 ──────────────────────────────────────────────────────────────
CREATE TABLE top_restaurants (
    restaurant_id   TEXT NOT NULL,
    restaurant_name TEXT NOT NULL,
    city            TEXT NOT NULL,
    order_count     BIGINT NOT NULL,
    total_revenue   NUMERIC(18, 2) NOT NULL,
    avg_rating      DOUBLE PRECISION,
    rank            INTEGER NOT NULL,
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (restaurant_id)
);

-- ── 订单状态分布 ──────────────────────────────────────────────────────────────
CREATE TABLE order_status_stats (
    status          TEXT PRIMARY KEY,
    order_count     BIGINT NOT NULL,
    percentage      DOUBLE PRECISION NOT NULL,
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ── 餐厅聚类结果（ML） ────────────────────────────────────────────────────────
CREATE TABLE restaurant_clusters (
    restaurant_id   TEXT PRIMARY KEY,
    restaurant_name TEXT NOT NULL,
    cluster         INTEGER NOT NULL,
    cluster_label   TEXT NOT NULL,
    order_count     DOUBLE PRECISION NOT NULL,
    avg_revenue     DOUBLE PRECISION NOT NULL,
    avg_rating      DOUBLE PRECISION NOT NULL,
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ── 模型评估指标 ──────────────────────────────────────────────────────────────
CREATE TABLE model_metrics (
    model_name   TEXT PRIMARY KEY,
    metric_name  TEXT NOT NULL,
    metric_value DOUBLE PRECISION NOT NULL,
    details      JSONB NOT NULL DEFAULT '{}'::JSONB,
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_monthly_stats_month ON monthly_stats (month DESC);
CREATE INDEX idx_top_restaurants_rank ON top_restaurants (rank);
CREATE INDEX idx_restaurant_clusters_cluster ON restaurant_clusters (cluster);

-- ── 评分分布（扩展分析） ────────────────────────────────────────────────────
CREATE TABLE rating_distribution (
    rating       INTEGER PRIMARY KEY,
    order_count  BIGINT NOT NULL,
    avg_revenue  DOUBLE PRECISION NOT NULL,
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ── 配送时效统计（扩展分析） ────────────────────────────────────────────────
CREATE TABLE delivery_stats (
    delivery_type           TEXT PRIMARY KEY,
    order_count             BIGINT NOT NULL,
    avg_kpt_minutes         DOUBLE PRECISION,
    avg_rider_wait_minutes  DOUBLE PRECISION,
    avg_distance_km         DOUBLE PRECISION,
    median_kpt              DOUBLE PRECISION,
    p95_kpt                 DOUBLE PRECISION,
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ── 城市综合指标（扩展分析） ────────────────────────────────────────────────
CREATE TABLE city_comprehensive (
    city             TEXT PRIMARY KEY,
    order_count      BIGINT NOT NULL,
    total_revenue    NUMERIC(18, 2) NOT NULL,
    avg_order_value  NUMERIC(18, 2) NOT NULL,
    avg_rating       DOUBLE PRECISION,
    avg_distance     DOUBLE PRECISION,
    avg_kpt          DOUBLE PRECISION,
    restaurant_count BIGINT NOT NULL,
    customer_count   BIGINT NOT NULL,
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ── 客户分层（扩展分析） ────────────────────────────────────────────────────
CREATE TABLE customer_segments (
    segment         TEXT PRIMARY KEY,
    customer_count  BIGINT NOT NULL,
    total_revenue   NUMERIC(18, 2) NOT NULL,
    avg_orders      DOUBLE PRECISION NOT NULL,
    avg_per_order   NUMERIC(18, 2) NOT NULL,
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ── 时段热力图（新增）────────────────────────────────────────────────────────
CREATE TABLE hourly_heatmap (
    day_of_week  INTEGER NOT NULL,  -- 0=周一 ... 6=周日
    hour_of_day  INTEGER NOT NULL,  -- 0-23
    order_count  BIGINT NOT NULL,
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (day_of_week, hour_of_day)
);


CREATE INDEX idx_hourly_heatmap ON hourly_heatmap (day_of_week, hour_of_day);

-- ── 月度预测序列（Model A: actual vs predicted）────────────────────────────
CREATE TABLE forecast_series (
    id              BIGSERIAL PRIMARY KEY,
    month           DATE NOT NULL,
    actual_orders   DOUBLE PRECISION NOT NULL DEFAULT 0,
    predicted_orders DOUBLE PRECISION NOT NULL DEFAULT 0,
    model_name      TEXT NOT NULL DEFAULT 'model_forecast',
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (month, model_name)
);

CREATE INDEX idx_forecast_series_month ON forecast_series (month);

-- ── 多模型预测序列（Model C/E: actual vs predicted sample）──────────────────
-- 存储各模型在测试集上的单条样本预测结果（idx 为样本序号）
CREATE TABLE prediction_series (
    id              BIGSERIAL PRIMARY KEY,
    model_name      TEXT NOT NULL,
    idx             INTEGER NOT NULL,
    actual_value    DOUBLE PRECISION NOT NULL,
    predicted_value DOUBLE PRECISION NOT NULL,
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (model_name, idx)
);

CREATE INDEX idx_prediction_series_model ON prediction_series (model_name);
