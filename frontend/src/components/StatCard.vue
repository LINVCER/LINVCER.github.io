<template>
  <div class="stat-card">
    <span class="label">{{ label }}</span>
    <span class="value">{{ displayValue }}{{ sub ? ' ' + sub : '' }}</span>
    <span v-if="subtitle" class="sub">{{ subtitle }}</span>
  </div>
</template>

<script setup>
import { ref, watch, onMounted } from 'vue'

const props = defineProps({
  label: { type: String, required: true },
  value: { type: [Number, String], default: 0 },
  sub: { type: String, default: '' },
  subtitle: { type: String, default: '' },
  decimals: { type: Number, default: 0 },
  animate: { type: Boolean, default: true },
})

const displayValue = ref('0')

function format(num) {
  const n = Number(num)
  if (isNaN(n)) return String(num)
  if (props.decimals > 0) {
    return n.toLocaleString('en-US', {
      minimumFractionDigits: props.decimals,
      maximumFractionDigits: props.decimals,
    })
  }
  return n.toLocaleString('en-US')
}

function startAnimate(from, to, duration = 800) {
  const start = performance.now()
  function tick(now) {
    const elapsed = now - start
    const progress = Math.min(elapsed / duration, 1)
    const eased = 1 - Math.pow(1 - progress, 3)
    displayValue.value = format(from + (to - from) * eased)
    if (progress < 1) requestAnimationFrame(tick)
  }
  requestAnimationFrame(tick)
}

watch(() => props.value, (newVal) => {
  const num = Number(newVal)
  if (isNaN(num)) { displayValue.value = String(newVal); return }
  const prev = parseFloat(String(displayValue.value).replace(/,/g, '')) || 0
  if (props.animate) startAnimate(prev, num)
  else displayValue.value = format(num)
})

onMounted(() => {
  const num = Number(props.value)
  if (!isNaN(num) && props.animate) startAnimate(0, num)
  else displayValue.value = format(props.value)
})
</script>
