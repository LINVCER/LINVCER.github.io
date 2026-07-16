<template>
  <div class="mon-root">
    <!-- ===== 页面标题 + 实时时钟 ===== -->
    <div class="page-header" style="margin-bottom:16px;">
      <div>
        <h2 class="page-title">监控中心</h2>
        <p class="page-subtitle">实时作业状态 · 模型健康度 · 自动刷新</p>
      </div>
      <div style="display:flex;align-items:center;gap:16px;">
        <div style="text-align:right;">
          <div class="mon-clock">{{ now }}</div>
          <div class="mon-status"><span class="dot green"></span> 系统正常 &nbsp;·&nbsp; {{ countdown }}s 后刷新</div>
        </div>
        <button class="btn btn-primary" @click="trigger('etl')" :disabled="running">运行 ETL</button>
        <button class="btn" @click="trigger('train')" :disabled="running">运行训练</button>
      </div>
    </div>

    <!-- ===== KPI 大数字行 ===== -->
    <div class="mon-kpis">
      <div class="mk">
        <div class="mk-val" style="color:#4f6ef7;">{{ (summary.total_orders||0).toLocaleString() }}</div>
        <div class="mk-lab">总订单</div>
      </div>
      <div class="mk">
        <div class="mk-val" style="color:#22c55e;">₹{{ Math.round(summary.total_revenue||0).toLocaleString() }}</div>
        <div class="mk-lab">总营收</div>
      </div>
      <div class="mk">
        <div class="mk-val" style="color:#f59e0b;">₹{{ Math.round(summary.avg_order_value||0) }}</div>
        <div class="mk-lab">客单价</div>
      </div>
      <div class="mk">
        <div class="mk-val">{{ (summary.avg_rating||0).toFixed(1) }} / 5</div>
        <div class="mk-lab">均评分</div>
      </div>
      <div class="mk">
        <div class="mk-val" style="color:#06b6d4;">{{ ((summary.delivery_rate||0)*100).toFixed(1) }}%</div>
        <div class="mk-lab">配送成功率</div>
      </div>
      <div class="mk">
        <div class="mk-val" :style="{color: (summary.sla_rate||0)>=0.8?'#22c55e':'#f59e0b'}">
          {{ summary.sla_rate!=null?((summary.sla_rate||0)*100).toFixed(1)+'%':'--' }}
        </div>
        <div class="mk-lab">SLA 达标率</div>
      </div>
    </div>

    <!-- ===== 三列核心图表 ===== -->
    <div class="mon-grid3">
      <div class="panel">
        <div class="panel-hd">月度营收趋势</div>
        <div ref="cTrend" style="height:280px;"></div>
      </div>
      <div class="panel">
        <div class="panel-hd">作业运行记录</div>
        <div style="max-height:280px;overflow-y:auto;">
          <table class="dt">
            <thead><tr><th>#</th><th>类型</th><th>状态</th><th>开始</th></tr></thead>
            <tbody>
              <tr v-for="j in jobs" :key="j.id">
                <td>{{ j.id }}</td><td>{{ j.job_type }}</td>
                <td><span class="badge" :class="'s-'+ (j.status||'').toLowerCase()">{{ j.status }}</span></td>
                <td style="font-size:11px;">{{ fmt(j.started_at) }}</td>
              </tr>
              <tr v-if="!jobs.length"><td colspan="4" style="text-align:center;color:#94a3b8;padding:20px;">暂无记录</td></tr>
            </tbody>
          </table>
        </div>
      </div>
      <div class="panel">
        <div class="panel-hd">模型健康度</div>
        <div class="mh-list">
          <div v-for="m in modelHealth" :key="m.name" class="mh-row" :class="m.grade">
            <div>
              <div class="mh-l1">{{ m.name }} · {{ m.label }}</div>
              <div class="mh-l2">{{ m.metricLabel }}: {{ m.fmt }}</div>
            </div>
            <span class="mh-tag" :class="m.grade">{{ m.tag }}</span>
          </div>
        </div>
      </div>
    </div>

    <!-- ===== 底部：操作按钮 ===== -->
    <!-- 按钮已移至页面标题行 -->
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import * as echarts from 'echarts'
import { api } from '../api.js'

const now = ref(''), countdown = ref(30), running = ref(false)
const summary = ref({}), monthly = ref([]), jobs = ref([]), metrics = ref([])
const cTrend = ref(null)
let C = [], timers = []

function ec(el) { if (!el) return; const c = echarts.init(el); C.push(c); return c }
function fmt(t) { if (!t) return '-'; return new Date(t).toLocaleString('zh-CN', {month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit'}) }
function gM(n) { const m = metrics.value.find(x=>x.model_name===n); return m ? Number(m.metric_value) : null }

const modelHealth = computed(() => [
  {name:'A',label:'月度预测',metricLabel:'R²',val:gM('model_forecast_r2'),th:0.3,th2:0.5},
  {name:'B',label:'客户流失',metricLabel:'AUC',val:gM('model_churn_auc'),th:0.75,th2:0.9},
  {name:'C',label:'配送时间',metricLabel:'MAE',val:gM('model_delivery_mae'),th:null,th2:null},
  {name:'E',label:'复购周期',metricLabel:'Accuracy',val:gM('model_repurchase_acc'),th:0.4,th2:0.6},
  {name:'F',label:'营收等级',metricLabel:'Accuracy',val:gM('model_restaurant_tier_acc'),th:0.5,th2:0.8},
  {name:'G',label:'高价值客户',metricLabel:'AUC',val:gM('model_vip_auc'),th:0.75,th2:0.9},
].map(m => {
  if (m.val == null) { return {...m, grade:'na', tag:'待训练', fmt:'N/A'} }
  if (m.name==='C') return {...m, grade:'ok', tag:'已训练', fmt: m.val.toFixed(1) + 'min'}
  if (m.name==='E') return {...m, grade:'ok', tag:'已训练', fmt: (m.val*100).toFixed(1) + '%'}
  if (m.val >= (m.th2||0.9)) return {...m, grade:'excellent', tag:'优秀', fmt: m.val.toFixed(4)}
  if (m.val >= (m.th||0.5)) return {...m, grade:'good', tag:'良好', fmt: m.val.toFixed(4)}
  return {...m, grade:'poor', tag:'待优化', fmt: m.val.toFixed(4)}
}))

async function load() {
  try {
    const [s, m, j, mt] = await Promise.all([api.summary(), api.monthlyStats(), api.jobs(), api.metrics()])
    summary.value = s?.data||{}; monthly.value = m?.data||[]; jobs.value = (j?.data||[]).slice(0, 10); metrics.value = mt?.data||[]
  } catch(e) {}
  C.forEach(c=>c?.dispose()); C=[]
  if (monthly.value.length) {
    ec(cTrend.value).setOption({
      tooltip:{trigger:'axis'}, grid:{left:60,right:20,bottom:30,top:10},
      xAxis:{type:'category',data:monthly.value.map(r=>r.month?.slice(0,7))},
      yAxis:{type:'value',name:'营收 ₹'},
      series:[{type:'bar',data:monthly.value.map(r=>r.total_revenue),itemStyle:{color:'#4f6ef7',borderRadius:[4,4,0,0]}}],
    }, true)
  }
  countdown.value = 30
}

async function trigger(type) {
  running.value = true
  try { if (type==='etl') await api.startEtl(); else await api.startTrain() } catch(e) {}
  setTimeout(() => { running.value = false; load() }, 5000)
}

onMounted(async () => {
  now.value = new Date().toLocaleString('zh-CN',{month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit'})
  timers.push(setInterval(()=>{now.value=new Date().toLocaleString('zh-CN',{month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit'})},1000))
  await load()
  timers.push(setInterval(()=>{countdown.value--;if(countdown.value<=0)load()},1000))
  // Responsive chart resize
  const onResize = () => { C.forEach(c => { try { c?.resize() } catch(_){} }) }
  window.addEventListener('resize', onResize)
  timers.push(() => window.removeEventListener('resize', onResize))
})
onBeforeUnmount(() => { timers.forEach(fn => { try { fn() } catch(_){} }); C.forEach(c=>c?.dispose()); C=[] })
</script>

<style scoped>
.mon-root { padding:24px 32px; font-family:-apple-system,BlinkMacSystemFont,sans-serif; color:#1e293b; }
@media (max-width:900px) { .mon-root { padding:16px; } }

.mon-top { display:flex; align-items:center; gap:24px; margin-bottom:24px; padding-bottom:12px; border-bottom:1px solid #e2e8f0; }
.mon-title { font-size:20px; font-weight:700; }
.mon-clock { font-size:24px; font-weight:700; font-variant-numeric:tabular-nums; color:#4f6ef7; margin-left:auto; }
.mon-status { font-size:13px; color:#22c55e; display:flex; align-items:center; gap:6px; }
.dot { width:8px; height:8px; border-radius:50%; display:inline-block; }
.dot.green { background:#22c55e; }
.mon-refresh { font-size:12px; color:#94a3b8; }

/* ── KPI Cards with gradient accent border ── */
.mon-kpis { display:grid; grid-template-columns:repeat(6,1fr); gap:16px; margin-bottom:20px; }
@media (max-width:1100px) { .mon-kpis { grid-template-columns:repeat(3,1fr); } }
@media (max-width:600px) { .mon-kpis { grid-template-columns:repeat(2,1fr); } }
.mk {
  background:#fff; border:1px solid #e2e8f0; border-radius:14px; padding:22px 18px 18px;
  text-align:center; position:relative; overflow:hidden;
  transition: all 0.25s ease;
  box-shadow: 0 1px 3px rgba(0,0,0,0.03);
}
.mk::before {
  content:''; position:absolute; top:0; left:0; right:0; height:4px;
  background:linear-gradient(90deg, #4f6ef7 0%, #a78bfa 50%, #06b6d4 100%);
  border-radius:14px 14px 0 0; opacity:0.15;
}
.mk:hover {
  transform:translateY(-2px);
  box-shadow:0 6px 24px rgba(79,110,247,0.1);
  border-color:#c7d2fe;
}
.mk:nth-child(1)::before { background:linear-gradient(90deg,#4f6ef7,#818cf8); opacity:0.25; }
.mk:nth-child(2)::before { background:linear-gradient(90deg,#22c55e,#34d399); opacity:0.25; }
.mk:nth-child(3)::before { background:linear-gradient(90deg,#f59e0b,#fbbf24); opacity:0.25; }
.mk:nth-child(4)::before { background:linear-gradient(90deg,#a78bfa,#c4b5fd); opacity:0.25; }
.mk:nth-child(5)::before { background:linear-gradient(90deg,#06b6d4,#22d3ee); opacity:0.25; }
.mk:nth-child(6)::before { background:linear-gradient(90deg,#f43f5e,#fb7185); opacity:0.2; }
.mk-val { font-size:28px; font-weight:700; letter-spacing:-1px; position:relative; z-index:1; }
.mk-lab { font-size:11px; color:#94a3b8; margin-top:4px; text-transform:uppercase; letter-spacing:0.5px; position:relative; z-index:1; }

/* ── 三列面板网格 ── */
.mon-grid3 { display:grid; grid-template-columns:1fr 1fr 1fr; gap:16px; margin-bottom:20px; }
@media (max-width:1400px) { .mon-grid3 { grid-template-columns:1fr 1fr; } }
@media (max-width:900px)  { .mon-grid3 { grid-template-columns:1fr; } }

/* ── Chart panels with decorative left-border accent ── */
.panel {
  background:#fff; border:1px solid #e2e8f0; border-radius:14px; padding:18px 20px;
  position:relative; overflow:hidden;
  transition:all 0.25s ease;
  box-shadow:0 1px 3px rgba(0,0,0,0.03);
}
.panel::after {
  content:''; position:absolute; top:16px; left:0; bottom:16px; width:3px;
  border-radius:0 3px 3px 0; background:#e2e8f0;
  transition:all 0.3s ease;
}
.panel:hover {
  box-shadow:0 6px 24px rgba(79,110,247,0.08);
  border-color:#c7d2fe;
}
.panel:hover::after { background:#4f6ef7; }
/* Each panel gets a unique accent color on hover */
.mon-grid3 > div:nth-child(1):hover::after { background:#4f6ef7; }
.mon-grid3 > div:nth-child(2):hover::after { background:#f59e0b; }
.mon-grid3 > div:nth-child(3):hover::after { background:#22c55e; }

.panel-hd {
  font-size:14px; font-weight:600; margin-bottom:14px; padding-left:10px;
  border-left:3px solid transparent; transition:border-color 0.3s;
}
.panel:hover .panel-hd { border-left-color:#4f6ef7; }

/* ── Model health rows with round corner accents ── */
.mh-list { display:flex; flex-direction:column; gap:6px; }
.mh-row {
  display:flex; justify-content:space-between; align-items:center;
  padding:10px 12px; border-radius:10px;
  border:1px solid transparent;
  transition:all 0.2s ease;
  position:relative; overflow:hidden;
}
.mh-row::before {
  content:''; position:absolute; left:0; top:0; bottom:0; width:3px;
  border-radius:10px 0 0 10px;
}
.mh-row:hover { border-color:#e2e8f0; transform:translateX(2px); }
.mh-row.excellent { background:#f0fdf4; } .mh-row.excellent::before { background:#22c55e; }
.mh-row.good     { background:#fff;      } .mh-row.good::before     { background:#4f6ef7; opacity:0.3; }
.mh-row.poor     { background:#fef2f2; } .mh-row.poor::before      { background:#ef4444; }
.mh-row.ok       { background:#eff6ff; } .mh-row.ok::before        { background:#3b82f6; }
.mh-row.na       { background:#f8fafc; } .mh-row.na::before        { background:#e2e8f0; }
.mh-l1 { font-size:12px; font-weight:600; }
.mh-l2 { font-size:10px; color:#94a3b8; }
.mh-tag { font-size:10px; font-weight:700; padding:3px 10px; border-radius:10px; }
.excellent .mh-tag { color:#16a34a; background:#dcfce7; }
.good .mh-tag     { color:#a16207; background:#fef9c3; }
.poor .mh-tag     { color:#dc2626; background:#fee2e2; }
.ok .mh-tag       { color:#2563eb; background:#dbeafe; }
.na .mh-tag       { color:#94a3b8; background:#f1f5f9; }

/* ── Table ── */
.dt { width:100%; border-collapse:collapse; font-size:12px; }
.dt th,.dt td { padding:8px 10px; text-align:left; border-bottom:1px solid #f1f5f9; }
.dt th { font-size:10px; color:#94a3b8; text-transform:uppercase; background:#fafbfc; position:sticky; top:0; }
.dt tr { transition:background 0.15s; }
.dt tr:hover td { background:#f8fafc; }
.badge { padding:3px 8px; border-radius:8px; font-size:10px; font-weight:600; letter-spacing:0.3px; }
.s-running { background:#dbeafe; color:#2563eb; }
.s-success { background:#dcfce7; color:#16a34a; }
.s-failed  { background:#fee2e2; color:#dc2626; }

.mon-actions { display:flex; gap:12px; }
.act-btn { padding:8px 20px; border-radius:8px; font-size:14px; font-weight:500; border:1px solid #e2e8f0; background:#fff; cursor:pointer; transition:0.2s; }
.act-btn:hover:not(:disabled) { border-color:#4f6ef7; color:#4f6ef7; }
.act-btn.primary { background:#4f6ef7; color:#fff; border-color:#4f6ef7; }
.act-btn:disabled { opacity:0.5; cursor:not-allowed; }
</style>
