<template>
  <div ref="chartDom" :style="{ width: '100%', height: height + 'px' }"></div>
</template>

<script setup>
import { ref, onMounted, watch, onBeforeUnmount } from 'vue'
import * as echarts from 'echarts'

const props = defineProps({
  option: { type: Object, required: true },
  height: { type: Number, default: 320 },
})

const chartDom = ref(null)
let chart = null

function renderChart() {
  if (!chartDom.value || !props.option) return
  if (!chart) chart = echarts.init(chartDom.value)
  chart.setOption(props.option, true)
}

onMounted(() => renderChart())
watch(() => props.option, () => renderChart(), { deep: true })

// Handle resize
const onResize = () => chart && chart.resize()
window.addEventListener('resize', onResize)
onBeforeUnmount(() => {
  window.removeEventListener('resize', onResize)
  chart && chart.dispose()
})
</script>
