<template>
  <div>
    <div class="page-header">
      <div>
        <h2 class="page-title">模型预测</h2>
        <p class="page-subtitle">7 个预测模型 · 指标摘要 · 特征重要性分析</p>
      </div>
      <div style="display:flex;gap:8px;align-items:center;">
        <button class="btn" @click="loadData">刷新</button>
        <button class="btn btn-primary" :disabled="jobRunning" @click="runTrain">
          {{ jobRunning ? '训练中...' : '运行 ML 训练' }}
        </button>
      </div>
    </div>

    <div v-if="loading" class="loading">加载模型数据中...</div>
    <div v-if="error" class="alert alert-error" style="margin-bottom:16px;">{{ error }}</div>

    <!-- 内容区始终挂载，确保 ECharts ref 不丢失 -->
    <div v-show="!loading && !error">

      <!-- 模型指标摘要卡 -->
      <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:12px;margin-bottom:20px;">
        <div class="chart-panel" style="padding:14px;">
          <div style="font-size:12px;color:#64748b;">A. 月度预测</div>
          <div style="font-size:20px;font-weight:700;margin-top:4px;">
            <span :style="{color: (getMetric('model_forecast_r2')||0) > 0.3 ? '#22c55e' : '#f59e0b'}">R²={{ (getMetric('model_forecast_r2')||0).toFixed(4) }}</span>
          </div>
          <div style="font-size:11px;color:#94a3b8;">RMSE={{ Math.round(getMetric('model_forecast_rmse')||0) }} 单</div>
        </div>
        <div class="chart-panel" style="padding:14px;">
          <div style="font-size:12px;color:#64748b;">B. 客户流失</div>
          <div style="font-size:20px;font-weight:700;margin-top:4px;color:#22c55e;">AUC={{ (getMetric('model_churn_auc')||0).toFixed(4) }}</div>
          <div style="font-size:11px;color:#94a3b8;">Acc={{ ((getMetric('model_churn_acc')||0)*100).toFixed(1) }}%</div>
        </div>
        <div class="chart-panel" style="padding:14px;">
          <div style="font-size:12px;color:#64748b;">C. 配送时间</div>
          <div style="font-size:20px;font-weight:700;margin-top:4px;color:#f59e0b;">MAE={{ (getMetric('model_delivery_mae')||0).toFixed(1) }} min</div>
          <div style="font-size:11px;color:#94a3b8;">R²={{ (getMetric('model_delivery_r2')||0).toFixed(4) }}</div>
        </div>
        <div class="chart-panel" style="padding:14px;">
          <div style="font-size:12px;color:#64748b;">E. 复购周期</div>
          <div style="font-size:20px;font-weight:700;margin-top:4px;color:#22c55e;">Acc={{ ((getMetric('model_repurchase_acc')||0)*100).toFixed(1) }}%</div>
          <div style="font-size:11px;color:#94a3b8;">F1={{ (getMetric('model_repurchase_f1')||0).toFixed(4) }} 三分类</div>
        </div>
        <div class="chart-panel" style="padding:14px;">
          <div style="font-size:12px;color:#64748b;">F. 营收等级分类</div>
          <div style="font-size:20px;font-weight:700;margin-top:4px;color:#22c55e;">Acc={{ ((getMetric('model_restaurant_tier_acc')||0)*100).toFixed(1) }}%</div>
          <div style="font-size:11px;color:#94a3b8;">F1={{ (getMetric('model_restaurant_tier_f1')||0).toFixed(4) }}</div>
        </div>
        <div class="chart-panel" style="padding:14px;">
          <div style="font-size:12px;color:#64748b;">G. 高价值客户</div>
          <div style="font-size:20px;font-weight:700;margin-top:4px;color:#22c55e;">AUC={{ (getMetric('model_vip_auc')||0).toFixed(4) }}</div>
          <div style="font-size:11px;color:#94a3b8;">Acc={{ ((getMetric('model_vip_acc')||0)*100).toFixed(1) }}%</div>
        </div>
      </div>

      <!-- Model A：月度订单量预测 -->
      <div class="chart-panel" style="margin-bottom:16px;">
        <div class="panel-title">Model A — 月度订单量预测（实际 vs 预测）</div>
        <div ref="chartA" class="chart-container tall">
          <span v-if="forecastData.length===0" style="color:#94a3b8;display:flex;align-items:center;justify-content:center;height:100%;">等待训练数据...</span>
        </div>
      </div>

      <!-- Model B：客户流失特征重要性 -->
      <div class="chart-panel" style="margin-bottom:16px;">
        <div class="panel-title">Model B — 客户流失特征重要性（系数绝对值越大影响越强）</div>
        <div ref="chartB" class="chart-container">
          <span v-if="churnCoefs.length===0" style="color:#94a3b8;display:flex;align-items:center;justify-content:center;height:100%;">等待训练数据...</span>
        </div>
      </div>

      <!-- Model C + E：预测对比 并排 -->
      <div class="chart-grid" style="margin-bottom:16px;">
        <div class="chart-panel">
          <div class="panel-title">Model C — 配送时间预测（实际 vs 预测，50 样本）</div>
          <div ref="chartC" class="chart-container tall">
            <span v-if="deliveryPreds.length===0" style="color:#94a3b8;display:flex;align-items:center;justify-content:center;height:100%;">等待训练数据...</span>
          </div>
        </div>
        <div class="chart-panel">
          <div class="panel-title">Model E — 复购周期预测（实际 vs 预测，50 样本）</div>
          <div ref="chartE" class="chart-container tall">
            <span v-if="repurchasePreds.length===0" style="color:#94a3b8;display:flex;align-items:center;justify-content:center;height:100%;">等待训练数据...</span>
          </div>
        </div>
      </div>

      <!-- 聚类饼图 + 聚类明细表 -->
      <div class="chart-grid">
        <div class="chart-panel">
          <div class="panel-title">餐厅聚类分布（KMeans）</div>
          <div ref="clusterChartRef" class="chart-container">
            <span v-if="clusterData.length===0" style="color:#94a3b8;display:flex;align-items:center;justify-content:center;height:100%;">等待训练数据...</span>
          </div>
        </div>
        <div class="chart-panel">
          <div class="panel-title">聚类详情汇总</div>
          <table class="data-table">
            <thead>
              <tr><th>#</th><th>标签</th><th>餐厅数</th><th>均订单量</th><th>均营收 (₹)</th></tr>
            </thead>
            <tbody>
              <tr v-for="c in clusterData" :key="c.cluster">
                <td>{{ c.cluster }}</td>
                <td>{{ c.cluster_label }}</td>
                <td>{{ c.cnt }}</td>
                <td>{{ Math.round(c.avg_orders || 0) }}</td>
                <td>₹{{ Math.round(c.avg_rev || 0).toLocaleString() }}</td>
              </tr>
              <tr v-if="clusterData.length === 0">
                <td colspan="5" style="text-align:center;color:#94a3b8;padding:20px;">等待训练数据...</td>
              </tr>
            </tbody>
          </table>
        </div>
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
const jobRunning = ref(false)
const clusterData = ref([])
const metricsList = ref([])
const churnCoefs = ref([])
const forecastData = ref([])
const deliveryPreds = ref([])
const repurchasePreds = ref([])

const chartA = ref(null), chartB = ref(null), chartC = ref(null)
const chartE = ref(null), clusterChartRef = ref(null)
let charts = []

function init(el, option) {
  if (!el) return
  const c = echarts.init(el)
  c.setOption(option)
  charts.push(c)
}

function getMetric(name) {
  const m = metricsList.value.find(m => m.model_name === name)
  const v = m ? m.metric_value : null
  return v != null ? Number(v) : null
}

async function loadData() {
  error.value = ''
  loading.value = true
  try {
    const [cl, mt, fc, dp, rp] = await Promise.all([
      api.clusters(), api.metrics(), api.forecastSeries(),
      api.predictionSeries('model_delivery'), api.predictionSeries('model_repurchase'),
    ])

    const raw = cl?.data || []
    const grouped = {}
    raw.forEach(r => {
      const names = { 0: '高销量高评分', 1: '高销量低评分', 2: '低销量高评分', 3: '低销量低评分' }
      const label = names[r.cluster] || ('Cluster ' + r.cluster)
      if (!grouped[r.cluster]) {
        grouped[r.cluster] = { cluster: r.cluster, cluster_label: label, cnt: 0, sum_orders: 0, sum_rev: 0 }
      }
      grouped[r.cluster].cnt++
      grouped[r.cluster].sum_orders += (r.order_count || 0)
      grouped[r.cluster].sum_rev += (r.avg_revenue || 0)
    })
    clusterData.value = Object.values(grouped).map(g => ({
      cluster: g.cluster, cluster_label: g.cluster_label, cnt: g.cnt,
      avg_orders: Math.round(g.sum_orders / g.cnt),
      avg_rev: Math.round(g.sum_rev / g.cnt),
    }))

    metricsList.value = mt?.data || []
    forecastData.value = fc?.data || []
    deliveryPreds.value = dp?.data || []
    repurchasePreds.value = rp?.data || []
    churnCoefs.value = (mt?.data || [])
      .filter(m => m.model_name?.startsWith('model_churn_coef_'))
      .map(m => ({ feature: m.model_name.replace('model_churn_coef_', ''), value: m.metric_value }))
      .sort((a, b) => Math.abs(b.value) - Math.abs(a.value))

    loading.value = false
    await nextTick()
    renderAllCharts()
  } catch (e) {
    error.value = '无法加载模型数据：' + (e.message || e)
    loading.value = false
  }
}

function renderAllCharts() {
  const FL = {
    order_count: '下单次数', total_spent: '总消费', avg_order_value: '客单价',
    avg_rating: '均评分', days_since_last_order: '末单间隔',
    avg_kpt: '均配送时间', avg_distance: '均距离',
  }
  charts.forEach(c => c.dispose()); charts = []

  // 图表 A：月度订单量预测
  if (forecastData.value.length > 0) {
    const sorted = [...forecastData.value].sort((a, b) => a.month.localeCompare(b.month))
    const errPct = sorted.map(r => r.actual_orders > 0 ? ((r.predicted_orders - r.actual_orders) / r.actual_orders * 100) : 0)
    init(chartA.value, {
      tooltip: {
        trigger: 'axis',
        formatter: p => {
          const act = p[0]?.value || 0, pred = p[1]?.value || 0
          const err = act > 0 ? ((pred - act) / act * 100).toFixed(1) : '0'
          const color = Math.abs(err) > 5 ? '#ef4444' : '#22c55e'
          return `${p[0]?.axisValue}<br/>实际: <b>${Math.round(act).toLocaleString()}</b> 单<br/>预测: <b>${Math.round(pred).toLocaleString()}</b> 单<br/>误差: <b style="color:${color}">${err > 0 ? '+' : ''}${err}%</b>`
        },
      },
      legend: { data: ['实际单量', '预测单量', '误差%'], bottom: 5 },
      grid: { left: 70, right: 70, bottom: 40, top: 20 },
      xAxis: { type: 'category', data: sorted.map(r => r.month?.slice(0, 7)) },
      yAxis: [{ type: 'value', name: '订单数' }, { type: 'value', name: '误差 %' }],
      series: [
        { name: '实际单量', type: 'line', data: sorted.map(r => r.actual_orders), lineStyle: { color: '#4f6ef7', width: 3 }, itemStyle: { color: '#4f6ef7' }, symbol: 'circle', symbolSize: 10, markLine: { silent: true, data: [{ type: 'average', name: '均值' }] } },
        { name: '预测单量', type: 'line', data: sorted.map(r => Math.round(r.predicted_orders)), lineStyle: { color: '#f59e0b', width: 2, type: 'dashed' }, itemStyle: { color: '#f59e0b' }, symbol: 'diamond', symbolSize: 8 },
        { name: '误差%', type: 'bar', yAxisIndex: 1, data: errPct.map(v => parseFloat(v.toFixed(1))), itemStyle: { color: p => Math.abs(p.value) > 5 ? '#ef4444' : '#22c55e', borderRadius: [4, 4, 0, 0] }, barWidth: '30%' },
      ],
    })
  }

  // 图表 B：流失特征重要性
  if (churnCoefs.value.length > 0) {
    init(chartB.value, {
      tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
      grid: { left: 130, right: 80, top: 10, bottom: 20 },
      xAxis: { type: 'value', name: '系数（正值推高流失风险）' },
      yAxis: { type: 'category', data: churnCoefs.value.map(c => FL[c.feature] || c.feature) },
      series: [{
        type: 'bar',
        data: churnCoefs.value.map(c => ({ value: c.value, itemStyle: { color: c.value > 0 ? '#ef4444' : '#22c55e' } })),
        label: { show: true, position: 'right', formatter: p => Number(p.value).toFixed(4), fontSize: 11 },
      }],
    })
  }

  // 图表 C：配送时间预测
  if (deliveryPreds.value.length > 0) {
    const sorted = [...deliveryPreds.value].sort((a, b) => a.actual_value - b.actual_value)
    init(chartC.value, {
      tooltip: { trigger: 'axis', formatter: p => `实际: <b>${p[0]?.value?.toFixed(1)}</b> min<br/>预测: <b>${p[1]?.value?.toFixed(1)}</b> min` },
      legend: { data: ['实际配送时长', '预测配送时长'], bottom: 5 },
      grid: { left: 70, right: 40, bottom: 40, top: 20 },
      xAxis: { type: 'category', data: sorted.map((_, i) => '#' + (i + 1)), name: '样本（按实际值升序）', nameTextStyle: { fontSize: 11, color: '#94a3b8' } },
      yAxis: { type: 'value', name: 'KPT（分钟）' },
      series: [
        { name: '实际配送时长', type: 'line', data: sorted.map(r => +r.actual_value.toFixed(1)), lineStyle: { color: '#4f6ef7', width: 2 }, itemStyle: { color: '#4f6ef7' }, symbol: 'circle', symbolSize: 6 },
        { name: '预测配送时长', type: 'line', data: sorted.map(r => +r.predicted_value.toFixed(1)), lineStyle: { color: '#f59e0b', width: 1.5, type: 'dashed' }, itemStyle: { color: '#f59e0b' }, symbol: 'diamond', symbolSize: 5 },
      ],
    })
  }

  // 图表 E：复购周期预测
  if (repurchasePreds.value.length > 0) {
    const sorted = [...repurchasePreds.value].sort((a, b) => a.actual_value - b.actual_value)
    init(chartE.value, {
      tooltip: { trigger: 'axis', formatter: p => `实际: <b>${p[0]?.value?.toFixed(0)}</b> 天<br/>预测: <b>${p[1]?.value?.toFixed(0)}</b> 天` },
      legend: { data: ['实际复购间隔', '预测复购间隔'], bottom: 5 },
      grid: { left: 70, right: 40, bottom: 40, top: 20 },
      xAxis: { type: 'category', data: sorted.map((_, i) => '#' + (i + 1)), name: '样本（按实际值升序）', nameTextStyle: { fontSize: 11, color: '#94a3b8' } },
      yAxis: { type: 'value', name: '复购间隔（天）' },
      series: [
        { name: '实际复购间隔', type: 'line', data: sorted.map(r => +r.actual_value.toFixed(0)), lineStyle: { color: '#4f6ef7', width: 2 }, itemStyle: { color: '#4f6ef7' }, symbol: 'circle', symbolSize: 6 },
        { name: '预测复购间隔', type: 'line', data: sorted.map(r => +r.predicted_value.toFixed(0)), lineStyle: { color: '#22c55e', width: 1.5, type: 'dashed' }, itemStyle: { color: '#22c55e' }, symbol: 'diamond', symbolSize: 5 },
      ],
    })
  }

  // 聚类饼图
  if (clusterData.value.length > 0) {
    init(clusterChartRef.value, {
      tooltip: { trigger: 'item', formatter: '{b}: {c} 家 ({d}%)' },
      series: [{
        type: 'pie', radius: ['45%', '75%'],
        data: clusterData.value.map(c => ({ name: c.cluster_label, value: parseInt(c.cnt) })),
        label: { formatter: '{b}\n{d}%' },
        emphasis: { itemStyle: { shadowBlur: 10, shadowColor: 'rgba(0,0,0,0.15)' } },
      }],
      color: ['#4f6ef7', '#f59e0b', '#22c55e', '#ef4444'],
    })
  }
}

async function runTrain() {
  try {
    await api.startTrain()
    jobRunning.value = true
    setTimeout(() => { jobRunning.value = false; loadData() }, 8000)
  } catch (e) { /* 静默处理 */ }
}

onMounted(() => { loadData() })
onBeforeUnmount(() => { charts.forEach(c => c.dispose()); charts = [] })
</script>
