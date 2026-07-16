"""
spark/jobs/common.py — 所有 Spark 作业的公共基础模块
"""
import os
from pathlib import Path
from typing import Any, List, Tuple

import psycopg2
from psycopg2.extras import execute_values
from pyspark.sql import DataFrame, SparkSession

HDFS_BASE = os.getenv("HDFS_BASE_PATH", "hdfs://master:9820/data/order-analytics")
SPARK_MASTER = os.getenv("SPARK_MASTER", "yarn")
DATA_FILE = Path(os.getenv(
    "DATA_FILE",
    "/opt/data/order-analytics/raw/order_history_kaggle_data.csv",
))

HDFS_RAW_PATH = f"{HDFS_BASE}/raw/orders"
HDFS_CLEAN_PATH = f"{HDFS_BASE}/clean/orders"

DB_CONFIG = {
    "host": os.getenv("POSTGRES_HOST", "localhost"),
    "port": int(os.getenv("POSTGRES_PORT", "5432")),
    "dbname": os.getenv("POSTGRES_DB", "order_analytics"),
    "user": os.getenv("POSTGRES_USER", "order_app"),
    "password": os.getenv("POSTGRES_PASSWORD", "order_pass_2024"),
}

ALLOWED_TABLES = {
    "analytics.summary",
    "analytics.monthly_stats",
    "analytics.city_stats",
    "analytics.top_restaurants",
    "analytics.order_status_stats",
    "analytics.restaurant_clusters",
    "analytics.model_metrics",
    "analytics.rating_distribution",
    "analytics.delivery_stats",
    "analytics.city_comprehensive",
    "analytics.customer_segments",
    "analytics.hourly_heatmap",     # 新增：时段热力图
    "analytics.forecast_series",    # 新增：预测时序数据
    "analytics.prediction_series",  # 新增：多模型预测序列
}


def create_spark(app_name: str) -> SparkSession:
    builder = (
        SparkSession.builder.appName(app_name)
        .config("spark.sql.shuffle.partitions", "8")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.driver.memory", "2g")
        .config("spark.executor.memory", "2g")
        .config("spark.executor.cores", "2")
        .config("spark.hadoop.fs.defaultFS", "hdfs://master:9820")
        .config("spark.yarn.queue", "default")
    )
    if SPARK_MASTER and SPARK_MASTER != "yarn":
        builder = builder.master(SPARK_MASTER)
    return builder.getOrCreate()


def get_conn():
    return psycopg2.connect(**DB_CONFIG)


def replace_table(table: str, columns: List[str], rows: List[Tuple]) -> None:
    """全量替换表数据：TRUNCATE + INSERT"""
    if table not in ALLOWED_TABLES:
        raise ValueError(f"安全校验失败：表 '{table}' 不在白名单中")
    if not rows:
        return

    col_str = ", ".join(f'"{c}"' for c in columns)
    sql = f'INSERT INTO {table} ({col_str}) VALUES %s'

    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(f"TRUNCATE TABLE {table}")
            execute_values(cur, sql, rows, page_size=1000)
        conn.commit()


def append_table(table: str, columns: List[str], rows: List[Tuple]) -> None:
    """追加写入表数据：DELETE old rows matching model_name then INSERT（不 TRUNCATE 其他模型数据）"""
    if table not in ALLOWED_TABLES:
        raise ValueError(f"安全校验失败：表 '{table}' 不在白名单中")
    if not rows:
        return

    col_str = ", ".join(f'"{c}"' for c in columns)
    sql = f'INSERT INTO {table} ({col_str}) VALUES %s'

    with get_conn() as conn:
        with conn.cursor() as cur:
            execute_values(cur, sql, rows, page_size=1000)
        conn.commit()


def write_spark_rows(df: DataFrame, table: str, columns: List[str]) -> None:
    selected = df.select(*columns)
    pdf = selected.toPandas()
    rows = [tuple(row) for row in pdf.itertuples(index=False, name=None)]
    replace_table(table, columns, rows)
