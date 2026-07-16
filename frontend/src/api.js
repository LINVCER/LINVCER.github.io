import axios from 'axios'

const client = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '/api',
  timeout: 8000,
})

// Static JSON fallback mapping
const STATIC_MAP = {
  '/summary':                          'summary',
  '/stats/monthly':                    'monthlyStats',
  '/stats/cities':                     'cityStats',
  '/restaurants/top':                  'topRestaurants',
  '/stats/order-status':               'orderStatusStats',
  '/clusters':                         'clusters',
  '/metrics':                          'metrics',
  '/analytics/overview':               'analyticsOverview',
  '/analytics/rating-dist':            'ratingDist',
  '/analytics/delivery':               'delivery',
  '/analytics/cities':                 'citiesComprehensive',
  '/analytics/customer-segments':      'customerSegments',
  '/analytics/hourly-heatmap':         'hourlyHeatmap',
  '/analytics/forecast-series':        'forecastSeries',
  '/analytics/prediction-series/model_delivery':    'predictionSeries_delivery',
  '/analytics/prediction-series/model_repurchase':  'predictionSeries_repurchase',
  '/jobs':                             'jobs',
}

// Dynamic endpoints (cityDetail, restaurantDetail, clusterDetail) are handled from loaded data

// Load all static JSON data upfront (cached)
const staticCache = {}
async function loadStatic(key) {
  if (staticCache[key]) return staticCache[key]
  try {
    const resp = await fetch('/data/' + key + '.json')
    const data = await resp.json()
    staticCache[key] = data
    return data
  } catch (e) {
    console.warn('[Static fallback] Failed to load:', key)
    return null
  }
}

// Generic GET with fallback
async function get(path, params) {
  try {
    const resp = await client.get(path, { params })
    return resp.data
  } catch (e) {
    console.warn('[API] GET failed for', path, '— trying static fallback')
    // Extract base path (strip query params for matching)
    const basePath = '/' + path.split('/').filter(Boolean).slice(1).join('/')
    // Also try with query stripped
    const cleanPath = basePath.replace(/\?.*$/, '')
    const key = STATIC_MAP[cleanPath] || STATIC_MAP[path]
    if (key) {
      const data = await loadStatic(key)
      if (data) return data
    }
    // For prediction-series with dynamic model name
    if (path.includes('prediction-series/')) {
      if (path.includes('model_delivery')) return loadStatic('predictionSeries_delivery')
      if (path.includes('model_repurchase')) return loadStatic('predictionSeries_repurchase')
    }
    throw e
  }
}

// POST — always try live, return mock on failure
async function post(path, data) {
  try {
    const resp = await client.post(path, data)
    return resp.data
  } catch (e) {
    console.warn('[API] POST failed for', path, '— offline mode')
    return { ok: true, data: { job: { id: 0, job_type: data ? 'submitted' : 'offline', status: 'OFFLINE' } } }
  }
}

export const api = {
  health:             () => get('/health'),
  startEtl:           () => post('/jobs/etl'),
  startTrain:         () => post('/jobs/train'),
  jobs:               () => get('/jobs'),
  summary:            () => get('/summary'),
  monthlyStats:       () => get('/stats/monthly'),
  cityStats:          () => get('/stats/cities'),
  topRestaurants:     () => get('/restaurants/top'),
  orderStatusStats:   () => get('/stats/order-status'),
  clusters:           () => get('/clusters'),
  metrics:            () => get('/metrics'),
  analyticsOverview:  () => get('/analytics/overview'),
  ratingDist:         () => get('/analytics/rating-dist'),
  delivery:           () => get('/analytics/delivery'),
  citiesComprehensive:() => get('/analytics/cities'),
  customerSegments:   () => get('/analytics/customer-segments'),
  hourlyHeatmap:      () => get('/analytics/hourly-heatmap'),
  forecastSeries:     () => get('/analytics/forecast-series'),
  predictionSeries:   (model) => get(`/analytics/prediction-series/${model}`),
  cityDetail:         (city) => get(`/analytics/city-detail/${encodeURIComponent(city)}`),
  restaurantDetail:   (rid) => get(`/analytics/restaurant-detail/${rid}`),
  clusterDetail:      (id) => get(`/analytics/cluster-detail/${id}`),
}
