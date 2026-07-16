"""
Export all API data to static JSON files for offline frontend build.
Run: python scripts/export_data.py
"""
import json, urllib.request, os

BASE = 'http://127.0.0.1:5000'
OUT = os.path.join(os.path.dirname(__file__), '..', 'frontend', 'public', 'data')
os.makedirs(OUT, exist_ok=True)

ENDPOINTS = {
    'summary':           '/api/summary',
    'monthlyStats':      '/api/stats/monthly',
    'cityStats':         '/api/stats/cities',
    'topRestaurants':    '/api/restaurants/top',
    'orderStatusStats':  '/api/stats/order-status',
    'clusters':          '/api/clusters',
    'metrics':           '/api/metrics',
    'ratingDist':        '/api/analytics/rating-dist',
    'delivery':          '/api/analytics/delivery',
    'hourlyHeatmap':     '/api/analytics/hourly-heatmap',
    'citiesComprehensive': '/api/analytics/cities',
    'customerSegments':  '/api/analytics/customer-segments',
    'forecastSeries':    '/api/analytics/forecast-series',
    'predictionSeries_delivery':    '/api/analytics/prediction-series/model_delivery',
    'predictionSeries_repurchase':  '/api/analytics/prediction-series/model_repurchase',
    'jobs':              '/api/jobs',
    'analyticsOverview': '/api/analytics/overview',
}

for name, path in ENDPOINTS.items():
    try:
        url = BASE + path
        req = urllib.request.Request(url)
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode())

        fname = os.path.join(OUT, name + '.json')
        with open(fname, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

        row_count = len(data.get('data', data)) if isinstance(data.get('data'), list) else 1
        print(f'  {name:35s} -> {os.path.basename(fname):30s} ({row_count} records)')
    except Exception as e:
        print(f'  {name:35s} -> ERROR: {e}')

print(f'\nExported to {OUT}/')
print(f'Total files: {len(os.listdir(OUT))}')
