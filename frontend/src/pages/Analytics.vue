<template>
  <div>
    <!-- 页面标题行 -->
    <div class="page-header">
      <div>
        <h2 class="page-title">深度分析</h2>
        <p class="page-subtitle">模型预测对比 · 特征分析 · 数据分布</p>
      </div>
    </div>

    <div v-if="loading" class="loading">加载分析数据中...</div>
    <div v-else>

      <!-- ① 模型指标速览条 -->
      <div class="metrics-bar">
        <div class="mb-item" v-for="m in metricBadges" :key="m.key">
          <div class="mb-label">{{ m.label }}</div>
          <div class="mb-val" :style="{color: m.color}">{{ m.display }}</div>
        </div>
      </div>

      <!-- ② 月度预测：实际 vs 预测 -->
      <div class="chart-panel">
        <div class="panel-header">
          <span class="panel-title">月度订单量预测（实际 vs 预测）</span>
          <span class="panel-badge" :style="{background: fcR2 >= 0.5 ? '#dcfce7' : '#fef9c3', color: fcR2 >= 0.5 ? '#16a34a' : '#a16207'}">
            R² = {{ fcR2.toFixed(4) }}
          </span>
        </div>
        <div ref="c1" class="chart-container tall"></div>
      </div>

      <!-- ③ 配送时间 + 复购周期 并排 -->
      <div class="chart-grid">
        <div class="chart-panel">
          <div class="panel-header">
            <span class="panel-title">配送时间预测（Model C）</span>
            <span class="panel-badge" style="background:#fff7ed;color:#c2410c">MAE = {{ delMAE.toFixed(1) }} 分钟</span>
          </div>
          <div ref="c2" class="chart-container short"></div>
        </div>
        <div class="chart-panel">
          <div class="panel-header">
            <span class="panel-title">复购周期预测（Model E）</span>
            <span class="panel-badge" style="background:#eff6ff;color:#1d4ed8">Acc = {{ (repAcc*100).toFixed(1) }}%</span>
          </div>
          <div ref="c3" class="chart-container short"></div>
        </div>
      </div>

      <!-- ④ 流失特征重要性 + RFM 分层 并排 -->
      <div class="chart-grid">
        <div class="chart-panel">
          <div class="panel-header">
            <span class="panel-title">客户流失 — 特征重要性（Model B）</span>
            <span class="panel-badge" style="background:#dcfce7;color:#16a34a">AUC = {{ chAUC.toFixed(4) }}</span>
          </div>
          <div ref="c4" class="chart-container"></div>
        </div>
        <div class="chart-panel">
          <div class="panel-header">
            <span class="panel-title">客户 RFM 三维分层</span>
          </div>
          <div ref="c5" class="chart-container"></div>
        </div>
      </div>

      <!-- ⑤ 评分分布 + 时段热力图 并排 -->
      <div class="chart-grid">
        <div class="chart-panel">
          <div class="panel-header">
            <span class="panel-title">评分分布</span>
          </div>
          <div ref="c6" class="chart-container short"></div>
        </div>
        <div class="chart-panel">
          <div class="panel-header">
            <span class="panel-title">时段热力图（小时 × 星期）</span>
          </div>
          <div ref="c7" class="chart-container short"></div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, nextTick, onMounted, onBeforeUnmount } from 'vue'
import * as echarts from 'echarts'
import { api } from '../api.js'

const loading = ref(true)
const fcR2 = ref(0), delMAE = ref(0), repAcc = ref(0), chAUC = ref(0)
const c1 = ref(null), c2 = ref(null), c3 = ref(null)
const c4 = ref(null), c5 = ref(null), c6 = ref(null), c7 = ref(null)
let allCharts = []

const W = ['周一', '周二', '周三', '周四', '周五', '周六', '周日']
const CL = {
  order_count: '下单次数', total_spent: '总消费', avg_order_value: '客单价',
  avg_rating: '均评分', days_since_last_order: '末单间隔', avg_kpt: '均配送时间', avg_distance: '均距离',
}

function ec(el) {
  if (!el) return null
  const c = echarts.init(el)
  allCharts.push(c)
  return c
}

// 顶部指标速览条数据
const metricBadges = computed(() => [
  { key: 'fcR2',   label: 'A. 月度预测 R²',   display: fcR2.value.toFixed(4),  color: fcR2.value >= 0.5 ? '#16a34a' : '#a16207' },
  { key: 'chAUC',  label: 'B. 流失 AUC',      display: chAUC.value.toFixed(4), color: chAUC.value >= 0.8 ? '#16a34a' : '#a16207' },
  { key: 'delMAE', label: 'C. 配送 MAE',      display: delMAE.value.toFixed(1) + ' 分', color: '#2563eb' },
  { key: 'repAcc', label: 'E. 复购 Acc',      display: (repAcc.value*100).toFixed(1) + '%', color: '#7c3aed' },
])

onMounted(async () => {
  try {
    const [mt, cs, rd, hm, ms, fc] = await Promise.all([
      api.metrics(), api.customerSegments(), api.ratingDist(),
      api.hourlyHeatmap(), api.monthlyStats(), api.forecastSeries(),
    ])

    const metrics = mt?.data || []
    const gm = (n) => Number((metrics.find(m => m.model_name === n) || {}).metric_value || 0)

    fcR2.value  = gm('model_forecast_r2')
    delMAE.value = gm('model_delivery_mae')
    repAcc.value = gm('model_repurchase_acc')
    chAUC.value  = gm('model_churn_auc')

    loading.value = false
    await nextTick()
    await nextTick()

    // ① 月度趋势（实际 vs 预测）
    const forecast = fc?.data || []
    if (forecast.length && c1.value) {
      const sorted = [...forecast].sort((a, b) => a.month.localeCompare(b.month))
      const c = ec(c1.value)
      c.setOption({
        tooltip: { trigger: 'axis', formatter: p => {
          const act = p[0]?.value||0, pred = p[1]?.value||0;
          return `${p[0]?.axisValue}<br/>实际: <b>${Math.round(act).toLocaleString()}</b> 单<br/>预测: <b>${Math.round(pred).toLocaleString()}</b> 单` 
        } },
        legend: { data: ['实际单量', '预测单量'], bottom: 0 },
        grid: { left: 70, right: 60, bottom: 40, top: 15 },
        xAxis: { type: 'category', data: sorted.map(r => r.month?.slice(0, 7)) },
        yAxis: { type: 'value', name: '订单数' },
        series: [
          { name: '实际单量', type: 'line', data: sorted.map(r => r.actual_orders), itemStyle: { color: '#4f6ef7' }, symbol: 'circle', symbolSize: 8, lineStyle: { width: 3 } },
          { name: '预测单量', type: 'line', data: sorted.map(r => Math.round(r.predicted_orders)), itemStyle: { color: '#f59e0b' }, symbol: 'diamond', symbolSize: 8, lineStyle: { width: 2, type: 'dashed' } },
        ],
      })
    }

    // ② 配送时间预测指标 — 展示为仪表盘
    if (c2.value) {
      const c = ec(c2.value)
      const mae = delMAE.value
      c.setOption({
        tooltip: { formatter: 'MAE（平均绝对误差）\n越低越好' },
        series: [{
          type: 'gauge', radius: '85%', center: ['50%', '55%'],
          startAngle: 180, endAngle: 0, min: 0, max: 60,
          progress: { show: true, width: 14 },
          pointer: { show: true },
          axisLine: { lineStyle: { width: 14 } },
          axisTick: { show: false },
          splitLine: { length: 12, lineStyle: { width: 2, color: '#999' } },
          axisLabel: { distance: 20, fontSize: 11, formatter: v => v + 'min' },
          detail: {
            valueAnimation: true, offsetCenter: [0, '-15%'],
            fontSize: 28, fontWeight: 'bold',
            formatter: v => v.toFixed(1) + '\nmin',
            color: mae < 20 ? '#16a34a' : mae < 35 ? '#a16207' : '#dc2626',
          },
          title: { show: true, offsetCenter: [0, '20%'], fontSize: 12, color: '#64748b' },
          data: [{ value: mae || 0, name: 'MAE（配送时间）' }],
          itemStyle: { color: mae < 20 ? '#22c55e' : mae < 35 ? '#f59e0b' : '#ef4444' },
        }],
      })
    }

    // ③ 复购周期分类预测 — 展示为仪表盘 (Accuracy %)
    if (c3.value) {
      const c = ec(c3.value)
      const accVal = Math.round((repAcc.value || 0) * 100)
      c.setOption({
        series: [{
          type: 'gauge', radius: '85%', center: ['50%', '55%'],
          startAngle: 180, endAngle: 0, min: 0, max: 100,
          progress: { show: true, width: 14 },
          pointer: { show: true },
          axisLine: { lineStyle: { width: 14 } },
          axisTick: { show: false },
          splitLine: { length: 12, lineStyle: { width: 2, color: '#999' } },
          axisLabel: { distance: 20, fontSize: 11, formatter: v => v + '%' },
          detail: {
            valueAnimation: true, offsetCenter: [0, '-15%'],
            fontSize: 28, fontWeight: 'bold',
            formatter: v => v.toFixed(0) + '%',
            color: accVal >= 60 ? '#16a34a' : accVal >= 40 ? '#a16207' : '#dc2626',
          },
          title: { show: true, offsetCenter: [0, '20%'], fontSize: 12, color: '#64748b' },
          data: [{ value: accVal || 0, name: '准确率（三分类）' }],
          itemStyle: { color: accVal >= 60 ? '#22c55e' : accVal >= 40 ? '#f59e0b' : '#ef4444' },
        }],
      })
    }

    // ④ 流失特征重要性
    const coefs = metrics
      .filter(m => m.model_name?.startsWith('model_churn_coef_'))
      .map(m => ({ f: m.model_name.replace('model_churn_coef_', ''), v: Number(m.metric_value) }))
      .sort((a, b) => Math.abs(b.v) - Math.abs(a.v))
    if (coefs.length && c4.value) {
      ec(c4.value).setOption({
        tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
        grid: { left: 110, right: 70, top: 10, bottom: 10 },
        xAxis: { type: 'value', name: '系数（正值推高流失概率）', nameTextStyle: { fontSize: 11, color: '#94a3b8' } },
        yAxis: { type: 'category', data: coefs.map(c => CL[c.f] || c.f) },
        series: [{
          type: 'bar',
          data: coefs.map(c => ({ value: c.v, itemStyle: { color: c.v > 0 ? '#ef4444' : '#22c55e', borderRadius: c.v > 0 ? [0, 4, 4, 0] : [4, 0, 0, 4] } })),
          label: { show: true, position: 'right', formatter: p => Number(p.value).toFixed(4), fontSize: 11 },
        }],
      })
    }

    // ⑤ RFM 分层双轴图
    const rfm = cs?.data || []
    if (rfm.length && c5.value) {
      ec(c5.value).setOption({
        tooltip: { trigger: 'axis' },
        legend: { data: ['客户数', '营收'], bottom: 0 },
        grid: { left: 60, right: 60, bottom: 35, top: 15 },
        xAxis: { type: 'category', data: rfm.map(s => s.segment), axisLabel: { rotate: 10, fontSize: 11 } },
        yAxis: [{ type: 'value', name: '客户数' }, { type: 'value', name: '营收 ₹' }],
        series: [
          { name: '客户数', type: 'bar', data: rfm.map(s => s.customer_count), itemStyle: { color: '#4f6ef7', borderRadius: [4, 4, 0, 0] } },
          { name: '营收', type: 'line', yAxisIndex: 1, data: rfm.map(s => s.total_revenue), itemStyle: { color: '#22c55e' }, smooth: true },
        ],
      })
    }

    // ⑥ 评分分布
    const rdd = rd?.data || []
    if (rdd.length && c6.value) {
      ec(c6.value).setOption({
        tooltip: { trigger: 'axis', formatter: p => `${p[0].name}<br/>订单数: <b>${p[0].value.toLocaleString()}</b>` },
        grid: { left: 50, right: 20, bottom: 30, top: 15 },
        xAxis: { type: 'category', data: rdd.map(r => r.rating + ' ★') },
        yAxis: { type: 'value', name: '订单数' },
        series: [{
          type: 'bar',
          data: rdd.map(r => ({
            value: r.order_count,
            itemStyle: { borderRadius: [6, 6, 0, 0], color: r.rating >= 4 ? '#22c55e' : r.rating >= 3 ? '#f59e0b' : '#ef4444' },
          })),
          label: { show: true, position: 'top', fontSize: 11 },
        }],
      })
    }

    // ⑦ 时段热力图
    const hmData = hm?.data || []
    if (hmData.length && c7.value) {
      const matrix = hmData.map(r => [r.hour_of_day, r.day_of_week, r.order_count])
      const mv = Math.max(...hmData.map(r => r.order_count))
      ec(c7.value).setOption({
        tooltip: { position: 'top', formatter: p => `${W[p.data[1]]} ${p.data[0]}:00<br/>订单量: <b>${p.data[2]}</b>` },
        grid: { left: 55, right: 15, top: 8, bottom: 40 },
        xAxis: { type: 'category', data: Array.from({ length: 24 }, (_, i) => `${i}h`), splitArea: { show: true } },
        yAxis: { type: 'category', data: W, splitArea: { show: true } },
        visualMap: { min: 0, max: mv, orient: 'horizontal', left: 'center', bottom: 0, inRange: { color: ['#eef2ff', '#4f6ef7'] } },
        series: [{ type: 'heatmap', data: matrix, emphasis: { itemStyle: { shadowBlur: 10 } } }],
      })
    }
  } catch (e) {
    loading.value = false
    console.error('Analytics error:', e)
  }
})

onBeforeUnmount(() => { allCharts.forEach(c => c?.dispose()); allCharts = [] })
</script>

<style scoped>
.page-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  margin-bottom: 20px;
}
.page-title {
  font-size: 22px;
  font-weight: 700;
  color: #1e293b;
}
.page-subtitle {
  font-size: 13px;
  color: #94a3b8;
  margin-top: 2px;
}

/* 顶部指标速览条 */
.metrics-bar {
  display: flex;
  gap: 0;
  background: #fff;
  border: 1px solid #e2e8f0;
  border-radius: 12px;
  margin-bottom: 16px;
  overflow: hidden;
}
.mb-item {
  flex: 1;
  padding: 14px 20px;
  border-right: 1px solid #f1f5f9;
  transition: background 0.2s;
}
.mb-item:last-child { border-right: none; }
.mb-item:hover { background: #f8fafc; }
.mb-label {
  font-size: 11px;
  color: #94a3b8;
  text-transform: uppercase;
  letter-spacing: 0.5px;
  margin-bottom: 4px;
}
.mb-val {
  font-size: 20px;
  font-weight: 700;
  letter-spacing: -0.5px;
}

/* 面板标题行（含徽标） */
.panel-header {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 14px;
}
.panel-badge {
  font-size: 12px;
  font-weight: 600;
  padding: 2px 10px;
  border-radius: 20px;
  white-space: nowrap;
}
</style>
