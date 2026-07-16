import axios from 'axios'

const client = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '/api',
  timeout: 30000,
})

client.interceptors.response.use(
  res => res,
  err => {
    console.error('[API Error]', err.response?.data?.error || err.message)
    return Promise.reject(err)
  }
)

const get  = (path, params) => client.get(path, { params }).then(r => r.data)
const post = (path, data)   => client.post(path, data).then(r => r.data)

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
  // 大屏扩展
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
