"""
stream_orders.py — Real-time Order Producer
Simulates live order submission and sends to Kafka topic 'order-stream'.
Run: python scripts/stream_orders.py [speed_x] [topic]
"""
import csv, json, random, time, sys
from datetime import datetime

# Read from synthetic data (just the CSV rows as dicts)
SRC = 'data/raw/order_history_kaggle_data.csv'
SPEED = float(sys.argv[1]) if len(sys.argv) > 1 else 1.0
TOPIC = sys.argv[2] if len(sys.argv) > 2 else 'order-stream'
BASE_URL = 'http://192.168.153.100:9092'

orders = []
try:
    with open(SRC, 'r') as f:
        reader = csv.DictReader(f)
        orders = [row for row in reader]
    print(f'Loaded {len(orders)} orders from {SRC}')
except:
    # Fallback: generate minimal orders on the fly
    print(f'SRC not found, generating synthetic orders on-the-fly')
    cities = ['Delhi NCR','Mumbai','Bangalore','Hyderabad']
    statuses = ['Delivered']*95 + ['Rejected']*3 + ['Returned']*2
    for i in range(10000):
        orders.append({
            'Order ID': f'LIVE_{i:06d}',
            'Restaurant name': f'Restaurant_{random.randint(1,80)}',
            'City': random.choice(cities),
            'Total': str(round(random.gauss(680, 400), 2)),
            'Rating': str(random.randint(1,5)),
            'Distance': str(round(random.gauss(4.2, 2.8), 1)),
            'Items in order': str(random.randint(1,8)),
            'Order Status': random.choice(statuses),
            'Order Placed At': datetime.now().strftime('%I:%M %p, %B %d %Y'),
            'Customer ID': f'CUST_{random.randint(1,12000)}',
            'KPT duration (minutes)': str(round(random.gauss(17, 6), 1)),
            'Rider wait time (minutes)': str(round(random.gauss(5.5, 3.2), 1)),
            'Bill subtotal': str(round(random.gauss(500, 200), 2)),
            'Packaging charges': str(round(random.gauss(50, 20), 2)),
            'Restaurant ID': str(random.randint(10000, 99999)),
            'Delivery': random.choice(['Bike','Car','Scooter','Walk']),
        })

total = 0
start_time = time.time()
random.seed(42)

# Simple Kafka producer using HTTP (confluent-kafka-python would be better but adds dep)
# For simplicity, write to a local file that Spark Streaming reads via socket
# OR use Python's built-in socket to send to Spark Streaming directly

OUT_FILE = '/tmp/live_orders.jsonl'

print(f'Starting live order stream at {SPEED}x speed...')
print(f'Output: {OUT_FILE}')
print(f'Target: Kafka topic "{TOPIC}" at {BASE_URL}')

try:
    from kafka import KafkaProducer
    producer = KafkaProducer(
        bootstrap_servers=[BASE_URL],
        value_serializer=lambda v: json.dumps(v).encode('utf-8'),
        key_serializer=lambda v: v.encode('utf-8') if v else None,
        acks=0,  # fire-and-forget for speed
        linger_ms=5,
        batch_size=16384,
    )
    HAS_KAFKA = True
    print('Kafka producer connected')
except Exception as e:
    print(f'Kafka not available ({e}), using file output')
    HAS_KAFKA = False

while True:
    order = random.choice(orders)
    # Add real-time timestamp
    order['_ingest_ts'] = datetime.now().isoformat()
    order['_speed'] = SPEED

    if HAS_KAFKA:
        key = order.get('Order ID', str(total)).encode('utf-8')
        producer.send(TOPIC, key=key, value=order)
    else:
        with open(OUT_FILE, 'a') as f:
            f.write(json.dumps(order, ensure_ascii=False) + '\n')

    total += 1
    if total % 100 == 0:
        elapsed = time.time() - start_time
        rate = total / elapsed if elapsed > 0 else 0
        mode = 'KAFKA' if HAS_KAFKA else 'FILE'
        print(f'[{mode}] Sent {total:,} orders | {rate:.0f} ord/s | speed={SPEED}x')

    time.sleep(random.uniform(0.1, 0.5) / SPEED)
