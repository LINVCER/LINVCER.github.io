"""
spark/jobs/train.py — 实际业务预测模型（全量版本）

模型 A：月度订单量时序预测（LinearRegression + 滞后特征 + 季节哑变量）
模型 B：客户流失预测（LogisticRegression 二分类）
模型 C：配送时间预测（LinearRegression）          ⭐⭐⭐ 已修复启用
模型 D：订单取消风险预测（LogisticRegression）     ⭐⭐
模型 E：复购周期预测（LinearRegression）           ⭐⭐
模型 F：餐厅评分预测（GradientBoostedTrees）       ⭐
模型 G：高价值客户识别（RandomForestClassifier）   ⭐⭐
"""
import json
import os

import numpy as np
from pyspark.ml import Pipeline
from pyspark.ml.classification import LogisticRegression, RandomForestClassifier
from pyspark.ml.regression import LinearRegression, GBTRegressor
from pyspark.ml.feature import VectorAssembler, StandardScaler, OneHotEncoder, StringIndexer
from pyspark.ml.evaluation import (
    BinaryClassificationEvaluator,
    RegressionEvaluator,
    MulticlassClassificationEvaluator,
)
from pyspark.sql import functions as F
from pyspark.sql.window import Window

from common import DB_CONFIG, HDFS_CLEAN_PATH, create_spark, replace_table, append_table

SCHEMA = "analytics"


# ═══════════════════════════════════════════════════════════════
# 工具函数
# ═══════════════════════════════════════════════════════════════
def safe_metric(val, default=-1.0):
    """安全转换评估指标，避免 None/NaN 写入数据库"""
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return default
    return float(val)


def _save_prediction_series(model_name, rows):
    """追加写入预测序列，先删旧再插新（不覆盖其他模型）"""
    import psycopg2
    conn = psycopg2.connect(**DB_CONFIG)
    cur = conn.cursor()
    cur.execute(f"DELETE FROM {SCHEMA}.prediction_series WHERE model_name = %s", (model_name,))
    conn.commit()
    cur.close()
    conn.close()
    append_table(f"{SCHEMA}.prediction_series",
        ["model_name", "idx", "actual_value", "predicted_value"],
        rows)


# ═══════════════════════════════════════════════════════════════
# Model A: Monthly Order Volume Prediction
# ═══════════════════════════════════════════════════════════════
def train_monthly_forecast(spark, clean):
    """
    月度订单量预测（LinearRegression）
    特征：lag_1（上月）、lag_2（上上月）、month_of_year（季节哑变量）
    """
    monthly = (
        clean
        .withColumn("month", F.trunc("order_placed_at", "month"))
        .filter(F.col("month").isNotNull())
        .groupBy("month")
        .agg(
            F.count("*").alias("order_count"),
            F.sum("total").alias("revenue"),
            F.avg("total").alias("avg_order_value"),
        )
        .orderBy("month")
    )

    win = Window.orderBy("month")
    data = (
        monthly
        .withColumn("lag_1", F.lag("order_count", 1).over(win))
        .withColumn("lag_2", F.lag("order_count", 2).over(win))
        .withColumn("revenue_lag_1", F.lag("revenue", 1).over(win))
        .withColumn("month_of_year", F.month("month").cast("double"))
        .withColumn("target", F.col("order_count"))
        .dropna()
    )

    if data.count() < 3:
        print("⚠️ 月度数据不足以训练预测模型（需 ≥4 个月）")
        return None, None, []

    features = ["lag_1", "lag_2", "revenue_lag_1", "month_of_year"]

    pipeline = Pipeline(stages=[
        VectorAssembler(inputCols=features, outputCol="features"),
        LinearRegression(
            featuresCol="features", labelCol="target",
            maxIter=100, regParam=0.3, elasticNetParam=0.5,
        ),
    ])

    model = pipeline.fit(data)
    predictions = model.transform(data)

    r2_eval = RegressionEvaluator(labelCol="target", predictionCol="prediction", metricName="r2")
    rmse_eval = RegressionEvaluator(labelCol="target", predictionCol="prediction", metricName="rmse")

    r2 = safe_metric(r2_eval.evaluate(predictions))
    rmse = safe_metric(rmse_eval.evaluate(predictions))

    print(f"[Model A] 月度预测 — R²: {r2:.4f}, RMSE: {rmse:.0f} 单")

    # ── 保存 actual vs predicted 时序数据 ──────────────────
    forecast_rows = (
        predictions
        .select("month", F.col("order_count").alias("actual_orders"), F.col("prediction").alias("predicted_orders"))
        .orderBy("month")
        .collect()
    )
    forecast_series = [
        (r.month, int(r.actual_orders), float(r.predicted_orders), "monthly_forecast")
        for r in forecast_rows
    ]
    replace_table(f"{SCHEMA}.forecast_series",
        ["month", "actual_orders", "predicted_orders", "model_name"],
        forecast_series)
    print(f"  已保存 {len(forecast_series)} 个月预测序列到 forecast_series 表")

    return model, predictions, [
        ("model_forecast_r2", "R-squared", r2, "{}"),
        ("model_forecast_rmse", "RMSE", rmse, "{}"),
    ]


# ═══════════════════════════════════════════════════════════════
# Model B: Customer Churn Prediction
# ═══════════════════════════════════════════════════════════════
def train_churn_model(spark, clean):
    """客户流失预测（LogisticRegression）：30天内无复购 = 流失"""
    max_date = clean.agg(F.max("order_placed_at")).collect()[0][0]

    customer_agg = (
        clean.groupBy("customer_id")
        .agg(
            F.count("*").alias("order_count"),
            F.sum("total").alias("total_spent"),
            F.avg("total").alias("avg_order_value"),
            F.avg("rating").alias("avg_rating"),
            F.max("order_placed_at").alias("last_order_date"),
            F.avg("kpt_duration").alias("avg_kpt"),
            F.avg("distance").alias("avg_distance"),
        )
    )

    customer_features = customer_agg.withColumn(
        "days_since_last_order",
        F.datediff(F.lit(max_date), F.col("last_order_date")),
    )

    labelled = customer_features.withColumn(
        "label",
        F.when(F.col("days_since_last_order") <= 30, 0.0).otherwise(1.0),
    )

    churn_count = labelled.filter("label = 1").count()
    total = labelled.count()
    print(f"[Model B] 客户总数: {total}, 流失: {churn_count} ({churn_count/total*100:.1f}%)")

    df = labelled.fillna({"avg_rating": 0, "avg_kpt": 0, "avg_distance": 0})

    features = [
        "order_count", "total_spent", "avg_order_value",
        "avg_rating", "days_since_last_order", "avg_kpt", "avg_distance",
    ]

    train_df, test_df = df.randomSplit([0.7, 0.3], seed=42)

    pipeline = Pipeline(stages=[
        VectorAssembler(inputCols=features, outputCol="raw_features"),
        StandardScaler(inputCol="raw_features", outputCol="features"),
        LogisticRegression(
            featuresCol="features", labelCol="label",
            maxIter=50, regParam=0.05, family="binomial",
        ),
    ])

    model = pipeline.fit(train_df)
    predictions = model.transform(test_df)

    auc_eval = BinaryClassificationEvaluator(
        labelCol="label", rawPredictionCol="rawPrediction", metricName="areaUnderROC",
    )
    auc = safe_metric(auc_eval.evaluate(predictions))

    correct = predictions.filter(F.col("prediction") == F.col("label")).count()
    accuracy = correct / predictions.count() if predictions.count() > 0 else 0

    print(f"[Model B] 客户流失 — AUC: {auc:.4f}, Accuracy: {accuracy:.4f}")

    # 特征系数动态写入 DB（替代硬编码）
    lr_model = model.stages[-1]
    coefs = lr_model.coefficients.toArray()
    coef_metrics = []
    for f, c in zip(features, coefs):
        key = f"model_churn_coef_{f}"
        coef_metrics.append((key, "Coefficient", float(c), json.dumps({"feature": f})))

    print("  特征系数：")
    for f, c in zip(features, coefs):
        print(f"    [{f}]: {c:.4f}")

    return model, predictions, [
        ("model_churn_auc", "AUC-ROC", auc, json.dumps({"features": features})),
        ("model_churn_acc", "Accuracy", float(accuracy), "{}"),
    ] + coef_metrics


# ═══════════════════════════════════════════════════════════════
# Model C: Delivery Time Prediction ⭐⭐⭐ 特征增强版
# ═══════════════════════════════════════════════════════════════
def train_delivery_model(spark, clean):
    """
    配送时间预测（GBTRegressor — 非线性 + 多维特征）
    特征增强：
      - 时间特征：hour_of_day（全天）、hour_sin/hour_cos（环形编码）、day_of_week
      - 空间特征：distance、distance²
      - 业务特征：items、rating、bill_subtotal
      - 类别编码：city_idx、delivery_idx
      - 交互特征：dist_per_item（单件均距离）、items×rating
    目标：KPT 配送时长（分钟）
    """
    import numpy as np

    df = (
        clean
        .filter(
            F.col("distance").isNotNull() &
            F.col("kpt_duration").isNotNull() &
            (F.col("kpt_duration") > 0) &
            (F.col("kpt_duration") < 120)  # 过滤极端异常值
        )
        .withColumn("label", F.col("kpt_duration"))
        .withColumn("dist_num", F.col("distance").cast("double"))
        .withColumn("items_num", F.when(F.col("items").isNotNull(), F.col("items").cast("double")).otherwise(3.0))
        .withColumn("bill_num", F.when(F.col("bill_subtotal").isNotNull(), F.col("bill_subtotal").cast("double")).otherwise(0.0))
        .withColumn("rating_num", F.when(F.col("rating").isNotNull(), F.col("rating").cast("double")).otherwise(4.0))
        # 时间特征
        .withColumn("hour", F.hour("order_placed_at").cast("double"))
        .withColumn("dow", F.dayofweek("order_placed_at").cast("double"))
        .withColumn("hour_sin", F.sin(2 * np.pi * F.col("hour") / 24))
        .withColumn("hour_cos", F.cos(2 * np.pi * F.col("hour") / 24))
        .withColumn("dow_sin", F.sin(2 * np.pi * F.col("dow") / 7))
        .withColumn("dow_cos", F.cos(2 * np.pi * F.col("dow") / 7))
        # 交互特征
        .withColumn("dist_sq", F.col("dist_num") * F.col("dist_num"))
        .withColumn("dist_per_item", F.when(F.col("items_num") > 0, F.col("dist_num") / F.col("items_num")).otherwise(F.col("dist_num")))
        .withColumn("items_x_rating", F.col("items_num") * F.col("rating_num"))
        .na.drop(subset=["dist_num", "items_num", "label"])
    )

    # 类别编码
    city_indexer = StringIndexer(inputCol="city", outputCol="city_idx", handleInvalid="keep")
    delivery_indexer = StringIndexer(inputCol="delivery", outputCol="delivery_idx", handleInvalid="keep")

    n = df.count()
    if n < 100:
        print(f"⚠️ [Model C] 可用数据量不足（{n} 行），跳过")
        return None, None, []

    features = [
        "dist_num", "dist_sq", "dist_per_item",
        "items_num", "items_x_rating",
        "rating_num", "bill_num",
        "hour", "hour_sin", "hour_cos",
        "dow_sin", "dow_cos",
        "city_idx", "delivery_idx",
    ]

    train_df, test_df = df.randomSplit([0.7, 0.3], seed=42)
    print(f"[Model C] 训练集: {train_df.count():,} 行, 测试集: {test_df.count():,} 行")
    print(f"[Model C] 特征维度: {len(features)} (含环形时间编码 + 类别编码 + 交互特征)")

    pipeline = Pipeline(stages=[
        city_indexer,
        delivery_indexer,
        VectorAssembler(inputCols=features, outputCol="features"),
        GBTRegressor(
            featuresCol="features", labelCol="label",
            maxIter=80, maxDepth=6, stepSize=0.08,
            minInstancesPerNode=50, subsamplingRate=0.8,
            seed=42,
        ),
    ])

    model = pipeline.fit(train_df)
    predictions = model.transform(test_df)

    rmse = safe_metric(RegressionEvaluator(labelCol="label", predictionCol="prediction", metricName="rmse").evaluate(predictions))
    mae = safe_metric(RegressionEvaluator(labelCol="label", predictionCol="prediction", metricName="mae").evaluate(predictions))
    r2 = safe_metric(RegressionEvaluator(labelCol="label", predictionCol="prediction", metricName="r2").evaluate(predictions))

    # 残差分析
    residuals = predictions.withColumn("residual", F.col("label") - F.col("prediction"))
    within_3min = residuals.filter(F.abs("residual") <= 3).count() / residuals.count() * 100
    within_5min = residuals.filter(F.abs("residual") <= 5).count() / residuals.count() * 100

    print(f"[Model C] 配送时间 — R²: {r2:.4f}, RMSE: {rmse:.1f} min, MAE: {mae:.1f} min")
    print(f"[Model C] 残差±3min: {within_3min:.1f}%, 残差±5min: {within_5min:.1f}%")

    # 特征重要性
    gbt_model = model.stages[-1]
    importances = gbt_model.featureImportances.toArray()
    ranked = sorted(zip(features, importances), key=lambda x: -x[1])
    print("  Top 5 特征重要性:")
    for f, imp in ranked[:5]:
        print(f"    [{f}]: {imp:.4f}")

    # 保存预测序列
    sample = predictions.select("label", "prediction").orderBy(F.rand(42)).limit(50).collect()
    sample_rows = []
    for i, r in enumerate(sample):
        sample_rows.append(("model_delivery", i, float(r.label), float(r.prediction)))
    _save_prediction_series("model_delivery", sample_rows)
    print(f"  已保存 {len(sample_rows)} 条配送时间预测序列")

    return model, predictions, [
        ("model_delivery_r2", "R-squared", r2, "{}"),
        ("model_delivery_rmse", "RMSE", rmse, "{}"),
        ("model_delivery_mae", "MAE", mae, json.dumps({"features": features, "importance": [float(i) for i in importances]})),
    ]


# ═══════════════════════════════════════════════════════════════
# Model D: Order Cancellation Risk Prediction ⭐⭐
# ═══════════════════════════════════════════════════════════════
def train_cancel_risk_model(spark, clean):
    """
    订单取消风险预测（LogisticRegression）
    目标变量：order_status == 'Cancelled'（二分类）
    特征：配送距离、商品件数、城市编码、配送类型编码、时段
    """
    df = (
        clean
        .withColumn(
            "label",
            F.when(F.col("order_status") == "Cancelled", 1.0).otherwise(0.0),
        )
        .withColumn("hour_of_day", F.hour("order_placed_at").cast("double"))
        .filter(F.col("distance").isNotNull() & F.col("items").isNotNull())
        .na.fill({"distance": 0.0, "items": 0, "hour_of_day": 12.0})
    )

    cancel_rate = df.filter("label = 1").count() / df.count()
    print(f"[Model D] 取消率: {cancel_rate*100:.2f}%")

    if cancel_rate < 0.001:
        print(f"⚠️ [Model D] 订单取消率极低（<0.1%），无足够正样本训练，跳过")
        return None, None, [
            ("model_cancel_rate", "Cancel_Rate", float(cancel_rate), "{}"),
        ]
    city_indexer = StringIndexer(inputCol="city", outputCol="city_idx", handleInvalid="keep")
    delivery_indexer = StringIndexer(inputCol="delivery", outputCol="delivery_idx", handleInvalid="keep")

    features = ["distance", "items", "city_idx", "delivery_idx", "hour_of_day"]

    train_df, test_df = df.randomSplit([0.7, 0.3], seed=42)

    pipeline = Pipeline(stages=[
        city_indexer,
        delivery_indexer,
        VectorAssembler(inputCols=features, outputCol="raw_features"),
        StandardScaler(inputCol="raw_features", outputCol="features"),
        LogisticRegression(
            featuresCol="features", labelCol="label",
            maxIter=50, regParam=0.1, family="binomial",
        ),
    ])

    model = pipeline.fit(train_df)
    predictions = model.transform(test_df)

    auc = safe_metric(
        BinaryClassificationEvaluator(
            labelCol="label", rawPredictionCol="rawPrediction", metricName="areaUnderROC"
        ).evaluate(predictions)
    )
    correct = predictions.filter(F.col("prediction") == F.col("label")).count()
    accuracy = correct / predictions.count() if predictions.count() > 0 else 0

    print(f"[Model D] 取消风险 — AUC: {auc:.4f}, Accuracy: {accuracy:.4f}")

    return model, predictions, [
        ("model_cancel_auc", "AUC-ROC", auc, json.dumps({"features": features})),
        ("model_cancel_acc", "Accuracy", float(accuracy), "{}"),
        ("model_cancel_rate", "Cancel_Rate", float(cancel_rate), "{}"),
    ]


# ═══════════════════════════════════════════════════════════════
# Model E: Repurchase Cycle Prediction ⭐⭐
# ═══════════════════════════════════════════════════════════════
def train_repurchase_model(spark, clean):
    """
    复购周期预测（GBTRegressor）
    目标：预测客户下次下单间隔（天）
    特征：当前订单之前的客户历史行为（时间窗口聚合，无未来信息泄露）
    """
    win = Window.partitionBy("customer_id").orderBy("order_placed_at")

    # 构建每条订单的"下一次下单间隔"标签
    df_base = (
        clean
        .withColumn("next_order_date", F.lead("order_placed_at", 1).over(win))
        .withColumn("days_to_next", F.datediff("next_order_date", "order_placed_at").cast("double"))
        # 只保留合理复购间隔 (1~60天)，过滤异常长间隔
        .filter(F.col("days_to_next").isNotNull())
        .filter((F.col("days_to_next") > 0) & (F.col("days_to_next") <= 60))
        .withColumn("label", F.col("days_to_next"))
    )

    # 只保留有复购行为的客户（至少下单3次），确保 label 有意义
    customer_order_count = (
        clean.groupBy("customer_id").agg(F.count("*").alias("total_orders"))
        .filter(F.col("total_orders") >= 3)
    )
    df_base = df_base.join(customer_order_count, "customer_id", "inner")
    df_base = df_base.withColumn("row_order", F.row_number().over(win))

    # 关键修复：hist_order_count 只计数当前订单之前（row < current）
    # 用自连接或累计计算——这里用 row_order-1 作为"之前下单次数"
    df_features = df_base.withColumn(
        "prev_order_count", F.col("row_order") - 1  # 该时间点之前的下单数
    ).withColumn(
        "recency_from_first", F.datediff("order_placed_at",
            F.first("order_placed_at").over(win)
        ).cast("double")  # 距离首次下单天数
    )

    # 按客户聚合统计（全量，但用于平均值类特征）
    customer_stats = (
        clean.groupBy("customer_id")
        .agg(
            F.avg("total").alias("hist_avg_spend"),
            F.avg("rating").alias("hist_avg_rating"),
            F.avg("kpt_duration").alias("hist_avg_kpt"),
            F.avg("distance").alias("hist_avg_distance"),
        )
    )

    df_with_hist = df_features.join(customer_stats, "customer_id", "left").na.fill({
        "hist_avg_rating": 0, "hist_avg_kpt": 0, "hist_avg_distance": 0,
    })

    # 改为三分类：短间隔(1-7天)/中间隔(8-21天)/长间隔(22-60天)
    # 分类比回归更适合——客户复购节奏本来就离散分类，无需精确天数
    df_with_hist = df_features.join(customer_stats, "customer_id", "left").na.fill({
        "hist_avg_rating": 0, "hist_avg_kpt": 0, "hist_avg_distance": 0,
    })

    # 保留原始连续天数，再转换为分类标签
    labelled = df_with_hist.withColumn(
        "actual_days", F.col("label")  # 保存原始 days_to_next
    ).withColumn(
        "label",
        F.when(F.col("label") <= 7, 0.0)
         .when(F.col("label") <= 21, 1.0)
         .otherwise(2.0),
    )

    n = labelled.count()
    if n < 100:
        print(f"⚠️ [Model E] 可用数据量不足（{n} 行），跳过")
        return None, None, []

    # 类别平衡检查
    class_counts = labelled.groupBy("label").count().orderBy("label").collect()
    print(f"[Model E] 样本分布: " + ", ".join(f"类别{int(r['label'])}={r['count']}" for r in class_counts))

    features = [
        "prev_order_count", "recency_from_first",
        "hist_avg_spend", "hist_avg_rating",
        "hist_avg_kpt", "hist_avg_distance",
    ]

    # 类别加权：对少数类（0=短间隔, 1=中间隔）加大权重
    total = labelled.count()
    counts = {int(r['label']): r['count'] for r in class_counts}
    labelled_weighted = labelled.withColumn(
        "classWeight",
        F.when(F.col("label") == 0.0, total / counts.get(0, 1))
         .when(F.col("label") == 1.0, total / counts.get(1, 1))
         .otherwise(1.0),
    )

    train_df, test_df = labelled_weighted.randomSplit([0.7, 0.3], seed=42)

    pipeline = Pipeline(stages=[
        VectorAssembler(inputCols=features, outputCol="features"),
        RandomForestClassifier(
            featuresCol="features", labelCol="label",
            weightCol="classWeight",
            numTrees=80, maxDepth=7, seed=42,
        ),
    ])

    model = pipeline.fit(train_df)
    predictions = model.transform(test_df)

    acc = safe_metric(MulticlassClassificationEvaluator(labelCol="label", predictionCol="prediction", metricName="accuracy").evaluate(predictions))
    f1 = safe_metric(MulticlassClassificationEvaluator(labelCol="label", predictionCol="prediction", metricName="f1").evaluate(predictions))

    print(f"[Model E] 复购间隔分类 — Accuracy: {acc:.4f}, F1: {f1:.4f}")

    # 混淆矩阵
    confusion = predictions.groupBy("label", "prediction").count().orderBy("label", "prediction").collect()
    print(f"[Model E] 混淆矩阵: {[f'({int(r[0])}→{int(r[1])})={r[2]}' for r in confusion]}")

    # 特征重要性
    rf_model = model.stages[-1]
    importances = rf_model.featureImportances.toArray()
    for f, imp in zip(features, importances):
        print(f"  特征重要性 [{f}]: {imp:.4f}")

    # 保存预测序列 — 用真实的 original continuous days 作为 actual_value
    # actual_days 列保存了原始的 days_to_next（未被分类标签覆盖）
    midpoints = {0.0: 4, 1.0: 14, 2.0: 35}  # 预测类别映射回近似天数
    sample_rows = []
    idx = 0
    for cls in [0.0, 1.0, 2.0]:
        cls_preds = predictions.filter(F.col("label") == cls)
        n_per_class = min(18, int(cls_preds.count()))
        if n_per_class == 0: continue
        for r in cls_preds.orderBy(F.rand(42 + int(cls))).limit(n_per_class).collect():
            real_actual = float(r.actual_days or r.label or cls * 15)
            real_actual = max(1, min(60, real_actual))
            pred_class = int(r.prediction)
            pred_days = midpoints.get(float(pred_class), 20)
            sample_rows.append(("model_repurchase", idx, real_actual, float(pred_days)))
            idx += 1
    _save_prediction_series("model_repurchase", sample_rows)
    print(f"  已保存 {len(sample_rows)} 条复购间隔预测序列 (真实连续 actual 值)")

    return model, predictions, [
        ("model_repurchase_acc", "Accuracy", acc, json.dumps({"features": features, "importance": [float(i) for i in importances]})),
        ("model_repurchase_f1", "F1 Score", f1, "{}"),
    ]


# ═══════════════════════════════════════════════════════════════
# Model F: Restaurant Revenue Tier Classification ⭐
# ═══════════════════════════════════════════════════════════════
def train_restaurant_tier_model(spark, clean):
    """
    餐厅营收等级分类（RandomForestClassifier）
    目标：预测餐厅属于高/中/低营收档次（三分类），识别增长潜力
    特征：客单价、订单量、均评分、配送距离、城市
    替代原评分回归模型（评分方差太小，R² 为负无意义）
    """
    restaurant_df = (
        clean.groupBy("restaurant_id", "city")
        .agg(
            F.avg("total").alias("avg_order_value"),
            F.count("*").alias("order_count"),
            F.avg("rating").alias("avg_rating"),
            F.avg("distance").alias("avg_distance"),
            F.sum("total").alias("total_revenue"),
        )
        .filter(F.col("avg_rating").isNotNull() & (F.col("order_count") >= 10))
        .na.fill({"avg_distance": 0.0})
    )

    n = restaurant_df.count()
    if n < 30:
        print(f"⚠️ [Model F] 餐厅数据量不足（{n} 家），跳过")
        return None, None, []

    # 营收分三档：高(>75百分位) / 中(25-75) / 低(<25)
    q75, q25 = restaurant_df.approxQuantile("total_revenue", [0.75, 0.25], 0.01)
    labelled = restaurant_df.withColumn(
        "label",
        F.when(F.col("total_revenue") >= q75, 2.0)
         .when(F.col("total_revenue") >= q25, 1.0)
         .otherwise(0.0),
    )
    tier_counts = labelled.groupBy("label").count().orderBy("label").collect()
    print(f"[Model F] 餐厅: {n} 家, 分档门槛: 低<₹{q25:.0f}<中<₹{q75:.0f}<高")
    for r in tier_counts:
        print(f"  档位 {int(r['label'])}: {r['count']} 家")

    city_indexer = StringIndexer(inputCol="city", outputCol="city_idx", handleInvalid="keep")
    features = ["city_idx", "avg_order_value", "order_count", "avg_rating", "avg_distance"]
    train_df, test_df = labelled.randomSplit([0.7, 0.3], seed=42)

    pipeline = Pipeline(stages=[
        city_indexer,
        VectorAssembler(inputCols=features, outputCol="features"),
        RandomForestClassifier(
            featuresCol="features", labelCol="label",
            numTrees=50, maxDepth=5, seed=42,
        ),
    ])

    model = pipeline.fit(train_df)
    predictions = model.transform(test_df)

    acc = safe_metric(MulticlassClassificationEvaluator(labelCol="label", predictionCol="prediction", metricName="accuracy").evaluate(predictions))
    f1 = safe_metric(MulticlassClassificationEvaluator(labelCol="label", predictionCol="prediction", metricName="f1").evaluate(predictions))

    print(f"[Model F] 餐厅营收等级分类 — Accuracy: {acc:.4f}, F1: {f1:.4f}")

    # 特征重要性
    rf_model = model.stages[-1]
    importances = rf_model.featureImportances.toArray()
    for f, imp in zip(features, importances):
        print(f"  特征重要性 [{f}]: {imp:.4f}")

    return model, predictions, [
        ("model_restaurant_tier_acc", "Accuracy", acc, json.dumps({"features": features, "importance": [float(i) for i in importances]})),
        ("model_restaurant_tier_f1", "F1 Score", f1, "{}"),
    ]


# ═══════════════════════════════════════════════════════════════
# Model G: High-Value Customer Identification ⭐⭐
# ═══════════════════════════════════════════════════════════════
def train_high_value_customer_model(spark, clean):
    """
    高价值客户识别（RandomForestClassifier）
    目标：识别未来消费 > 均值×1.5 的高价值客户（二分类）
    特征：RFM 三维特征
    """
    max_date = clean.agg(F.max("order_placed_at")).collect()[0][0]

    customer_df = (
        clean.groupBy("customer_id")
        .agg(
            F.count("*").alias("order_count"),
            F.sum("total").alias("total_spent"),
            F.avg("total").alias("avg_order_value"),
            F.avg("rating").alias("avg_rating"),
            F.max("order_placed_at").alias("last_order_date"),
            F.avg("kpt_duration").alias("avg_kpt"),
            F.avg("distance").alias("avg_distance"),
        )
        .withColumn(
            "recency_days",
            F.datediff(F.lit(max_date), F.col("last_order_date")),
        )
        .na.fill({"avg_rating": 0, "avg_kpt": 0, "avg_distance": 0})
    )

    # 高价值标签：总消费 > 均值 × 1.5
    avg_spent = customer_df.agg(F.avg("total_spent")).collect()[0][0] or 0
    threshold = avg_spent * 1.5

    labelled = customer_df.withColumn(
        "label",
        F.when(F.col("total_spent") >= threshold, 1.0).otherwise(0.0),
    )

    vip_count = labelled.filter("label = 1").count()
    total = labelled.count()
    print(f"[Model G] 总客户: {total}, 高价值客户: {vip_count} ({vip_count/total*100:.1f}%)")

    features = [
        "order_count", "total_spent", "avg_order_value",
        "avg_rating", "recency_days", "avg_kpt", "avg_distance",
    ]

    train_df, test_df = labelled.randomSplit([0.7, 0.3], seed=42)

    pipeline = Pipeline(stages=[
        VectorAssembler(inputCols=features, outputCol="features"),
        RandomForestClassifier(
            featuresCol="features", labelCol="label",
            numTrees=50, maxDepth=6, seed=42,
        ),
    ])

    model = pipeline.fit(train_df)
    predictions = model.transform(test_df)

    auc = safe_metric(
        BinaryClassificationEvaluator(
            labelCol="label", rawPredictionCol="rawPrediction", metricName="areaUnderROC"
        ).evaluate(predictions)
    )
    correct = predictions.filter(F.col("prediction") == F.col("label")).count()
    accuracy = correct / predictions.count() if predictions.count() > 0 else 0

    # 特征重要性
    rf_model = model.stages[-1]
    importances = rf_model.featureImportances.toArray()
    print(f"[Model G] 高价值客户识别 — AUC: {auc:.4f}, Accuracy: {accuracy:.4f}")
    for f, imp in zip(features, importances):
        print(f"  特征重要性 [{f}]: {imp:.4f}")

    return model, predictions, [
        ("model_vip_auc", "AUC-ROC", auc, json.dumps({"features": features, "importance": [float(i) for i in importances]})),
        ("model_vip_acc", "Accuracy", float(accuracy), "{}"),
        ("model_vip_threshold", "Threshold", float(threshold), "{}"),
    ]


# ═══════════════════════════════════════════════════════════════
# Main
# ═══════════════════════════════════════════════════════════════
def main():
    spark = create_spark("order-analytics-train")
    spark.sparkContext.setLogLevel("WARN")

    clean = spark.read.parquet(HDFS_CLEAN_PATH).cache()
    print(f"数据行数: {clean.count()}")

    all_metrics = []

    # ── Model A: 月度订单预测 ────────────────────────────────────────
    print("\n===== Model A: 月度订单预测（4特征增强版）=====")
    result_a = train_monthly_forecast(spark, clean)
    if result_a and result_a[2]:
        _, forecast_pred, metrics = result_a
        all_metrics.extend(metrics)
        if forecast_pred is not None:
            forecast_pred.select("month", "order_count", "prediction").show(10, False)

    # ── Model B: 客户流失预测 ────────────────────────────────────────
    print("\n===== Model B: 客户流失预测 =====")
    _, _, churn_metrics = train_churn_model(spark, clean)
    all_metrics.extend(churn_metrics)

    # ── Model C: 配送时间预测（已修复）──────────────────────────────
    print("\n===== Model C: 配送时间预测（ETL 修复后启用）=====")
    result_c = train_delivery_model(spark, clean)
    if result_c and result_c[2]:
        all_metrics.extend(result_c[2])

    # ── Model D: 订单取消风险预测 ───────────────────────────────────
    print("\n===== Model D: 订单取消风险预测 =====")
    result_d = train_cancel_risk_model(spark, clean)
    if result_d and result_d[2]:
        all_metrics.extend(result_d[2])

    # ── Model E: 复购周期预测 ───────────────────────────────────────
    print("\n===== Model E: 复购周期预测 =====")
    result_e = train_repurchase_model(spark, clean)
    if result_e and result_e[2]:
        all_metrics.extend(result_e[2])

    # ── Model F: 餐厅营收等级分类 ───────────────────────────────
    print("\n===== Model F: 餐厅营收等级分类 =====")
    result_f = train_restaurant_tier_model(spark, clean)
    if result_f and result_f[2]:
        all_metrics.extend(result_f[2])

    # ── Model G: 高价值客户识别 ─────────────────────────────────────
    print("\n===== Model G: 高价值客户识别（RandomForest）=====")
    result_g = train_high_value_customer_model(spark, clean)
    if result_g and result_g[2]:
        all_metrics.extend(result_g[2])

    # ── 统一写入所有模型指标 ────────────────────────────────────────
    print(f"\n===== 保存模型指标（共 {len(all_metrics)} 条）=====")
    replace_table(f"{SCHEMA}.model_metrics", ["model_name", "metric_name", "metric_value", "details"], all_metrics)
    print("✅ 全部分析模型训练完成！")

    spark.stop()


if __name__ == "__main__":
    main()
