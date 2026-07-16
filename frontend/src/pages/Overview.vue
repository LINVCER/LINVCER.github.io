<template>
  <div v-if="loading" class="loading">加载数据中...</div>
  <div v-else-if="error" class="alert alert-error">{{ error }}</div>
  <div v-else>
    <div class="page-header">
      <div>
        <h2 class="page-title">平台总览</h2>
        <p class="page-subtitle">全平台核心 KPI · 月度营收趋势 · 城市与状态分布</p>
      </div>
    </div>

    <div class="stat-cards">
      <div class="stat-card"><span class="label">总订单数</span><span class="value">{{ (summary.total_orders || 0).toLocaleString() }}</span></div>
      <div class="stat-card"><span class="label">总营收 (₹)</span><span class="value">{{ Math.round(summary.total_revenue || 0).toLocaleString() }}</span></div>
      <div class="stat-card"><span class="label">客单价 (₹)</span><span class="value">{{ (summary.avg_order_value || 0).toFixed(0) }}</span></div>
      <div class="stat-card"><span class="label">平均评分</span><span class="value">{{ (summary.avg_rating || 0).toFixed(1) }}</span></div>
      <div class="stat-card"><span class="label">餐厅数</span><span class="value">{{ summary.unique_restaurants || 0 }}</span></div>
      <div class="stat-card"><span class="label">客户数</span><span class="value">{{ (summary.unique_customers || 0).toLocaleString() }}</span></div>
      <div class="stat-card"><span class="label">配送成功率</span><span class="value">{{ ((summary.delivery_rate || 0) * 100).toFixed(1) }}%</span></div>
      <div class="stat-card" v-if="summary.sla_rate != null">
        <span class="label">SLA 达标率</span>
        <span class="value" :style="{color: summary.sla_rate >= 0.8 ? '#22c55e' : '#f59e0b'}">
          {{ ((summary.sla_rate || 0) * 100).toFixed(1) }}%
        </span>
      </div>
    </div>

    <div class="chart-panel">
      <div class="panel-title">月度营收趋势（含环比增长率）</div>
      <div ref="trendChart" class="chart-container tall"></div>
    </div>

    <div class="chart-grid">
      <div class="chart-panel">
        <div class="panel-title">城市订单分布</div>
        <div ref="cityChart" class="chart-container"></div>
      </div>
      <div class="chart-panel">
        <div class="panel-title">订单状态分布</div>
        <div ref="statusChart" class="chart-container"></div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, nextTick, onMounted, onBeforeUnmount } from 'vue'
import * as echarts from 'echarts'
import { api } from '../api.js'

const loading = ref(true)
const error = ref('')
const summary = ref({})
const monthly = ref([])
const cities = ref([])
const statusStats = ref([])
const trendChart = ref(null), cityChart = ref(null), statusChart = ref(null)
let charts = []

function initChart(el, option) {
  if (!el || !option) return
  const c = echarts.init(el)
  c.setOption(option)
  charts.push(c)
}

// 计算月度环比增长率（%）
function calcMoM(data) {
  return data.map((r, i) => {
    if (i === 0) return null
    const prev = data[i - 1].total_revenue
    if (!prev || prev === 0) return null
    return ((r.total_revenue - prev) / prev * 100).toFixed(1)
  })
}

onMounted(async () => {
  try {
    const [s, m, c, st] = await Promise.all([
      api.summary(), api.monthlyStats(), api.cityStats(), api.orderStatusStats(),
    ])
    summary.value = s?.data || {}
    monthly.value = m?.data || []
    cities.value = c?.data || []
    statusStats.value = st?.data || []
    loading.value = false
  } catch (e) {
    error.value = '无法连接后端 API，请确认 Flask 服务已启动 (127.0.0.1:5000)'
    loading.value = false
    console.error(e)
    return
  }

  await nextTick()
  const mom = calcMoM(monthly.value)

  initChart(trendChart.value, {
    tooltip: {
      trigger: 'axis',
      formatter: (params) => {
        const bar = params[0], line = params[1]
        const idx = monthly.value.findIndex(r => r.month?.slice(0, 7) === bar.name)
        const momStr = (mom[idx] != null)
          ? `<br/>环比: <b style="color:${mom[idx] >= 0 ? '#22c55e' : '#ef4444'}">${mom[idx] >= 0 ? '+' : ''}${mom[idx]}%</b>`
          : ''
        return `${bar.name}${momStr}<br/>营收: ₹${Math.round(bar.value).toLocaleString()}<br/>订单: ${(line?.value || 0).toLocaleString()}`
      }
    },
    legend: { data: ['营收', '订单数'] },
    xAxis: { type: 'category', data: monthly.value.map(r => r.month?.slice(0, 7)) },
    yAxis: [
      { type: 'value', name: '营收 (₹)' },
      { type: 'value', name: '订单数' },
    ],
    series: [
      {
        name: '营收', type: 'bar',
        data: monthly.value.map(r => r.total_revenue),
        itemStyle: { color: '#4f6ef7', borderRadius: [4, 4, 0, 0] },
        label: {
          show: true, position: 'top', fontSize: 11,
          formatter: (p) => {
            const v = mom[p.dataIndex]
            if (v == null) return ''
            return `${v >= 0 ? '+' : ''}${v}%`
          },
        },
      },
      {
        name: '订单数', type: 'line', yAxisIndex: 1,
        data: monthly.value.map(r => r.order_count),
        itemStyle: { color: '#22c55e' }, smooth: true,
      },
    ],
    grid: { left: 60, right: 60, bottom: 40, top: 50 },
  })

  initChart(cityChart.value, {
    tooltip: {
      trigger: 'item',
      formatter: (p) => `${p.name}<br/>订单数: <b>${p.value.toLocaleString()}</b><br/>占比: ${p.percent}%`
    },
    series: [{
      type: 'pie', radius: ['40%', '70%'],
      data: cities.value.slice(0, 8).map(r => ({ name: r.city, value: r.order_count })),
      label: { formatter: '{b}: {d}%' },
      emphasis: { itemStyle: { shadowBlur: 10, shadowOffsetX: 0, shadowColor: 'rgba(0,0,0,0.5)' } }
    }],
  })

  initChart(statusChart.value, {
    tooltip: { trigger: 'item', formatter: '{b}: {c} ({d}%)' },
    series: [{ type: 'pie', radius: ['40%', '70%'], data: statusStats.value.map(r => ({ name: r.status, value: r.order_count })) }],
    color: ['#22c55e', '#ef4444', '#f59e0b', '#94a3b8', '#3b82f6', '#a78bfa'],
  })
})

onBeforeUnmount(() => { charts.forEach(c => c.dispose()) })
</script>
