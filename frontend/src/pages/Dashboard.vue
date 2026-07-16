<template>
  <div class="ds-root">

    <!-- ═══ 顶部控制栏 ═══ -->
    <div class="ds-topbar">
      <div class="ds-brand">
        <span class="ds-logo"></span>
        <span class="ds-title">外卖订单分析大屏</span>
      </div>
      <div class="ds-filters">
        <span class="fl-label">城市</span>
        <button
          v-for="c in ['全部', ...allCities]" :key="c"
          :class="['chip', { active: c === '全部' ? !activeCity : activeCity === c }]"
          @click="setCity(c === '全部' ? null : c)"
        >{{ c }}</button>
        <span class="fl-sep"></span>
        <span class="fl-label">评分</span>
        <button
          v-for="r in [5,4,3,2,1]" :key="r"
          :class="['chip', { active: activeRating === r }]"
          @click="setRating(activeRating === r ? 0 : r)"
        >{{ r }}★+</button>
      </div>
      <div class="ds-actions">
        <span class="ds-clock">{{ clock }}</span>
        <button class="ds-btn" @click="loadData">刷新</button>
        <button class="ds-btn ds-btn-reset" v-if="hasFilter" @click="resetAll">重置</button>
      </div>
    </div>

    <!-- ═══ KPI 条 ═══ -->
    <div class="ds-kpi-bar">
      <div class="kpi-card" v-for="k in kpiList" :key="k.label">
        <div class="kpi-val" :style="{ color: k.color }">{{ k.val }}</div>
        <div class="kpi-label">{{ k.label }}</div>
      </div>
    </div>

    <!-- ═══ 主体：三栏 + 底部 ═══ -->
    <div class="ds-body">

      <!-- ─── 左侧图表列 ─── -->
      <div class="ds-col ds-left">
        <div class="ds-panel">
          <div class="panel-hd">月度营收趋势</div>
          <div ref="cTrend" class="panel-chart" style="height:200px;"></div>
        </div>
        <div class="ds-panel">
          <div class="panel-hd">客户流失特征重要性</div>
          <div ref="cChurn" class="panel-chart" style="height:200px;"></div>
        </div>
        <div class="ds-panel">
          <div class="panel-hd">客户 RFM 分层</div>
          <div ref="cRFM" class="panel-chart" style="height:180px;"></div>
        </div>
      </div>

      <!-- ─── 中央地图 ─── -->
      <div class="ds-center">
        <div class="map-title">城市热点分布图<span class="map-hint">点击城市联动过滤</span></div>
        <div ref="cMap" class="map-canvas"></div>
        <div class="map-legend">
          <span class="leg-dot" style="background:#ef4444;"></span>高订单量
          <span class="leg-dot" style="background:#f59e0b;margin-left:12px;"></span>中订单量
          <span class="leg-dot" style="background:#4f6ef7;margin-left:12px;"></span>低订单量
          <span v-if="activeCity" class="leg-active">当前过滤：{{ activeCity }}</span>
        </div>
      </div>

      <!-- ─── 右侧图表列 ─── -->
      <div class="ds-col ds-right">
        <div class="ds-panel">
          <div class="panel-hd">评分分布</div>
          <div ref="cRating" class="panel-chart" style="height:180px;"></div>
        </div>
        <div class="ds-panel">
          <div class="panel-hd">餐厅聚类分布<span class="panel-hint">点击过滤</span></div>
          <div ref="cCluster" class="panel-chart" style="height:190px;"></div>
        </div>
        <div class="ds-panel">
          <div class="panel-hd">时段热力图</div>
          <div ref="cHeatmap" class="panel-chart" style="height:210px;"></div>
        </div>
      </div>
    </div>

    <!-- ═══ 底部：餐厅排行表 ═══ -->
    <div class="ds-bottom">
      <div class="ds-panel ds-table-panel">
        <div class="table-hd">
          <span class="panel-hd" style="margin-bottom:0;">餐厅排行（{{ filteredRest.length }} 家）</span>
          <div class="table-controls">
            <input v-model="search" class="tbl-search" placeholder="搜索餐厅名..." />
            <select v-model="sortKey" class="tbl-sort">
              <option value="total_revenue">按营收</option>
              <option value="order_count">按订单量</option>
              <option value="avg_rating">按评分</option>
            </select>
          </div>
        </div>
        <table class="ds-tbl">
          <thead>
            <tr>
              <th>#</th><th>餐厅名称</th><th>城市</th>
              <th>订单量</th><th>营收 (₹)</th><th>评分</th><th>聚类</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="(r, i) in pagedRest" :key="r.restaurant_id"
              :class="{ 'row-sel': sel?.restaurant_id === r.restaurant_id }"
              @click="sel = sel?.restaurant_id === r.restaurant_id ? null : r"
            >
              <td class="td-num">{{ (page - 1) * PAGE + i + 1 }}</td>
              <td class="td-name">{{ r.restaurant_name }}</td>
              <td>{{ r.city }}</td>
              <td>{{ (r.order_count || 0).toLocaleString() }}</td>
              <td class="td-rev">₹{{ Math.round(r.total_revenue || 0).toLocaleString() }}</td>
              <td>
                <span class="rating-badge" :style="{ background: ratingBg(r.avg_rating) }">
                  {{ (r.avg_rating || 0).toFixed(1) }}
                </span>
              </td>
              <td>
                <span class="cluster-tag" v-if="r.cluster != null">{{ clusterLabel(r.cluster) }}</span>
              </td>
            </tr>
            <tr v-if="!pagedRest.length">
              <td colspan="7" style="text-align:center;color:#94a3b8;padding:20px;">无匹配数据</td>
            </tr>
          </tbody>
        </table>
        <div class="tbl-pager" v-if="totalPages > 1">
          <button :disabled="page <= 1" @click="page--">上一页</button>
          <span>{{ page }} / {{ totalPages }}</span>
          <button :disabled="page >= totalPages" @click="page++">下一页</button>
        </div>
      </div>
    </div>

    <!-- ═══ 右侧详情侧板 ═══ -->
    <div class="ds-side" :class="{ show: sel }">
      <template v-if="sel">
        <div class="side-hd">
          {{ sel.restaurant_name }}
          <button @click="sel = null">×</button>
        </div>
        <div class="side-row"><span>城市</span><b>{{ sel.city }}</b></div>
        <div class="side-row"><span>订单量</span><b>{{ (sel.order_count || 0).toLocaleString() }}</b></div>
        <div class="side-row"><span>营收</span><b style="color:#16a34a;">₹{{ Math.round(sel.total_revenue || 0).toLocaleString() }}</b></div>
        <div class="side-row"><span>均评分</span><b style="color:#f59e0b;">{{ (sel.avg_rating || 0).toFixed(1) }}</b></div>
        <div class="side-row"><span>聚类</span><b>{{ sel.cluster != null ? clusterLabel(sel.cluster) : '—' }}</b></div>
        <div class="side-row" v-if="sel.avg_kpt"><span>均配送时间</span><b>{{ (+sel.avg_kpt).toFixed(0) }} 分钟</b></div>
        <div class="side-row" v-if="sel.avg_distance"><span>均配送距离</span><b>{{ (+sel.avg_distance).toFixed(1) }} km</b></div>
      </template>
    </div>

  </div>
</template>

<script setup>
import { ref, computed, nextTick, onMounted, onBeforeUnmount } from 'vue'
import * as echarts from 'echarts'
import indiaMap from '../assets/india.json'
import { api } from '../api.js'

echarts.registerMap('india', indiaMap)

const PAGE = 8
const page = ref(1)
const sel = ref(null)
const search = ref('')
const sortKey = ref('total_revenue')
const activeCity = ref(null)
const activeRating = ref(0)
const activeCluster = ref(null)
const clock = ref('')
const hasFilter = computed(() => activeCity.value || activeRating.value || activeCluster.value)

const summary = ref({})
const monthly = ref([])
const topAll = ref([])
const rfmRaw = ref([])
const ratingRaw = ref([])
const heatmapRaw = ref([])
const clustersAll = ref([])
const metricsRaw = ref([])
const citiesRaw = ref([])
const allCities = ref([])

const cTrend = ref(null), cChurn = ref(null), cRFM = ref(null)
const cMap = ref(null), cRating = ref(null), cCluster = ref(null), cHeatmap = ref(null)
let C = []
let timers = []

const CLUSTER_NAMES = { 0: '高销量高评分', 1: '高销量低评分', 2: '低销量高评分', 3: '低销量低评分' }
function clusterLabel(id) { return CLUSTER_NAMES[id] || 'Cluster ' + id }
function ratingBg(r) {
  if (!r) return '#e2e8f0'
  return r >= 4 ? '#dcfce7' : r >= 3 ? '#fef9c3' : '#fee2e2'
}

// ── KPI ──
const kpiList = computed(() => {
  const s = summary.value
  const f = filteredRest.value
  const fRev = f.reduce((a, r) => a + (r.total_revenue || 0), 0)
  const fOrd = f.reduce((a, r) => a + (r.order_count || 0), 0)
  const fRat = f.length ? f.reduce((a, r) => a + (r.avg_rating || 0), 0) / f.length : 0
  return [
    { label: '平台总订单',    val: (s.total_orders || 0).toLocaleString(),   color: '#4f6ef7' },
    { label: '过滤订单量',    val: fOrd.toLocaleString(),                    color: '#f59e0b' },
    { label: '平台总营收',    val: '₹' + Math.round(s.total_revenue || 0).toLocaleString(), color: '#22c55e' },
    { label: '过滤营收',      val: '₹' + Math.round(fRev).toLocaleString(), color: '#06b6d4' },
    { label: '过滤均评分',    val: fRat.toFixed(2),                          color: '#a78bfa' },
    { label: '过滤餐厅数',    val: f.length.toLocaleString(),                color: '#f43f5e' },
  ]
})

// ── 过滤 ──
const filteredRest = computed(() => {
  let d = topAll.value
  if (activeCity.value)    d = d.filter(r => r.city === activeCity.value)
  if (activeRating.value)  d = d.filter(r => (r.avg_rating || 0) >= activeRating.value)
  if (activeCluster.value != null) d = d.filter(r => r.cluster === activeCluster.value)
  if (search.value.trim()) {
    const q = search.value.toLowerCase()
    d = d.filter(r => r.restaurant_name?.toLowerCase().includes(q))
  }
  const k = sortKey.value
  return [...d].sort((a, b) => (b[k] || 0) - (a[k] || 0))
})

const totalPages = computed(() => Math.max(1, Math.ceil(filteredRest.value.length / PAGE)))
const pagedRest  = computed(() => filteredRest.value.slice((page.value - 1) * PAGE, page.value * PAGE))

// ── 操作 ──
function setCity(c)  { activeCity.value = c;   page.value = 1; redraw() }
function setRating(r){ activeRating.value = r; page.value = 1 }
function resetAll()  {
  activeCity.value = null; activeRating.value = 0; activeCluster.value = null
  search.value = ''; page.value = 1; sel.value = null; redraw()
}

// ── ECharts 工具 ──
function ec(el) {
  if (!el) return null
  const exist = echarts.getInstanceByDom(el)
  if (exist) { exist.dispose() }
  const c = echarts.init(el)
  C.push(c)
  return c
}
function disposeAll() { C.forEach(c => { try { c.dispose() } catch(_){} }); C = [] }

// ── 地图城市真实经纬度坐标 ──
const GEO = {
  'Delhi NCR':  [77.2, 28.6], 'Delhi': [77.2, 28.6],
  'Mumbai':     [72.9, 19.0], 'Bangalore': [77.6, 12.9],
  'Hyderabad':  [78.5, 17.4], 'Chennai':   [80.2, 13.1],
  'Kolkata':    [88.4, 22.6], 'Pune':      [73.8, 18.5],
  'Ahmedabad':  [72.6, 23.0], 'Jaipur':    [75.8, 26.9],
}
function findGeo(city) {
  if (!city) return null
  const key = Object.keys(GEO).find(k => k.toLowerCase() === city.toLowerCase())
  return key ? GEO[key] : null
}

// ── 图表渲染 ──
function renderTrend() {
  if (!monthly.value.length || !cTrend.value) return
  const d = monthly.value
  const c = ec(cTrend.value)
  c.setOption({
    tooltip: { trigger: 'axis', formatter: p => `${p[0].axisValue}<br/>营收: ₹${Math.round(p[0]?.value||0).toLocaleString()}<br/>订单: ${(p[1]?.value||0).toLocaleString()}` },
    legend: { data: ['营收', '订单数'], right: 0, top: 0, textStyle: { fontSize: 11 } },
    grid: { left: 50, right: 10, bottom: 24, top: 28 },
    xAxis: { type: 'category', data: d.map(r => r.month?.slice(0, 7)), axisLabel: { fontSize: 10, rotate: 30 } },
    yAxis: [{ type: 'value', name: '₹', nameTextStyle: { fontSize: 10 }, axisLabel: { fontSize: 10 } },
            { type: 'value', name: '单', nameTextStyle: { fontSize: 10 }, axisLabel: { fontSize: 10 } }],
    series: [
      { name: '营收', type: 'bar', data: d.map(r => r.total_revenue), itemStyle: { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [{ offset: 0, color: '#6366f1' }, { offset: 1, color: '#a5b4fc' }]), borderRadius: [3, 3, 0, 0] } },
      { name: '订单数', type: 'line', yAxisIndex: 1, data: d.map(r => r.order_count), itemStyle: { color: '#22c55e' }, smooth: true, lineStyle: { width: 2 }, symbol: 'none' },
    ],
  }, true)
}

function renderMap() {
  if (!cMap.value) { console.warn('No cMap ref'); return }
  const raw = citiesRaw.value.map(r => ({ ...r, px: findGeo(r.city) })).filter(r => r.px)
  if (!raw.length) return
  const maxV = Math.max(...raw.map(r => r.order_count), 1)
  const c = ec(cMap.value)
  c.off('click')
  c.on('click', p => { if (p.data?.name) setCity(activeCity.value === p.data.name ? null : p.data.name) })
  
  c.setOption({
    backgroundColor: 'transparent',
    tooltip: {
      formatter: p => `<b>${p.data.name}</b><br/>订单: ${(p.data.orders||0).toLocaleString()}<br/>营收: ₹${Math.round(p.data.revenue||0).toLocaleString()}<br/>评分: ${(p.data.rating||0).toFixed(1)}<br/><span style="color:#94a3b8;font-size:11px;">点击联动过滤</span>`,
    },
    geo: {
      map: 'india',
      roam: true,
      zoom: 1.8,
      center: [78.9629, 22.5937],
      label: { show: false },
      itemStyle: {
        areaColor: 'rgba(79,110,247,0.1)',
        borderColor: 'rgba(79,110,247,0.4)',
        borderWidth: 1.5,
      },
      emphasis: { itemStyle: { areaColor: 'rgba(79,110,247,0.2)' } }
    },
    series: [
      {
        type: 'scatter',
        coordinateSystem: 'geo',
        silent: true,
        data: raw.map(r => ({ name: r.city, value: [r.px[0], r.px[1]] })),
        symbolSize: 0,
        label: { show: true, formatter: '{b}', fontSize: 14, fontWeight: 'bold', color: '#e2e8f0', textBorderColor: '#0f172a', textBorderWidth: 4 },
        emphasis: { label: { fontSize: 18 } },
        zlevel: 0,
      },
      {
        type: 'effectScatter',
        coordinateSystem: 'geo',
        data: raw.map(r => ({
          name: r.city, value: [r.px[0], r.px[1], r.order_count],
          orders: r.order_count, revenue: r.total_revenue, rating: r.avg_rating,
        })),
        symbolSize: val => Math.max(Math.sqrt(val[2] / maxV) * 70 + 18, 16),
        rippleEffect: { brushType: 'stroke', scale: 4.5, period: 3 },
        itemStyle: {
          color: p => {
            const ratio = (p.data.orders || 0) / maxV
            if (activeCity.value && activeCity.value !== p.data.name) return 'rgba(180,180,180,0.2)'
            return ratio > 0.7 ? 'rgba(239,68,68,0.45)' : ratio > 0.4 ? 'rgba(245,158,11,0.45)' : 'rgba(79,110,247,0.45)'
          },
        },
        zlevel: 1,
      },
      {
        type: 'scatter',
        coordinateSystem: 'geo',
        data: raw.map(r => ({
          name: r.city, value: [r.px[0], r.px[1], r.order_count],
          orders: r.order_count, revenue: r.total_revenue, rating: r.avg_rating,
        })),
        symbolSize: val => Math.max(Math.sqrt(val[2] / maxV) * 50 + 14, 12),
        itemStyle: {
          color: p => {
            if (activeCity.value && activeCity.value !== p.data.name) return 'rgba(150,150,150,0.25)'
            const ratio = (p.data.orders || 0) / maxV
            const base = ratio > 0.7 ? ['#ef4444','#fca5a5'] : ratio > 0.4 ? ['#f59e0b','#fcd34d'] : ['#4f6ef7','#93c5fd']
            return new echarts.graphic.LinearGradient(0, 0, 0, 1, [
              { offset: 0, color: base[0] }, { offset: 1, color: base[1] },
            ])
          },
          borderColor: 'rgba(255,255,255,0.7)',
          borderWidth: 2,
          shadowBlur: 18,
          shadowColor: 'rgba(0,0,0,0.2)',
          opacity: p => (activeCity.value && activeCity.value !== p.data.name) ? 0.25 : 1,
        },
        label: {
          show: true,
          formatter: p => '₹' + Math.round((p.data.revenue || 0) / 1000) + 'K',
          fontSize: 11, fontWeight: '600',
          color: '#f1f5f9',
          textBorderColor: 'rgba(0,0,0,0.7)',
          textBorderWidth: 2,
          position: 'inside',
        },
        emphasis: { scale: 1.2 },
        zlevel: 2,
      },
    ],
  }, true)
}

function renderChurn() {
  if (!cChurn.value) return
  const FL = { order_count: '下单频率', total_spent: '总消费', avg_order_value: '客单价', avg_rating: '均评分', days_since_last_order: '末单间隔', avg_kpt: '均配送时间', avg_distance: '均距离' }
  const coefs = metricsRaw.value
    .filter(m => m.model_name?.startsWith('model_churn_coef_'))
    .map(m => ({ f: m.model_name.replace('model_churn_coef_', ''), v: Number(m.metric_value) }))
    .sort((a, b) => Math.abs(b.v) - Math.abs(a.v))
  if (!coefs.length) return
  ec(cChurn.value).setOption({
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
    grid: { left: 80, right: 55, top: 5, bottom: 5 },
    xAxis: { type: 'value', axisLabel: { fontSize: 10 } },
    yAxis: { type: 'category', data: coefs.map(c => FL[c.f] || c.f), axisLabel: { fontSize: 10 } },
    series: [{ type: 'bar', data: coefs.map(c => ({ value: c.v, itemStyle: { color: c.v > 0 ? '#ef4444' : '#22c55e', borderRadius: c.v > 0 ? [0, 4, 4, 0] : [4, 0, 0, 4] } })), label: { show: true, position: 'right', fontSize: 10, formatter: p => Number(p.value).toFixed(3) } }],
  }, true)
}

function renderRFM() {
  if (!rfmRaw.value.length || !cRFM.value) return
  const d = rfmRaw.value
  ec(cRFM.value).setOption({
    tooltip: { trigger: 'axis', textStyle: { fontSize: 11 } },
    legend: { data: ['客户数', '营收'], bottom: 0, textStyle: { fontSize: 10 } },
    grid: { left: 45, right: 45, bottom: 24, top: 10 },
    xAxis: { type: 'category', data: d.map(s => s.segment), axisLabel: { fontSize: 9, rotate: 10 } },
    yAxis: [{ type: 'value', axisLabel: { fontSize: 9 } }, { type: 'value', axisLabel: { fontSize: 9 } }],
    series: [
      { name: '客户数', type: 'bar', data: d.map(s => s.customer_count), itemStyle: { color: '#4f6ef7', borderRadius: [3, 3, 0, 0] } },
      { name: '营收', type: 'line', yAxisIndex: 1, data: d.map(s => s.total_revenue), itemStyle: { color: '#22c55e' }, smooth: true, lineStyle: { width: 2 }, symbol: 'none' },
    ],
  }, true)
}

function renderRating() {
  if (!ratingRaw.value.length || !cRating.value) return
  const d = ratingRaw.value
  ec(cRating.value).setOption({
    tooltip: { trigger: 'axis', formatter: p => `${p[0].name}<br/>订单: <b>${(p[0].value || 0).toLocaleString()}</b>` },
    grid: { left: 40, right: 10, bottom: 24, top: 10 },
    xAxis: { type: 'category', data: d.map(r => r.rating + '★'), axisLabel: { fontSize: 11 } },
    yAxis: { type: 'value', axisLabel: { fontSize: 10 } },
    series: [{
      type: 'bar',
      data: d.map(r => ({ value: r.order_count, itemStyle: { borderRadius: [5, 5, 0, 0], color: r.rating >= 4 ? '#22c55e' : r.rating >= 3 ? '#f59e0b' : '#ef4444' } })),
      label: { show: true, position: 'top', fontSize: 10 },
    }],
  }, true)
}

function renderCluster() {
  const agg = {}
  clustersAll.value.forEach(r => {
    if (!agg[r.cluster]) agg[r.cluster] = { name: clusterLabel(r.cluster), value: 0, clusterId: r.cluster }
    agg[r.cluster].value++
  })
  const d = Object.values(agg)
  if (!d.length || !cCluster.value) return
  const c = ec(cCluster.value)
  c.off('click')
  c.on('click', p => {
    const cid = p.data?.clusterId
    if (cid == null) return
    activeCluster.value = activeCluster.value === cid ? null : cid
    page.value = 1
    renderCluster()
  })
  c.setOption({
    tooltip: { trigger: 'item', formatter: p => `<b>${p.name}</b><br/>餐厅数: ${p.value} (${p.percent}%)<br/><span style="color:#94a3b8;font-size:11px;">点击过滤</span>` },
    series: [{
      type: 'pie', radius: ['38%', '68%'],
      data: d.map(item => ({
        ...item,
        itemStyle: { opacity: activeCluster.value != null && activeCluster.value !== item.clusterId ? 0.3 : 1 },
      })),
      label: {
        formatter: '{b}\n{d}%',
        fontSize: 12,
        color: '#e2e8f0',
        lineHeight: 16,
      },
      emphasis: { itemStyle: { shadowBlur: 10, shadowColor: 'rgba(0,0,0,0.15)' } },
    }],
    color: ['#4f6ef7', '#f59e0b', '#22c55e', '#ef4444'],
  }, true)
}

function renderHeatmap() {
  if (!heatmapRaw.value.length || !cHeatmap.value) return
  const W = ['周一', '周二', '周三', '周四', '周五', '周六', '周日']
  const hm = heatmapRaw.value.map(r => [r.hour_of_day, r.day_of_week, r.order_count])
  const mv = Math.max(...heatmapRaw.value.map(r => r.order_count), 1)
  ec(cHeatmap.value).setOption({
    tooltip: { position: 'top', formatter: p => `${W[p.data[1]]} ${String(p.data[0]).padStart(2,'0')}:00<br/>订单: <b>${p.data[2]}</b>` },
    grid: { left: 36, right: 10, top: 5, bottom: 32 },
    xAxis: { type: 'category', data: Array.from({ length: 24 }, (_, i) => `${i}h`), axisLabel: { fontSize: 9 }, splitArea: { show: true } },
    yAxis: { type: 'category', data: W, axisLabel: { fontSize: 9 }, splitArea: { show: true } },
    visualMap: { min: 0, max: mv, orient: 'horizontal', left: 'center', bottom: 0, textStyle: { fontSize: 9 }, inRange: { color: ['#eef2ff', '#4f6ef7'] }, itemWidth: 10, itemHeight: 60 },
    series: [{ type: 'heatmap', data: hm, emphasis: { itemStyle: { shadowBlur: 8 } } }],
  }, true)
}

function redraw() {
  renderTrend(); renderMap(); renderChurn(); renderRFM()
  renderRating(); renderCluster(); renderHeatmap()
}

async function loadData() {
  disposeAll()
  try {
    const [s, m, tr, cs, mt, cl, ct, rd, hm] = await Promise.all([
      api.summary(), api.monthlyStats(), api.topRestaurants(),
      api.customerSegments(), api.metrics(), api.clusters(),
      api.cityStats(), api.ratingDist(), api.hourlyHeatmap(),
    ])

    const clusters = cl?.data || []
    const clusterMap = {}
    clusters.forEach(c => { clusterMap[c.restaurant_id] = c.cluster })

    summary.value      = s?.data || {}
    monthly.value      = m?.data || []
    topAll.value       = (tr?.data || []).map(r => ({ ...r, cluster: clusterMap[r.restaurant_id] }))
    rfmRaw.value       = cs?.data || []
    metricsRaw.value   = mt?.data || []
    clustersAll.value  = clusters
    citiesRaw.value    = ct?.data || []
    ratingRaw.value    = rd?.data || []
    heatmapRaw.value   = hm?.data || []
    allCities.value    = [...new Set((citiesRaw.value || []).map(r => r.city).filter(Boolean))]
  } catch (e) { console.error('Dashboard load error:', e) }

  await nextTick()
  setTimeout(() => { redraw() }, 100)
}

onMounted(() => {
  const tick = () => { clock.value = new Date().toLocaleString('zh-CN', { hour12: false }) }
  tick()
  timers.push(setInterval(tick, 1000))
  loadData()
  window.addEventListener('resize', () => C.forEach(c => c?.resize()))
})
onBeforeUnmount(() => { 
  window.removeEventListener('resize', () => C.forEach(c => c?.resize()))
  timers.forEach(clearInterval)
  disposeAll() 
})
</script>

<style scoped>
/* ─── 根容器 ─── */
.ds-root {
  min-height: 100vh;
  background: linear-gradient(135deg, #0f172a 0%, #1e293b 50%, #0f172a 100%);
  font-family: "Noto Sans SC", -apple-system, BlinkMacSystemFont, sans-serif;
  color: #e2e8f0;
  display: flex;
  flex-direction: column;
}

/* ─── 顶部控制栏 ─── */
.ds-topbar {
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 10px 24px;
  background: rgba(255,255,255,0.04);
  border-bottom: 1px solid rgba(255,255,255,0.08);
  backdrop-filter: blur(8px);
  position: sticky;
  top: 0;
  z-index: 60;
}
.ds-brand { display: flex; align-items: center; gap: 10px; flex-shrink: 0; }
.ds-logo {
  width: 28px; height: 28px; border-radius: 8px;
  background: linear-gradient(135deg, #4f6ef7, #06b6d4);
  display: inline-block;
}
.ds-title { font-size: 15px; font-weight: 700; color: #f1f5f9; letter-spacing: 0.5px; }
.ds-filters { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; flex: 1; }
.fl-label { font-size: 11px; color: #64748b; flex-shrink: 0; }
.fl-sep { width: 1px; height: 16px; background: rgba(255,255,255,0.12); margin: 0 4px; flex-shrink: 0; }
.chip {
  padding: 3px 11px; border-radius: 20px;
  border: 1px solid rgba(255,255,255,0.12);
  background: rgba(255,255,255,0.05);
  font-size: 11px; cursor: pointer; color: #94a3b8;
  transition: all 0.15s;
}
.chip:hover { border-color: #4f6ef7; color: #4f6ef7; }
.chip.active { background: #4f6ef7; color: #fff; border-color: #4f6ef7; }
.ds-actions { display: flex; align-items: center; gap: 10px; flex-shrink: 0; }
.ds-clock { font-size: 13px; font-variant-numeric: tabular-nums; color: #4f6ef7; font-weight: 600; }
.ds-btn {
  padding: 4px 14px; border-radius: 6px;
  border: 1px solid rgba(255,255,255,0.15);
  background: rgba(255,255,255,0.06);
  color: #cbd5e1; font-size: 12px; cursor: pointer;
  transition: all 0.15s;
}
.ds-btn:hover { background: rgba(255,255,255,0.12); }
.ds-btn-reset { border-color: rgba(239,68,68,0.4); color: #f87171; }
.ds-btn-reset:hover { background: rgba(239,68,68,0.1); }

/* ─── KPI 条 ─── */
.ds-kpi-bar {
  display: flex;
  padding: 10px 24px;
  gap: 2px;
  background: rgba(255,255,255,0.03);
  border-bottom: 1px solid rgba(255,255,255,0.07);
}
.kpi-card { flex: 1; text-align: center; padding: 6px 0; border-right: 1px solid rgba(255,255,255,0.08); }
.kpi-card:last-child { border-right: none; }
.kpi-val { font-size: 20px; font-weight: 700; }
.kpi-label { font-size: 10px; color: #64748b; text-transform: uppercase; letter-spacing: 0.5px; margin-top: 2px; }

/* ─── 主体三栏 ─── */
.ds-body {
  display: grid;
  grid-template-columns: 280px 1fr 280px;
  gap: 12px;
  padding: 12px 16px;
  flex: 1;
}

/* ─── 左右图表列 ─── */
.ds-col { display: flex; flex-direction: column; gap: 10px; }

/* ─── 面板 ─── */
.ds-panel {
  background: rgba(255,255,255,0.04);
  border: 1px solid rgba(255,255,255,0.08);
  border-radius: 12px;
  padding: 12px 14px;
  backdrop-filter: blur(4px);
  transition: box-shadow 0.2s;
}
.ds-panel:hover { box-shadow: 0 4px 20px rgba(79,110,247,0.12); }
.panel-hd {
  font-size: 12px; font-weight: 600; color: #94a3b8;
  margin-bottom: 8px; text-transform: uppercase; letter-spacing: 0.5px;
}
.panel-hint { font-size: 10px; font-weight: 400; color: #475569; margin-left: 8px; text-transform: none; }
.panel-chart { width: 100%; }

/* ─── 中央地图区 ─── */
.ds-center {
  display: flex;
  flex-direction: column;
  background: rgba(255,255,255,0.03);
  border: 1px solid rgba(255,255,255,0.08);
  border-radius: 16px;
  padding: 14px 16px;
  position: relative;
  backdrop-filter: blur(4px);
}
.map-title {
  font-size: 14px; font-weight: 700; color: #f1f5f9;
  margin-bottom: 10px; display: flex; align-items: center; gap: 12px;
}
.map-hint { font-size: 11px; font-weight: 400; color: #475569; }
.map-canvas { flex: 1; height: 500px; width: 100%; display: block; }
@media (min-height: 900px) { .map-canvas { height: 560px; } }
@media (min-height: 1100px) { .map-canvas { height: 640px; } }
.map-legend {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 11px;
  color: #64748b;
  margin-top: 8px;
  padding-top: 8px;
  border-top: 1px solid rgba(255,255,255,0.06);
}
.leg-dot {
  width: 10px; height: 10px; border-radius: 50%; display: inline-block;
}
.leg-active {
  margin-left: auto;
  background: rgba(79,110,247,0.2);
  color: #818cf8;
  padding: 2px 10px;
  border-radius: 12px;
  font-weight: 600;
}

/* ─── 底部表格区 ─── */
.ds-bottom { padding: 0 16px 16px; }
.ds-table-panel { background: rgba(255,255,255,0.04); border: 1px solid rgba(255,255,255,0.08); border-radius: 12px; padding: 14px 16px; }
.table-hd { display: flex; align-items: center; justify-content: space-between; margin-bottom: 12px; }
.table-controls { display: flex; gap: 8px; }
.tbl-search {
  padding: 5px 12px; border-radius: 6px;
  border: 1px solid rgba(255,255,255,0.1);
  background: rgba(255,255,255,0.05);
  color: #e2e8f0; font-size: 12px; width: 180px;
  outline: none;
}
.tbl-search:focus { border-color: #4f6ef7; }
.tbl-sort {
  padding: 5px 10px; border-radius: 6px;
  border: 1px solid rgba(255,255,255,0.1);
  background: rgba(255,255,255,0.05);
  color: #e2e8f0; font-size: 12px; cursor: pointer; outline: none;
}
.ds-tbl { width: 100%; border-collapse: collapse; font-size: 12px; }
.ds-tbl th {
  padding: 6px 10px; text-align: left;
  border-bottom: 1px solid rgba(255,255,255,0.08);
  color: #475569; font-weight: 600;
  font-size: 10px; text-transform: uppercase; letter-spacing: 0.5px;
}
.ds-tbl td { padding: 7px 10px; border-bottom: 1px solid rgba(255,255,255,0.05); }
.ds-tbl tr { cursor: pointer; transition: background 0.12s; }
.ds-tbl tbody tr:hover td { background: rgba(79,110,247,0.08); }
.row-sel td { background: rgba(79,110,247,0.12) !important; }
.td-num { color: #475569; }
.td-name { max-width: 160px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-weight: 500; color: #f1f5f9; }
.td-rev { color: #22c55e; font-weight: 600; }
.rating-badge {
  display: inline-block; padding: 2px 8px; border-radius: 10px;
  font-size: 11px; font-weight: 600; color: #1e293b;
}
.cluster-tag {
  display: inline-block; padding: 2px 8px; border-radius: 10px;
  background: rgba(79,110,247,0.18); color: #818cf8;
  font-size: 10px;
}
.tbl-pager { display: flex; justify-content: center; align-items: center; gap: 12px; margin-top: 10px; }
.tbl-pager button {
  padding: 4px 14px; border-radius: 6px;
  border: 1px solid rgba(255,255,255,0.1);
  background: rgba(255,255,255,0.05);
  color: #94a3b8; font-size: 12px; cursor: pointer;
  transition: all 0.15s;
}
.tbl-pager button:hover:not(:disabled) { border-color: #4f6ef7; color: #4f6ef7; }
.tbl-pager button:disabled { opacity: 0.3; cursor: default; }
.tbl-pager span { font-size: 12px; color: #64748b; }

/* ─── 详情侧板 ─── */
.ds-side {
  position: fixed; right: 0; top: 0; bottom: 0; width: 260px;
  background: rgba(15,23,42,0.97);
  border-left: 1px solid rgba(255,255,255,0.1);
  box-shadow: -8px 0 32px rgba(0,0,0,0.4);
  transform: translateX(100%);
  transition: transform 0.25s cubic-bezier(0.4,0,0.2,1);
  z-index: 80; padding: 24px 20px; overflow-y: auto;
  backdrop-filter: blur(16px);
}
.ds-side.show { transform: translateX(0); }
.side-hd {
  font-size: 14px; font-weight: 700; color: #f1f5f9;
  display: flex; justify-content: space-between; align-items: center;
  margin-bottom: 16px; padding-bottom: 12px;
  border-bottom: 1px solid rgba(255,255,255,0.08);
}
.side-hd button { border: none; background: none; color: #64748b; font-size: 18px; cursor: pointer; line-height: 1; }
.side-hd button:hover { color: #f1f5f9; }
.side-row {
  display: flex; justify-content: space-between; align-items: center;
  padding: 10px 0; border-bottom: 1px solid rgba(255,255,255,0.05);
  font-size: 13px; color: #94a3b8;
}
.side-row b { color: #f1f5f9; font-weight: 600; }

/* ─── 响应式 ─── */
@media (max-width: 1400px) {
  .ds-body { grid-template-columns: 240px 1fr 240px; }
}
@media (max-width: 1100px) {
  .ds-body { grid-template-columns: 1fr; }
  .ds-center { min-height: 400px; }
}
</style>
