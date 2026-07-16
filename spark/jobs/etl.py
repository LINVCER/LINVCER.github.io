"""
spark/jobs/etl.py — 外卖订单数据清洗 ETL 作业

流程：CSV → 清洗 → HDFS Parquet → PostgreSQL 聚合结果
"""
from pyspark.sql import functions as F
from pyspark.sql.window import Window

from common import (
    HDFS_CLEAN_PATH,
    HDFS_RAW_PATH,
    create_spark,
    write_spark_rows,
)

# 12 个月模拟数据（59,058 行，完整一年季节性）
DATA_FILE = "/data/order-analytics/raw/synthetic_12months.csv"

COL_MAP = {
    "Restaurant ID": "restaurant_id",
    "Restaurant name": "restaurant_name",
    "Subzone": "subzone",
    "City": "city",
    "Order ID": "order_id",
    "Order Placed At": "order_placed_at",
    "Order Status": "order_status",
    "Delivery": "delivery",
    "Distance": "distance",
    "Items in order": "items",
    "Bill subtotal": "bill_subtotal",
    "Packaging charges": "packaging_charges",
    "Total": "total",
    "Rating": "rating",
    "Customer ID": "customer_id",
    "KPT duration (minutes)": "kpt_duration",
    "Rider wait time (minutes)": "rider_wait_time",
}


def read_raw_data(spark):
    raw = (
        spark.read
        .option("header", True)
        .option("multiLine", True)
        .option("mode", "PERMISSIVE")
        .csv(DATA_FILE)
    )
    for old, new in COL_MAP.items():
        raw = raw.withColumnRenamed(old, new)
    return raw


def clean_data(raw):
    """
    数据清洗：
    - distance/items 字段使用 regexp_replace 去除单位字符，确保可转换为数值
    - 过滤空 order_id 和无效 total
    """
    return (
        raw
        .withColumn("restaurant_name", F.trim(F.col("restaurant_name")))
        .withColumn("city", F.trim(F.col("city")))
        .withColumn("order_placed_at", F.to_timestamp("order_placed_at", "hh:mm a, MMMM dd yyyy"))
        .withColumn("total", F.col("total").cast("double"))
        .withColumn("bill_subtotal", F.col("bill_subtotal").cast("double"))
        .withColumn("rating", F.col("rating").cast("double"))
        .withColumn("kpt_duration", F.col("kpt_duration").cast("double"))
        .withColumn("rider_wait_time", F.col("rider_wait_time").cast("double"))
        # ── 修复：distance 字段去除 "km"、空格等非数值字符 ─────────────────
        .withColumn(
            "distance",
            F.regexp_replace(F.col("distance").cast("string"), "[^0-9.]", "").cast("double"),
        )
        # ── 修复：items 字段去除非数字字符（如括号、描述文字等） ───────────
        .withColumn(
            "items",
            F.regexp_replace(F.col("items").cast("string"), "[^0-9]", "").cast("int"),
        )
        .filter(F.col("order_id").isNotNull())
        .filter(F.col("total").isNotNull() & (F.col("total") > 0))
        .cache()
    )


def write_to_postgres(clean):
    total_orders = clean.count()
    total_revenue = clean.agg(F.sum("total")).collect()[0][0] or 0
    avg_order_value = total_revenue / total_orders if total_orders else 0
    unique_restaurants = clean.select("restaurant_id").distinct().count()
    unique_customers = clean.select("customer_id").distinct().count()
    avg_rating = clean.filter(F.col("rating").isNotNull()).agg(F.avg("rating")).collect()[0][0]
    delivered = clean.filter(F.col("order_status") == "Delivered").count()
    delivery_rate = delivered / total_orders if total_orders else 0

    # ── 新增：SLA 达标率（KPT < 60 分钟占比） ────────────────────────────
    kpt_valid = clean.filter(F.col("kpt_duration").isNotNull())
    kpt_total = kpt_valid.count()
    kpt_sla = kpt_valid.filter(F.col("kpt_duration") < 60).count()
    sla_rate = kpt_sla / kpt_total if kpt_total > 0 else None

    summary_df = clean.sparkSession.createDataFrame([(
        True, total_orders, float(total_revenue), float(avg_order_value),
        unique_restaurants, unique_customers, avg_rating, delivery_rate, sla_rate,
    )], [
        "id", "total_orders", "total_revenue", "avg_order_value",
        "unique_restaurants", "unique_customers", "avg_rating", "delivery_rate", "sla_rate",
    ])
    write_spark_rows(summary_df, "analytics.summary", [
        "id", "total_orders", "total_revenue", "avg_order_value",
        "unique_restaurants", "unique_customers", "avg_rating", "delivery_rate", "sla_rate",
    ])

    monthly = (
        clean
        .withColumn("month", F.trunc("order_placed_at", "month"))
        .filter(F.col("month").isNotNull())
        .groupBy("month")
        .agg(
            F.count("*").alias("order_count"),
            F.sum("total").alias("total_revenue"),
            F.avg("total").alias("avg_order_value"),
        )
        .orderBy("month")
    )
    write_spark_rows(monthly, "analytics.monthly_stats", [
        "month", "order_count", "total_revenue", "avg_order_value",
    ])

    city = (
        clean.groupBy("city")
        .agg(
            F.count("*").alias("order_count"),
            F.sum("total").alias("total_revenue"),
            F.avg("rating").alias("avg_rating"),
        )
        .orderBy(F.desc("order_count"))
    )
    write_spark_rows(city, "analytics.city_stats", [
        "city", "order_count", "total_revenue", "avg_rating",
    ])

    window = Window.orderBy(F.desc("total_revenue"))
    top_restaurants = (
        clean.groupBy("restaurant_id", "restaurant_name", "city")
        .agg(
            F.count("*").alias("order_count"),
            F.sum("total").alias("total_revenue"),
            F.avg("rating").alias("avg_rating"),
        )
        .withColumn("rank", F.row_number().over(window))
        .filter(F.col("rank") <= 20)
    )
    write_spark_rows(top_restaurants, "analytics.top_restaurants", [
        "restaurant_id", "restaurant_name", "city",
        "order_count", "total_revenue", "avg_rating", "rank",
    ])

    status_total = clean.count()
    status_stats = (
        clean.groupBy("order_status")
        .agg(F.count("*").alias("order_count"))
        .withColumn("percentage", F.col("order_count") / status_total)
        .withColumnRenamed("order_status", "status")
    )
    write_spark_rows(status_stats, "analytics.order_status_stats", [
        "status", "order_count", "percentage",
    ])


def main():
    spark = create_spark("order-analytics-etl")
    spark.sparkContext.setLogLevel("WARN")

    raw = read_raw_data(spark).cache()
    print(f"原始数据行数：{raw.count()}")

    raw.write.mode("overwrite").parquet(HDFS_RAW_PATH)
    print(f"已写入 HDFS 原始层：{HDFS_RAW_PATH}")

    clean = clean_data(raw)
    print(f"清洗后数据行数：{clean.count()}")

    # 验证字段清洗效果
    dist_null = clean.filter(F.col("distance").isNull()).count()
    items_null = clean.filter(F.col("items").isNull()).count()
    print(f"distance 空值：{dist_null}，items 空值：{items_null}")

    clean.write.mode("overwrite").partitionBy("city").parquet(HDFS_CLEAN_PATH)
    print(f"已写入 HDFS 清洗层：{HDFS_CLEAN_PATH}")

    # ── 核心聚合写入 PostgreSQL ────────────────────────────────────────────
    write_to_postgres(clean)
    print("核心 ETL 聚合完成。")

    # ── 扩展聚合（原 analytics.py，集成到 ETL 管道） ─────────────────────
    from analytics import (
        rating_distribution, delivery_analysis,
        city_comprehensive, customer_rfm, hourly_heatmap,
    )

    rating = rating_distribution(clean)
    write_spark_rows(rating, "analytics.rating_distribution", [
        "rating", "order_count", "avg_revenue",
    ])
    print("评分分布完成。")

    delivery = delivery_analysis(clean)
    write_spark_rows(delivery, "analytics.delivery_stats", [
        "delivery_type", "order_count", "avg_kpt_minutes",
        "avg_rider_wait_minutes", "avg_distance_km", "median_kpt", "p95_kpt",
    ])
    print("配送时效分析完成。")

    city = city_comprehensive(clean)
    write_spark_rows(city, "analytics.city_comprehensive", [
        "city", "order_count", "total_revenue", "avg_order_value",
        "avg_rating", "avg_distance", "avg_kpt",
        "restaurant_count", "customer_count",
    ])
    print("城市综合指标完成。")

    rfm = customer_rfm(clean)
    write_spark_rows(rfm, "analytics.customer_segments", [
        "segment", "customer_count", "total_revenue",
        "avg_orders", "avg_per_order",
    ])
    print("客户 RFM 分层完成。")

    heatmap = hourly_heatmap(clean)
    write_spark_rows(heatmap, "analytics.hourly_heatmap", [
        "day_of_week", "hour_of_day", "order_count",
    ])
    print("时段热力图（7×24）完成。")

    print("ETL 全流程完成。")
    spark.stop()


if __name__ == "__main__":
    main()
