"""
spark/jobs/analytics.py — 扩展数据分析作业
从 HDFS 清洗数据中生成：
  - 评分分布
  - 配送时效
  - 城市综合指标
  - 客户三维 RFM 分层（Recency + Frequency + Monetary）
  - 时段热力图（小时 × 星期）
"""
from pyspark.sql import functions as F

from common import HDFS_CLEAN_PATH, create_spark, write_spark_rows


def rating_distribution(clean):
    """评分分布 — 1.0~5.0 分桶"""
    return (
        clean.filter(F.col("rating").isNotNull() & (F.col("rating") > 0))
        .withColumn("rating_bucket", F.round(F.col("rating"), 0).cast("int"))
        .groupBy("rating_bucket")
        .agg(
            F.count("*").alias("order_count"),
            F.avg("total").alias("avg_revenue"),
        )
        .withColumnRenamed("rating_bucket", "rating")
        .orderBy("rating")
    )


def delivery_analysis(clean):
    """配送时效分析 — 按配送方式统计"""
    return (
        clean.groupBy("delivery")
        .agg(
            F.count("*").alias("order_count"),
            F.avg("kpt_duration").alias("avg_kpt_minutes"),
            F.avg("rider_wait_time").alias("avg_rider_wait_minutes"),
            F.avg("distance").alias("avg_distance_km"),
            F.expr("percentile_approx(kpt_duration, 0.5)").alias("median_kpt"),
            F.expr("percentile_approx(kpt_duration, 0.95)").alias("p95_kpt"),
        )
        .withColumnRenamed("delivery", "delivery_type")
    )


def city_comprehensive(clean):
    """城市综合指标 — 含客单价、配送距离、评分"""
    return (
        clean.groupBy("city")
        .agg(
            F.count("*").alias("order_count"),
            F.sum("total").alias("total_revenue"),
            F.avg("total").alias("avg_order_value"),
            F.avg("rating").alias("avg_rating"),
            F.avg("distance").alias("avg_distance"),
            F.avg("kpt_duration").alias("avg_kpt"),
            F.countDistinct("restaurant_id").alias("restaurant_count"),
            F.countDistinct("customer_id").alias("customer_count"),
        )
        .orderBy(F.desc("total_revenue"))
    )


def customer_rfm(clean):
    """
    客户三维 RFM 分层
    - Recency:   距最后下单天数（越小越活跃）
    - Frequency: 历史下单次数
    - Monetary:  历史总消费金额

    分层规则（综合打分 3~9 分）：
      VIP（高价值）: R≤14天 & F≥5单 & M≥均值
      高潜力:        R≤30天 & F≥2单
      成长客:        R≤90天
      休眠客:        R>90天
    """
    max_date = clean.agg(F.max("order_placed_at")).collect()[0][0]

    freq = (
        clean.groupBy("customer_id")
        .agg(
            F.count("*").alias("order_count"),
            F.sum("total").alias("total_spent"),
            F.avg("total").alias("avg_order_value"),
            F.max("order_placed_at").alias("last_order"),
        )
        .withColumn(
            "recency_days",
            F.datediff(F.lit(max_date), F.col("last_order")),
        )
    )

    # 计算全局均值用于 Monetary 判断
    avg_monetary = freq.agg(F.avg("total_spent")).collect()[0][0] or 0

    labelled = freq.withColumn(
        "segment",
        F.when(
            (F.col("recency_days") <= 14) &
            (F.col("order_count") >= 5) &
            (F.col("total_spent") >= avg_monetary),
            "VIP 高价值客户"
        ).when(
            (F.col("recency_days") <= 30) & (F.col("order_count") >= 2),
            "高潜力客户"
        ).when(
            F.col("recency_days") <= 90,
            "成长客户"
        ).otherwise("休眠客户"),
    )

    return (
        labelled.groupBy("segment")
        .agg(
            F.count("*").alias("customer_count"),
            F.sum("total_spent").alias("total_revenue"),
            F.avg("order_count").alias("avg_orders"),
            F.avg("avg_order_value").alias("avg_per_order"),
        )
        .orderBy(F.desc("customer_count"))
    )


def hourly_heatmap(clean):
    """
    时段热力图 — 按（星期几 × 小时）统计订单量
    day_of_week: 1=Sunday...7=Saturday（Spark 标准），转换为 0=Mon...6=Sun
    hour_of_day: 0-23
    """
    return (
        clean
        .filter(F.col("order_placed_at").isNotNull())
        .withColumn(
            "day_of_week",
            # Spark dayofweek: 1=Sun, 2=Mon,...,7=Sat → 转为 0=Mon,...,6=Sun
            F.when(F.dayofweek("order_placed_at") == 1, 6)
             .otherwise(F.dayofweek("order_placed_at") - 2),
        )
        .withColumn("hour_of_day", F.hour("order_placed_at"))
        .groupBy("day_of_week", "hour_of_day")
        .agg(F.count("*").alias("order_count"))
        .orderBy("day_of_week", "hour_of_day")
    )


def main():
    spark = create_spark("order-analytics-extended")
    spark.sparkContext.setLogLevel("WARN")

    clean = spark.read.parquet(HDFS_CLEAN_PATH).cache()
    print(f"数据行数：{clean.count()}")

    # 1. 评分分布
    rating = rating_distribution(clean)
    write_spark_rows(rating, "analytics.rating_distribution", [
        "rating", "order_count", "avg_revenue",
    ])
    print("✅ 评分分布")

    # 2. 配送时效
    delivery = delivery_analysis(clean)
    write_spark_rows(delivery, "analytics.delivery_stats", [
        "delivery_type", "order_count", "avg_kpt_minutes",
        "avg_rider_wait_minutes", "avg_distance_km", "median_kpt", "p95_kpt",
    ])
    print("✅ 配送时效分析")

    # 3. 城市综合指标
    city = city_comprehensive(clean)
    write_spark_rows(city, "analytics.city_comprehensive", [
        "city", "order_count", "total_revenue", "avg_order_value",
        "avg_rating", "avg_distance", "avg_kpt",
        "restaurant_count", "customer_count",
    ])
    print("✅ 城市综合指标")

    # 4. 客户三维 RFM 分层
    rfm = customer_rfm(clean)
    write_spark_rows(rfm, "analytics.customer_segments", [
        "segment", "customer_count", "total_revenue",
        "avg_orders", "avg_per_order",
    ])
    print("✅ 客户 RFM 三维分层")

    # 5. 时段热力图
    heatmap = hourly_heatmap(clean)
    write_spark_rows(heatmap, "analytics.hourly_heatmap", [
        "day_of_week", "hour_of_day", "order_count",
    ])
    print("✅ 时段热力图（7×24）")

    print("扩展分析完成！")
    spark.stop()


if __name__ == "__main__":
    main()
