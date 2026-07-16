"""
backend/app.py — Flask REST API
"""
import os

from flask import Flask, jsonify, request
from flask_cors import CORS

import db
from job_runner import start_job

app = Flask(__name__)
CORS(app)

SCHEMA = os.getenv("POSTGRES_SCHEMA", "analytics")


def ok(data=None, **kwargs):
    return jsonify({"ok": True, "data": data, **kwargs})


def err(message: str, code: int = 400):
    return jsonify({"ok": False, "error": message}), code


@app.get("/api/health")
def health():
    try:
        db.query_one("SELECT 1")
        db_status = "ok"
    except Exception as e:
        db_status = str(e)
    return ok({"service": "order-analytics-api", "database": db_status})


@app.post("/api/jobs/etl")
def run_etl():
    try:
        job = start_job("etl")
        return ok({"job": job}), 202
    except RuntimeError as e:
        return err(str(e), 409)
    except Exception as e:
        return err(str(e), 500)


@app.post("/api/jobs/train")
def run_train():
    try:
        job = start_job("train")
        return ok({"job": job}), 202
    except RuntimeError as e:
        return err(str(e), 409)
    except Exception as e:
        return err(str(e), 500)


@app.get("/api/jobs")
def list_jobs():
    rows = db.query_all(
        f"SELECT id, job_type, status, started_at, finished_at, message "
        f"FROM {SCHEMA}.job_runs ORDER BY id DESC LIMIT 50"
    )
    return ok(rows)


@app.get("/api/summary")
def summary():
    # id 列是 BOOLEAN 主键，PostgreSQL 中用 IS TRUE 更明确
    row = db.query_one(f"SELECT * FROM {SCHEMA}.summary WHERE id IS TRUE")
    return ok(row)


@app.get("/api/stats/monthly")
def monthly_stats():
    rows = db.query_all(
        f"SELECT month, order_count, total_revenue, avg_order_value "
        f"FROM {SCHEMA}.monthly_stats ORDER BY month"
    )
    return ok(rows)


@app.get("/api/stats/cities")
def city_stats():
    rows = db.query_all(
        f"SELECT city, order_count, total_revenue, avg_rating "
        f"FROM {SCHEMA}.city_stats ORDER BY order_count DESC"
    )
    return ok(rows)


@app.get("/api/restaurants/top")
def top_restaurants():
    rows = db.query_all(
        f"SELECT restaurant_id, restaurant_name, city, order_count, "
        f"total_revenue, avg_rating, rank "
        f"FROM {SCHEMA}.top_restaurants ORDER BY rank"
    )
    return ok(rows)


@app.get("/api/stats/order-status")
def order_status_stats():
    rows = db.query_all(
        f"SELECT status, order_count, percentage "
        f"FROM {SCHEMA}.order_status_stats ORDER BY order_count DESC"
    )
    return ok(rows)


@app.get("/api/clusters")
def restaurant_clusters():
    rows = db.query_all(
        f"SELECT restaurant_id, restaurant_name, cluster, cluster_label, "
        f"order_count, avg_revenue, avg_rating "
        f"FROM {SCHEMA}.restaurant_clusters ORDER BY cluster, order_count DESC"
    )
    return ok(rows)


@app.get("/api/metrics")
def model_metrics():
    rows = db.query_all(
        f"SELECT model_name, metric_name, metric_value, details "
        f"FROM {SCHEMA}.model_metrics"
    )
    return ok(rows)


# ── 大屏扩展端点 ────────────────────────────────────────────────────────

@app.get("/api/analytics/rating-dist")
def rating_dist():
    rows = db.query_all(
        f"SELECT rating, order_count, avg_revenue "
        f"FROM {SCHEMA}.rating_distribution ORDER BY rating"
    )
    return ok(rows)


@app.get("/api/analytics/city-detail/<city>")
def city_detail_api(city: str):
    """单个城市的详情数据（月度数据、Top 餐厅、综合指标）"""
    # 注意：monthly_stats 是全局聚合，无城市维度；此处返回城市综合指标 + Top 餐厅
    top = db.query_all(
        f"SELECT restaurant_name, order_count, total_revenue, avg_rating "
        f"FROM {SCHEMA}.top_restaurants WHERE city = %s ORDER BY total_revenue DESC LIMIT 10",
        (city,)
    )
    city_info = db.query_one(
        f"SELECT city, order_count, total_revenue, avg_order_value, "
        f"avg_rating, avg_distance, avg_kpt, restaurant_count, customer_count "
        f"FROM {SCHEMA}.city_comprehensive WHERE city = %s",
        (city,)
    )
    city_stats = db.query_one(
        f"SELECT city, order_count, total_revenue, avg_rating "
        f"FROM {SCHEMA}.city_stats WHERE city = %s",
        (city,)
    )
    return ok({
        "top_restaurants": top,
        "city_info": city_info or city_stats or {},
    })


@app.get("/api/analytics/restaurant-detail/<rid>")
def restaurant_detail_api(rid: str):
    """单个餐厅详情"""
    info = db.query_one(
        f"SELECT * FROM {SCHEMA}.restaurant_clusters WHERE restaurant_id = %s",
        (rid,)
    )
    return ok(info)


@app.get("/api/analytics/cluster-detail/<int:cluster_id>")
def cluster_detail_api(cluster_id: int):
    """某个聚类的所有餐厅"""
    rows = db.query_all(
        f"SELECT restaurant_id, restaurant_name, cluster_label, order_count, avg_revenue, avg_rating "
        f"FROM {SCHEMA}.restaurant_clusters WHERE cluster = %s ORDER BY order_count DESC",
        (cluster_id,)
    )
    return ok(rows)


@app.get("/api/analytics/delivery")
def delivery_analysis():
    rows = db.query_all(
        f"SELECT delivery_type, order_count, avg_kpt_minutes, "
        f"avg_rider_wait_minutes, avg_distance_km, median_kpt, p95_kpt "
        f"FROM {SCHEMA}.delivery_stats ORDER BY order_count DESC"
    )
    return ok(rows)


@app.get("/api/analytics/hourly-heatmap")
def hourly_heatmap():
    rows = db.query_all(
        f"SELECT day_of_week, hour_of_day, order_count "
        f"FROM {SCHEMA}.hourly_heatmap ORDER BY day_of_week, hour_of_day"
    )
    return ok(rows)


@app.get("/api/analytics/cities")
def city_comprehensive():
    rows = db.query_all(
        f"SELECT city, order_count, total_revenue, avg_order_value, "
        f"avg_rating, avg_distance, avg_kpt, restaurant_count, customer_count "
        f"FROM {SCHEMA}.city_comprehensive ORDER BY total_revenue DESC"
    )
    return ok(rows)


@app.get("/api/analytics/customer-segments")
def customer_segments():
    rows = db.query_all(
        f"SELECT segment, customer_count, total_revenue, "
        f"avg_orders, avg_per_order "
        f"FROM {SCHEMA}.customer_segments ORDER BY customer_count DESC"
    )
    return ok(rows)


@app.get("/api/analytics/forecast-series")
def forecast_series():
    """月度预测 actual vs predicted 时序数据"""
    rows = db.query_all(
        f"SELECT month, actual_orders, predicted_orders, model_name "
        f"FROM {SCHEMA}.forecast_series ORDER BY month"
    )
    return ok(rows)


@app.get("/api/analytics/prediction-series/<model>")
def prediction_series_api(model: str):
    """获取指定模型的 actual vs predicted 对比数据"""
    rows = db.query_all(
        "SELECT model_name, idx, actual_value, predicted_value "
        f"FROM {SCHEMA}.prediction_series "
        "WHERE model_name = %s ORDER BY idx",
        (model,)
    )
    return ok(rows)


@app.get("/api/analytics/overview")
def analytics_overview():
    """大屏总览数据 — 单次请求返回所有核心指标"""
    summary = db.query_one(f"SELECT * FROM {SCHEMA}.summary WHERE id = TRUE")
    monthly = db.query_all(
        f"SELECT month, order_count, total_revenue, avg_order_value "
        f"FROM {SCHEMA}.monthly_stats ORDER BY month"
    )
    cities = db.query_all(
        f"SELECT * FROM {SCHEMA}.city_comprehensive ORDER BY total_revenue DESC LIMIT 10"
    )
    top = db.query_all(
        f"SELECT * FROM {SCHEMA}.top_restaurants ORDER BY rank LIMIT 15"
    )
    status = db.query_all(
        f"SELECT status, order_count, percentage FROM {SCHEMA}.order_status_stats"
    )
    clusters = db.query_all(
        f"SELECT cluster, cluster_label, count(*) as cnt, "
        f"avg(order_count) as avg_orders, avg(avg_revenue) as avg_rev "
        f"FROM {SCHEMA}.restaurant_clusters "
        f"GROUP BY cluster, cluster_label ORDER BY cluster"
    )
    rating = db.query_all(
        f"SELECT rating, order_count, avg_revenue FROM {SCHEMA}.rating_distribution ORDER BY rating"
    )
    delivery = db.query_all(
        f"SELECT * FROM {SCHEMA}.delivery_stats ORDER BY order_count DESC"
    )
    segments = db.query_all(
        f"SELECT * FROM {SCHEMA}.customer_segments ORDER BY customer_count DESC"
    )
    return ok({
        "summary": summary,
        "monthly": monthly,
        "cities": cities,
        "top_restaurants": top,
        "status": status,
        "clusters": clusters,
        "rating": rating,
        "delivery": delivery,
        "segments": segments,
    })


@app.get("/api/realtime/latest")
def realtime_latest():
    """实时流处理最新指标"""
    rows = db.query_all(
        "SELECT batch_id, batch_ts, batch_orders, batch_revenue, "
        "batch_avg_value, batch_avg_rating, city_breakdown, "
        "status_breakdown, top_restaurants, total_cumulative_orders "
        f"FROM {SCHEMA}.realtime_metrics ORDER BY id DESC LIMIT 5"
    )
    total = db.query_one(
        f"SELECT coalesce(sum(batch_orders), 0) as total_streamed "
        f"FROM {SCHEMA}.realtime_metrics"
    )
    return ok({"batches": rows, "total_streamed": total["total_streamed"] if total else 0})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
