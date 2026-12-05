<template>
  <div ref="chartEl" class="w-full" :style="{ height: height }"></div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import * as echarts from 'echarts'

const props = defineProps({
  option: {
    type: Object,
    required: true
  },
  height: {
    type: String,
    default: '220px'
  }
})

const chartEl = ref(null)
let instance = null
let resizeObserver = null

function renderChart() {
  if (!chartEl.value) return
  if (!instance) {
    instance = echarts.init(chartEl.value)
  }
  instance.setOption(props.option, true)
}

onMounted(() => {
  renderChart()
  if (chartEl.value && typeof ResizeObserver !== 'undefined') {
    resizeObserver = new ResizeObserver(() => {
      instance?.resize()
    })
    resizeObserver.observe(chartEl.value)
  }
})

watch(
  () => props.option,
  () => {
    renderChart()
  },
  { deep: true }
)

onBeforeUnmount(() => {
  resizeObserver?.disconnect()
  instance?.dispose()
})
</script>
