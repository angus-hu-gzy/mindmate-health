<template>
  <section class="space-y-4">
    <!-- 未登录引导 -->
    <div
      v-if="!isLoggedIn"
      class="rounded-2xl bg-white p-5 shadow-sm border border-slate-100 space-y-3"
    >
      <h2 class="text-base font-semibold">成长与趋势报告</h2>
      <p class="text-sm text-slate-600">
        登录后可查看近 7 / 14 / 30 天的睡眠与压力趋势、主观精力心情曲线，以及不同活动与情绪之间的关联分析。
      </p>
      <RouterLink
        to="/"
        class="inline-block rounded-xl bg-brand-600 text-white px-4 py-2 text-sm font-medium"
      >
        返回首页登录 / 一键体验
      </RouterLink>
    </div>

    <template v-else>
      <!-- 1. 头部与时间窗口切换 -->
      <div class="rounded-2xl bg-white p-4 shadow-sm border border-slate-100 space-y-2.5">
        <div class="flex items-center justify-between gap-2">
          <div class="flex items-center gap-2">
            <h2 class="text-base font-semibold">身心成长报告</h2>
            <span
              v-if="report?.is_demo_data"
              class="px-2 py-0.5 rounded-full text-[11px] font-semibold bg-amber-100 text-amber-800"
            >
              演示数据
            </span>
          </div>
          <div class="flex items-center gap-1 bg-slate-100 p-0.5 rounded-xl">
            <button
              v-for="d in [7, 14, 30]"
              :key="d"
              @click="selectDays(d)"
              class="px-2.5 py-1 rounded-lg text-xs font-medium transition"
              :class="days === d ? 'bg-white text-brand-700 shadow-sm' : 'text-slate-600'"
            >
              近{{ d }}天
            </button>
          </div>
        </div>

        <p v-if="report?.data_notice" class="text-xs text-slate-600 leading-relaxed">
          {{ report.data_notice }}
        </p>
        <p v-if="errorMsg" class="text-xs text-rose-700 bg-rose-50 rounded-xl px-3 py-2">
          {{ errorMsg }}
        </p>
      </div>

      <!-- 2. 核心指标四宫格 -->
      <div v-if="report" class="grid grid-cols-2 gap-3">
        <div class="rounded-2xl bg-white p-3.5 shadow-sm border border-slate-100">
          <div class="text-xs text-slate-500">平均睡眠</div>
          <div class="mt-1 text-lg font-semibold text-slate-900">
            {{ report.summary.avg_sleep_hours != null ? `${report.summary.avg_sleep_hours} 小时` : '暂无' }}
          </div>
          <div class="text-[11px] text-slate-500 mt-0.5">
            静息心率：{{ report.summary.avg_resting_hr != null ? `${report.summary.avg_resting_hr} bpm` : '暂无' }}
          </div>
        </div>

        <div class="rounded-2xl bg-white p-3.5 shadow-sm border border-slate-100">
          <div class="text-xs text-slate-500">平均压力 / 步数</div>
          <div class="mt-1 text-lg font-semibold text-slate-900">
            {{ report.summary.avg_stress != null ? report.summary.avg_stress : '暂无' }}
          </div>
          <div class="text-[11px] text-slate-500 mt-0.5">
            日均步数：{{ report.summary.avg_steps != null ? `${report.summary.avg_steps} 步` : '暂无' }}
          </div>
        </div>

        <div class="rounded-2xl bg-white p-3.5 shadow-sm border border-slate-100">
          <div class="text-xs text-slate-500">主观心情 / 精力</div>
          <div class="mt-1 text-lg font-semibold text-slate-900">
            {{ report.summary.avg_mood != null ? `${report.summary.avg_mood} / 5` : '暂无' }}
          </div>
          <div class="text-[11px] text-slate-500 mt-0.5">
            精力均值：{{ report.summary.avg_energy != null ? `${report.summary.avg_energy} / 5` : '暂无' }}（{{ report.summary.checkin_count }} 次打卡）
          </div>
        </div>

        <div class="rounded-2xl bg-white p-3.5 shadow-sm border border-slate-100">
          <div class="text-xs text-slate-500">活动与兴趣投入</div>
          <div class="mt-1 text-lg font-semibold text-slate-900">
            {{ report.summary.total_activity_minutes }} 分钟
          </div>
          <div class="text-[11px] text-slate-500 mt-0.5">
            {{ report.summary.activity_count }} 次活动 · {{ report.summary.interest_try_count }} 次兴趣体验
          </div>
        </div>
      </div>

      <!-- 3. ECharts 睡眠与压力周趋势 -->
      <div v-if="report" class="rounded-2xl bg-white p-4 shadow-sm border border-slate-100 space-y-2">
        <div class="flex items-center justify-between">
          <h3 class="text-sm font-semibold text-slate-900">睡眠时长与压力趋势</h3>
          <span class="text-[11px] text-slate-400">{{ report.start_date }} ~ {{ report.end_date }}</span>
        </div>
        <EChartBox :option="sleepStressOption" height="230px" />
      </div>

      <!-- 4. ECharts 主观心情与精力曲线 -->
      <div v-if="report" class="rounded-2xl bg-white p-4 shadow-sm border border-slate-100 space-y-2">
        <div class="flex items-center justify-between">
          <h3 class="text-sm font-semibold text-slate-900">主观心情与精力波动</h3>
          <span class="text-[11px] text-slate-400">1～5 分主观校准</span>
        </div>
        <EChartBox :option="moodEnergyOption" height="210px" />
      </div>

      <!-- 5. 活动与情绪关联分析 -->
      <div v-if="report" class="rounded-2xl bg-white p-4 shadow-sm border border-slate-100 space-y-3">
        <div class="flex items-center justify-between">
          <h3 class="text-sm font-semibold text-slate-900">活动关联分析</h3>
          <span class="text-[11px] text-slate-400">对比同日心情与整体均值</span>
        </div>

        <div
          v-if="!report.activity_correlations.length"
          class="rounded-xl bg-slate-50 p-3 text-xs text-slate-500"
        >
          近 {{ days }} 天暂无活动记录，前往「今日状态」添加运动或学习记录后将自动分析关联。
        </div>

        <template v-else>
          <EChartBox :option="activityCorrelationOption" height="200px" />
          <div class="space-y-2">
            <div
              v-for="item in report.activity_correlations"
              :key="item.activity_type"
              class="rounded-xl bg-slate-50 p-3 border border-slate-100 space-y-1"
            >
              <div class="flex items-center justify-between text-xs">
                <span class="font-semibold text-slate-900">
                  {{ activityLabel(item.activity_type) }} · {{ item.count }} 次（{{ item.total_minutes }} 分钟）
                </span>
                <span
                  v-if="item.mood_delta != null"
                  class="px-2 py-0.5 rounded-full font-medium"
                  :class="
                    item.mood_delta >= 0
                      ? 'bg-emerald-100 text-emerald-800'
                      : 'bg-rose-100 text-rose-800'
                  "
                >
                  心情 {{ item.mood_delta >= 0 ? '+' : '' }}{{ item.mood_delta }}
                </span>
              </div>
              <p class="text-xs text-slate-600 leading-relaxed">{{ item.insight }}</p>
            </div>
          </div>
        </template>
      </div>

      <!-- 6. 关键观察与兴趣排行 -->
      <div v-if="report" class="rounded-2xl bg-white p-4 shadow-sm border border-slate-100 space-y-3">
        <h3 class="text-sm font-semibold text-slate-900">阶段小结</h3>
        <ul class="space-y-1.5 text-xs text-slate-700 list-disc pl-4">
          <li v-for="(finding, idx) in report.key_findings" :key="idx">
            {{ finding }}
          </li>
        </ul>

        <div v-if="report.interest_highlights.length" class="pt-2 border-t border-slate-100 space-y-2">
          <div class="text-xs font-semibold text-slate-800">兴趣亲和度 Top 排行</div>
          <div
            v-for="interest in report.interest_highlights"
            :key="interest.id"
            class="flex items-center justify-between text-xs bg-slate-50 rounded-xl px-3 py-2"
          >
            <div>
              <span class="font-medium text-slate-900">{{ interest.name }}</span>
              <span class="text-slate-400 ml-2">体验 {{ interest.try_count }} 次</span>
            </div>
            <span class="font-semibold text-brand-700">
              {{ Math.round(interest.affinity_score * 100) }}%
            </span>
          </div>
        </div>
      </div>
    </template>
  </section>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import EChartBox from '../components/EChartBox.vue'
import { apiRequest, getAuthToken } from '../api/client'

const ACTIVITY_LABELS = {
  running: '跑步',
  walking: '散步',
  cycling: '骑行',
  study: '专注学习',
  meditation: '冥想放松',
  social: '社交互动',
  reading: '阅读',
  workout: '力量训练',
  creative: '创作'
}

const isLoggedIn = computed(() => Boolean(getAuthToken()))
const days = ref(7)
const report = ref(null)
const errorMsg = ref('')

function activityLabel(type) {
  return ACTIVITY_LABELS[type] || type
}

async function loadReport() {
  if (!isLoggedIn.value) return
  errorMsg.value = ''
  try {
    report.value = await apiRequest(`/reports/weekly?days=${days.value}`)
  } catch (err) {
    errorMsg.value = err.message
  }
}

function selectDays(d) {
  days.value = d
  loadReport()
}

const sleepStressOption = computed(() => {
  const series = report.value?.daily_series || []
  const labels = series.map((p) => p.date.slice(5))
  return {
    tooltip: { trigger: 'axis' },
    legend: { data: ['睡眠(小时)', '平均压力'], bottom: 0, textStyle: { fontSize: 11 } },
    grid: { top: 32, left: 40, right: 40, bottom: 44 },
    xAxis: { type: 'category', data: labels, axisLabel: { fontSize: 10 } },
    yAxis: [
      { type: 'value', name: '小时', min: 0, max: 12, axisLabel: { fontSize: 10 } },
      { type: 'value', name: '压力', min: 0, max: 100, axisLabel: { fontSize: 10 } }
    ],
    series: [
      {
        name: '睡眠(小时)',
        type: 'bar',
        yAxisIndex: 0,
        barMaxWidth: 18,
        itemStyle: { color: '#0284c7', borderRadius: [6, 6, 0, 0] },
        data: series.map((p) => p.sleep_hours)
      },
      {
        name: '平均压力',
        type: 'line',
        yAxisIndex: 1,
        smooth: true,
        connectNulls: true,
        itemStyle: { color: '#f59e0b' },
        data: series.map((p) => p.stress_avg)
      }
    ]
  }
})

const moodEnergyOption = computed(() => {
  const series = report.value?.daily_series || []
  const labels = series.map((p) => p.date.slice(5))
  return {
    tooltip: { trigger: 'axis' },
    legend: { data: ['心情', '精力'], bottom: 0, textStyle: { fontSize: 11 } },
    grid: { top: 24, left: 36, right: 16, bottom: 44 },
    xAxis: { type: 'category', data: labels, axisLabel: { fontSize: 10 } },
    yAxis: { type: 'value', min: 1, max: 5, interval: 1, axisLabel: { fontSize: 10 } },
    series: [
      {
        name: '心情',
        type: 'line',
        smooth: true,
        connectNulls: true,
        itemStyle: { color: '#10b981' },
        data: series.map((p) => p.mood_valence)
      },
      {
        name: '精力',
        type: 'line',
        smooth: true,
        connectNulls: true,
        itemStyle: { color: '#6366f1' },
        data: series.map((p) => p.energy_level)
      }
    ]
  }
})

const activityCorrelationOption = computed(() => {
  const corrs = report.value?.activity_correlations || []
  return {
    tooltip: { trigger: 'axis' },
    grid: { top: 16, left: 48, right: 20, bottom: 26 },
    xAxis: { type: 'value', name: '分钟', axisLabel: { fontSize: 10 } },
    yAxis: {
      type: 'category',
      data: corrs.map((c) => activityLabel(c.activity_type)),
      axisLabel: { fontSize: 11 }
    },
    series: [
      {
        name: '累计时长',
        type: 'bar',
        barMaxWidth: 18,
        itemStyle: { color: '#0ea5e9', borderRadius: [0, 6, 6, 0] },
        data: corrs.map((c) => c.total_minutes)
      }
    ]
  }
})

onMounted(loadReport)
</script>
