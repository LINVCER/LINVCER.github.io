"""
spark/jobs/streaming_consumer.py — Real-time Order Analytics Stream
Reads live orders from Kafka topic / TCP socket, performs streaming aggregation:
  - Realtime order count & revenue (tumbling 10s window)
  - City-level order distribution (sliding 30s window)
  - Delivery status breakdown
  - Writes realtime metrics to PostgreSQL every batch
"""
import json, os, sys
from datetime import datetime

from pyspark.sql import SparkSession, functions as F
from pyspark.sql.types import StructType, StructField, StringType, DoubleType, TimestampType
import psycopg2

KAFKA_BROKER = os.getenv('KAFKA_BROKER', 'master:9092')
TOPIC = os.getenv('KAFKA_TOPIC', 'order-stream')
DB_CONFIG = {
    'host': 'localhost', 'port': 5432,
    'dbname': 'order_analytics', 'user': 'order_app',
    'password': os.getenv('POSTGRES_PASSWORD', 'order_pass_2024'),
}
BATCH_SECONDS = 10  # Process every 10 seconds

# ── Schema matching our order fields ──
ORDER_SCHEMA = StructType([
    StructField('Order ID', StringType()),
    StructField('Restaurant name', StringType()),
    StructField('City', StringType()),
    StructField('Total', StringType()),
    StructField('Rating', StringType()),
    StructField('Distance', StringType()),
    StructField('Items in order', StringType()),
    StructField('Order Status', StringType()),
    StructField('Order Placed At', StringType()),
    StructField('Customer ID', StringType()),
    StructField('KPT duration (minutes)', StringType()),
    StructField('Rider wait time (minutes)', StringType()),
    StructField('Bill subtotal', StringType()),
    StructField('Packaging charges', StringType()),
    StructField('Restaurant ID', StringType()),
    StructField('Delivery', StringType()),
    StructField('_ingest_ts', StringType()),
    StructField('_speed', StringType()),
])


def save_realtime_metrics(batch_df, batch_id):
    """Each micro-batch: aggregate & write to PG"""
    if batch_df.isEmpty():
        print(f'Batch {batch_id}: empty')
        return

    print(f'Batch {batch_id}: {batch_df.count()} records')

    # Realtime aggregations
    metrics = {}

    # 1. Total orders & revenue this batch
    agg = batch_df.agg(
        F.count('*').alias('batch_orders'),
        F.sum(F.col('Total').cast('double')).alias('batch_revenue'),
        F.avg(F.col('Total').cast('double')).alias('batch_avg'),
        F.avg(F.col('Rating').cast('double')).alias('batch_rating'),
    ).collect()[0]

    metrics['total_orders_rt'] = int(agg['batch_orders'])
    metrics['total_revenue_rt'] = float(agg['batch_revenue'] or 0)
    metrics['avg_order_rt'] = float(agg['batch_avg'] or 0)
    metrics['avg_rating_rt'] = float(agg['batch_rating'] or 0)

    # 2. City breakdown
    city_counts = batch_df.groupBy('City').count().orderBy(F.desc('count')).limit(5).collect()
    metrics['city_breakdown'] = {r['City']: r['count'] for r in city_counts}

    # 3. Status breakdown
    status_counts = batch_df.groupBy('Order Status').count().collect()
    metrics['status_breakdown'] = {r['Order Status']: r['count'] for r in status_counts}

    # 4. Top restaurants this batch
    top_rest = batch_df.groupBy('Restaurant name').agg(
        F.count('*').alias('cnt'),
        F.sum(F.col('Total').cast('double')).alias('rev'),
    ).orderBy(F.desc('cnt')).limit(5).collect()
    metrics['top_restaurants_rt'] = [{'name': r['Restaurant name'], 'orders': r['cnt'], 'revenue': float(r['rev'] or 0)} for r in top_rest]

    # Write to PostgreSQL realtime table
    try:
        conn = psycopg2.connect(**DB_CONFIG)
        cur = conn.cursor()

        # Ensure realtime table exists
        cur.execute("""
            CREATE TABLE IF NOT EXISTS analytics.realtime_metrics (
                id SERIAL PRIMARY KEY,
                batch_id INTEGER,
                batch_ts TIMESTAMPTZ DEFAULT NOW(),
                batch_orders INTEGER,
                batch_revenue DOUBLE PRECISION,
                batch_avg_value DOUBLE PRECISION,
                batch_avg_rating DOUBLE PRECISION,
                city_breakdown JSONB DEFAULT '{}',
                status_breakdown JSONB DEFAULT '{}',
                top_restaurants JSONB DEFAULT '[]'
            )
        """)

        cur.execute(
            """INSERT INTO analytics.realtime_metrics
               (batch_id, batch_orders, batch_revenue, batch_avg_value,
                batch_avg_rating, city_breakdown, status_breakdown, top_restaurants)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
            (batch_id,
             metrics['total_orders_rt'], metrics['total_revenue_rt'],
             metrics['avg_order_rt'], metrics['avg_rating_rt'],
             json.dumps(metrics['city_breakdown']),
             json.dumps(metrics['status_breakdown']),
             json.dumps(metrics['top_restaurants_rt'])),
        )
        conn.commit()
        cur.close(); conn.close()
        print(f'  Saved to PG: {metrics["total_orders_rt"]} orders, ₹{metrics["total_revenue_rt"]:,.0f} revenue')
    except Exception as e:
        print(f'  PG write error: {e}')

    # Print metrics
    print(f'  Revenue: ₹{metrics["total_revenue_rt"]:,.2f} | Avg: ₹{metrics["avg_order_rt"]:.2f}')
    print(f'  Cities: {metrics["city_breakdown"]}')
    print(f'  Status: {metrics["status_breakdown"]}')


def main():
    spark = SparkSession.builder \
        .appName('OrderStreamAnalytics') \
        .config('spark.sql.shuffle.partitions', '4') \
        .config('spark.hadoop.fs.defaultFS', 'hdfs://master:9820') \
        .master('local[2]') \
        .getOrCreate()
    spark.sparkContext.setLogLevel('WARN')

    # Read from Kafka (preferred) or TCP socket (fallback)
    try:
        df = spark.readStream \
            .format('kafka') \
            .option('kafka.bootstrap.servers', KAFKA_BROKER) \
            .option('subscribe', TOPIC) \
            .option('startingOffsets', 'latest') \
            .option('failOnDataLoss', 'false') \
            .load() \
            .selectExpr("CAST(value AS STRING) as json_str") \
            .select(F.from_json('json_str', ORDER_SCHEMA).alias('data')) \
            .select('data.*')
        print(f'Connected to Kafka: {KAFKA_BROKER}/{TOPIC}')
    except Exception as e:
        print(f'Kafka unavailable ({e}), using socket source')
        df = spark.readStream \
            .format('socket') \
            .option('host', 'localhost') \
            .option('port', 9999) \
            .load() \
            .select(F.from_json('value', ORDER_SCHEMA).alias('data')) \
            .select('data.*')

    # Realtime ETL: cast numeric fields
    clean = df.select(
        F.col('Order ID').alias('order_id'),
        F.col('Restaurant name').alias('restaurant_name'),
        F.col('City').alias('city'),
        F.col('Total').cast('double').alias('total'),
        F.col('Rating').cast('double').alias('rating'),
        F.col('Distance').cast('double').alias('distance'),
        F.col('Items in order').cast('int').alias('items'),
        F.col('Order Status').alias('order_status'),
        F.col('Customer ID').alias('customer_id'),
        F.col('KPT duration (minutes)').cast('double').alias('kpt_duration'),
        F.col('Delivery').alias('delivery'),
        F.col('_ingest_ts').alias('ingest_ts'),
    )

    # foreachBatch: process each micro-batch
    query = clean.writeStream \
        .outputMode('append') \
        .trigger(processingTime=f'{BATCH_SECONDS} seconds') \
        .foreachBatch(save_realtime_metrics) \
        .option('checkpointLocation', '/tmp/spark_streaming_checkpoint') \
        .start()

    print(f'Streaming started! Processing every {BATCH_SECONDS}s')
    print('Press Ctrl+C to stop')
    query.awaitTermination()


if __name__ == '__main__':
    main()
