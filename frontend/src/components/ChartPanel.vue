<template>
  <div class="chart-panel">
    <div v-if="title" class="panel-title">{{ title }}</div>
    <div ref="chartEl" :class="['chart-container', { tall }]" :style="{ height: customHeight || undefined }"></div>
  </div>
</template>

<script setup>
import { ref, watch, onMounted, onBeforeUnmount, nextTick } from 'vue'
import * as echarts from 'echarts'

const props = defineProps({
  title: { type: String, default: '' },
  option: { type: Object, required: true },
  tall: { type: Boolean, default: false },
  customHeight: { type: String, default: '' },
})

const chartEl = ref(null)
let chart = null
let resizeObserver = null

function initChart() {
  if (!chartEl.value) return
  if (chart) chart.dispose()
  chart = echarts.init(chartEl.value)
  chart.setOption(props.option, true)
  resizeObserver = new ResizeObserver(() => chart?.resize())
  resizeObserver.observe(chartEl.value)
}

watch(() => props.option, (opt) => {
  if (chart) chart.setOption(opt, true)
}, { deep: true })

onMounted(() => nextTick(initChart))

onBeforeUnmount(() => {
  resizeObserver?.disconnect()
  chart?.dispose()
})
</script>
