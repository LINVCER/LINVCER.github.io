"""
Generate 12-month synthetic order data from original Kaggle patterns.
Output: synthetic_12months.csv with realistic seasonality, weekly cycles, hourly peaks.
"""
import csv, random, re
from datetime import datetime, timedelta
from collections import Counter

random.seed(42)

SRC = '/opt/data/order-analytics/raw/order_history_kaggle_data.csv'
OUT = '/opt/data/order-analytics/raw/synthetic_12months.csv'

# ── Load original ─────────────────────────────────────────────
with open(SRC, 'r') as f:
    orig = list(csv.DictReader(f))
print(f'Original: {len(orig)} rows')

# ── Helper ────────────────────────────────────────────────────
def clean_num(v):
    if v is None: return None
    v = str(v).strip()
    if not v: return None
    try: return float(v)
    except:
        v2 = re.sub(r'[^0-9.]', '', v)
        try: return float(v2)
        except: return None

# ── Extract distributions ─────────────────────────────────────
totals   = [clean_num(r['Total']) for r in orig if clean_num(r['Total']) is not None]
ratings  = [clean_num(r['Rating']) for r in orig if clean_num(r['Rating']) is not None]
kpts     = [clean_num(r['KPT duration (minutes)']) for r in orig if clean_num(r['KPT duration (minutes)']) is not None]
dists    = [clean_num(r['Distance']) for r in orig if clean_num(r['Distance']) is not None]
items_arr= [clean_num(r['Items in order']) for r in orig if clean_num(r['Items in order']) is not None]

import statistics as st
total_avg, total_std = st.mean(totals), st.stdev(totals)
rating_avg, rating_std = st.mean(ratings), st.stdev(ratings)
kpt_avg, kpt_std = st.mean(kpts), st.stdev(kpts)
dist_avg, dist_std = st.mean(dists), st.stdev(dists)
items_avg, items_std = st.mean(items_arr), st.stdev(items_arr)
# If items has outliers from multi-line text, override with sensible values
if items_avg > 100:
    items_avg = 3.5
    items_std = 2.0
    print(f'Items: OVERRIDDEN to {items_avg:.1f} +/- {items_std:.1f} (original had bad data)')

print(f'Total: {total_avg:.1f} +/- {total_std:.1f}')
print(f'Rating: {rating_avg:.2f} +/- {rating_std:.2f}')
print(f'KPT: {kpt_avg:.1f} +/- {kpt_std:.1f}')
print(f'Distance: {dist_avg:.2f} +/- {dist_std:.2f}')
print(f'Items: {items_avg:.1f} +/- {items_std:.1f}')

# ── Lookup tables ─────────────────────────────────────────────
# Restaurants from original
restaurants = []
for r in orig:
    rid = r['Restaurant ID'].strip()
    rname = r['Restaurant name'].strip()
    if rid and rname and (rid, rname) not in restaurants:
        restaurants.append((rid, rname))

# Supplement with synthetic restaurants for variety
more_names = ['Spice Route','Biryani House','Momo King','Curry Corner',
    'Dosa Express','Paneer Palace','Naan Stop','Chaat Bazaar',
    'Roll Junction','Kebab Factory','Thali Express','Swad Anusaar',
    'Zaika','Beijing Street','Dragon Wok','Punjab Grill',
    'Rajasthani Rasoi','South Express','Cafe Mocha','Tea Point',
    'Juice Bar','Ice Cream Lab','Frankie Hub','Waffle World',
    'Samosa Junction','Dhaba Express','Paratha Point','Idli House']
for i in range(len(restaurants), 80):
    restaurants.append((f'REST_{i:04d}', random.choice(more_names)))

cities = ['Delhi NCR','Delhi NCR','Delhi NCR','Delhi NCR',
          'Mumbai','Mumbai','Bangalore','Bangalore','Hyderabad']
subzones_delhi = list({r['Subzone'].strip() for r in orig if r['Subzone'].strip()})

delivery_opts = ['Bike','Bike','Bike','Car','Scooter','Walk']
status_opts = ['Delivered']*93 + ['Rejected']*4 + ['Returned']*3

# ── Generate ──────────────────────────────────────────────────
fieldnames = ['Restaurant ID','Restaurant name','Subzone','City',
    'Order ID','Order Placed At','Order Status','Delivery',
    'Distance','Items in order','Bill subtotal','Packaging charges',
    'Total','Rating','KPT duration (minutes)',
    'Rider wait time (minutes)','Customer ID']

# Seasonality
month_w = {1:0.7,2:0.75,3:0.85,4:0.95,5:1.0,6:1.0,7:0.95,8:0.9,9:1.0,10:1.05,11:1.15,12:1.25}
# Day of week
dow_w = {0:1.0,1:0.9,2:0.85,3:0.9,4:1.0,5:1.4,6:1.6}
# Hourly peaks
hour_w = {}
for h in range(24):
    if 6<=h<=9: hour_w[h]=1.0
    elif 10<=h<=14: hour_w[h]=3.0
    elif 15<=h<=18: hour_w[h]=1.5
    elif 19<=h<=22: hour_w[h]=3.5
    else: hour_w[h]=0.3

order_id = 2000000
rows = []
start = datetime(2024,1,1)

# ==== Pre-generate customer loyalty profiles ====
# loyalty: 0=rare 1=occasional 2=regular 3=VIP
# Each level has different ordering probability weights
import numpy as np
np.random.seed(42)
customer_profiles = {}
for cid in range(1, 12001):
    r = random.random()
    if r < 0.35:    loyalty = 0  # 35% rare
    elif r < 0.65:  loyalty = 1  # 30% occasional
    elif r < 0.88:  loyalty = 2  # 23% regular
    else:           loyalty = 3  # 12% VIP
    base_spend = {0: 250, 1: 450, 2: 700, 3: 1200}[loyalty]
    # Typical order interval (days) — VIPs order frequently, rare customers rarely
    typical_interval = {0: (15, 45), 1: (7, 21), 2: (3, 10), 3: (1, 5)}[loyalty]
    customer_profiles[cid] = {'loyalty': loyalty, 'base_spend': base_spend,
        'typical_interval': typical_interval,
        'last_order_day': -999}

for day_n in range(365):
    dt = start + timedelta(days=day_n)
    base = int(140 * month_w[dt.month] * dow_w[dt.weekday()])
    for h in range(24):
        n = max(1, int(base * hour_w[h] / 14 + random.gauss(0,1.5)))
        for _ in range(n):
            # Pick customer weighted by loyalty (VIPs order more often)
            cid = random.randint(1, 12000)
            prof = customer_profiles[cid]
            loyalty = prof['loyalty']
            # Interval-based ordering: customer places order if >= typical_interval
            # days have passed since their last order
            last_day = prof['last_order_day']
            days_since = day_n - last_day if last_day > -999 else 999
            min_interval, max_interval = prof['typical_interval']
            # Customer has a personal interval (randomized within their tier range)
            if last_day > -999 and days_since < min_interval:
                continue  # too soon
            # At max_interval+, almost certain to order. Between min-max, probability ramps.
            if days_since < max_interval:
                prob = (days_since - min_interval) / (max_interval - min_interval)
                if random.random() > prob:
                    continue  # skip this potential order
            prof['last_order_day'] = day_n

            rid, rname = random.choice(restaurants)
            city = random.choice(cities)
            subs = subzones_delhi if city == 'Delhi NCR' else subzones_delhi + [city + f' Zone {z}' for z in range(1,4)]
            subzone = random.choice(subs)

            ts = dt.replace(hour=h, minute=random.randint(0,59), second=random.randint(0,59))
            ts_str = ts.strftime('%I:%M %p, %B %d %Y')

            # Total spend: base_spend * random multiplier * loyalty bonus
            spend_mult = random.gauss(1.0, 0.3)
            total = max(60, round(prof['base_spend'] * spend_mult, 2))
            bill = round(total * random.uniform(0.7, 0.85), 2)
            pack = round(total * random.uniform(0.05, 0.15), 2)
            rating = min(5, max(1, int(round(random.gauss(rating_avg, rating_std)))))
            items = max(1, min(15, int(round(random.gauss(items_avg, items_std)))))

            # Distance: peak hours shorter, otherwise longer
            if 10 <= h <= 14 or 18 <= h <= 21:
                dist = round(random.gauss(3.0, 1.5), 1)
            else:
                dist = round(random.gauss(5.5, 2.2), 1)
            dist = max(0.5, min(15.0, dist))

            delivery = random.choice(delivery_opts)
            speed_factor = {'Bike': 1.0, 'Car': 0.9, 'Scooter': 1.1, 'Walk': 2.5}.get(delivery, 1.0)

            # KPT with realistic physics
            base_time = 8.0
            distance_factor = dist * 1.2
            peak_penalty = random.gauss(8, 3) if (10 <= h <= 14 or 18 <= h <= 21) else random.gauss(2, 1.5)
            items_factor = (items - 1) * random.uniform(0.4, 0.9)
            noise = random.gauss(0, 2.5)
            kpt = base_time + distance_factor + peak_penalty + items_factor + noise
            kpt = kpt * speed_factor
            kpt = max(3.0, min(80.0, round(kpt, 1)))

            status = random.choice(status_opts)
            base_wait = 8.0 if (10 <= h <= 14 or 18 <= h <= 21) else random.gauss(4.0, 2.0)
            rider_wait = max(0, round(base_wait + dist * random.uniform(0.3, 0.7) + random.gauss(0, 1.5), 1))

            # Store days_since_last_order = how many days since this customer's previous order
            # (this creates realistic repurchase intervals)
            interval = days_since if last_day > -999 else -1

            order_id += 1
            rows.append({
                'Restaurant ID': rid,
                'Restaurant name': rname,
                'Subzone': subzone,
                'City': city,
                'Order ID': f'ORD_{order_id}',
                'Order Placed At': ts_str,
                'Order Status': status,
                'Delivery': delivery,
                'Distance': str(dist),
                'Items in order': str(int(items)),
                'Bill subtotal': str(bill),
                'Packaging charges': str(pack),
                'Total': str(total),
                'Rating': str(rating),
                'KPT duration (minutes)': str(kpt),
                'Rider wait time (minutes)': str(rider_wait),
                'Customer ID': f'CUST_{cid}',
            })

with open(OUT, 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=fieldnames)
    w.writeheader()
    w.writerows(rows)

print(f'\nGenerated: {len(rows):,} rows -> {OUT}')

months = ['January','February','March','April','May','June',
          'July','August','September','October','November','December']
by_month = Counter(r['Order Placed At'].split(', ')[1].split(' ')[0] for r in rows)
for m in months:
    print(f'  {m}: {by_month.get(m,0):>6,} orders')
print(f'  TOTAL: {sum(by_month.values()):>6,}')
