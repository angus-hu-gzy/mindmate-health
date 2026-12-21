<template>
  <section class="space-y-5">
    <!-- 未登录引导 -->
    <div
      v-if="!isLoggedIn"
      class="rounded-3xl bg-surface p-6 shadow-soft border border-line space-y-4"
    >
      <div class="space-y-1.5">
        <p class="text-xs font-medium text-brand-600">成长报告</p>
        <h2 class="text-xl font-semibold tracking-tight text-ink">看见身心趋势与活动关联</h2>
        <p class="text-sm text-ink-muted leading-relaxed">
          登录后可查看近 7 / 14 / 30 天的睡眠与压力趋势、主观心情曲线，以及不同活动对状态的影响线索。
        </p>
      </div>
      <RouterLink
        to="/"
        class="inline-flex items-center justify-center rounded-2xl bg-brand-600 text-white px-5 py-2.5 text-sm font-medium hover:bg-brand-700 transition"
      >
        返回首页登录 / 一键体验
      </RouterLink>
    </div>

    <template v-else>
      <!-- 1. 头部与时间窗口切换 -->
      <div class="rounded-3xl bg-surface p-5 shadow-soft border border-line space-y-3">
        <div class="flex items-center justify-between gap-2">
          <div class="flex items-center gap-2">
            <h2 class="text-xl font-semibold tracking-tight text-ink">成长报告</h2>
            <span
              v-if="report?.is_demo_data"
              class="px-2.5 py-0.5 rounded-full text-[11px] font-medium bg-warm-100 text-warm-700"
            >
              演示数据
            </span>
          </div>
          <div class="flex items-center gap-1 bg-canvas p-1 rounded-full border border-line/80">
            <button
              v-for="d in [7, 14, 30]"
              :key="d"
              @click="selectDays(d)"
              class="px-3 py-1 rounded-full text-xs font-medium transition"
              :class="days === d ? 'bg-surface text-brand-700 shadow-soft' : 'text-ink-muted hover:text-ink'"
            >
              {{ d }}天
            </button>
          </div>
        </div>

        <div class="flex items-center gap-1.5 bg-canvas p-1 rounded-full border border-line/80 w-fit">
          <button
            @click="setPreferDemo(true)"
            class="px-3 py-1 rounded-full text-[11px] font-medium transition"
            :class="preferDemo ? 'bg-warm-100 text-warm-700 shadow-soft' : 'text-ink-muted hover:text-ink'"
          >
            演示剧本趋势
          </button>
          <button
            @click="setPreferDemo(false)"
            class="px-3 py-1 rounded-full text-[11px] font-medium transition"
            :class="!preferDemo ? 'bg-surface text-brand-700 shadow-soft' : 'text-ink-muted hover:text-ink'"
          >
            仅看真实记录
          </button>
        </div>

        <p v-if="report?.data_notice" class="text-xs text-ink-muted leading-relaxed">
          {{ report.data_notice }}
        </p>
        <p v-if="errorMsg" class="text-xs text-rose-700 bg-rose-50 rounded-2xl px-3 py-2">
          {{ errorMsg }}
        </p>
      </div>

      <!-- 2. 核心指标四宫格 -->
      <div v-if="report" class="grid grid-cols-2 gap-3">
        <div class="rounded-2xl bg-surface p-4 shadow-soft border border-line">
          <div class="text-xs text-ink-muted">平均睡眠</div>
          <div class="mt-1.5 text-xl font-semibold text-ink tabular-nums">
            {{ report.summary.avg_sleep_hours != null ? `${report.summary.avg_sleep_hours}h` : '—' }}
          </div>
          <div class="text-[11px] text-ink-subtle mt-1 tabular-nums">
            静息心率 {{ report.summary.avg_resting_hr != null ? `${report.summary.avg_resting_hr} bpm` : '—' }}
          </div>
        </div>

        <div class="rounded-2xl bg-surface p-4 shadow-soft border border-line">
          <div class="text-xs text-ink-muted">平均压力</div>
          <div class="mt-1.5 text-xl font-semibold text-ink tabular-nums">
            {{ report.summary.avg_stress != null ? report.summary.avg_stress : '—' }}
          </div>
          <div class="text-[11px] text-ink-subtle mt-1 tabular-nums">
            日均步数 {{ report.summary.avg_steps != null ? Number(report.summary.avg_steps).toLocaleString('zh-CN') : '—' }}
          </div>
        </div>

        <div class="rounded-2xl bg-surface p-4 shadow-soft border border-line">
          <div class="text-xs text-ink-muted">主观心情</div>
          <div class="mt-1.5 text-xl font-semibold text-ink tabular-nums">
            {{ report.summary.avg_mood != null ? `${report.summary.avg_mood} / 5` : '—' }}
          </div>
          <div class="text-[11px] text-ink-subtle mt-1 tabular-nums">
            精力 {{ report.summary.avg_energy != null ? `${report.summary.avg_energy}/5` : '—' }} · {{ report.summary.checkin_count }} 次打卡
          </div>
        </div>

        <div class="rounded-2xl bg-surface p-4 shadow-soft border border-line">
          <div class="text-xs text-ink-muted">活动与探索</div>
          <div class="mt-1.5 text-xl font-semibold text-ink tabular-nums">
            {{ report.summary.total_activity_minutes }}
            <span class="text-xs font-normal text-ink-subtle">分钟</span>
          </div>
          <div class="text-[11px] text-ink-subtle mt-1 tabular-nums">
            {{ report.summary.activity_count }} 次活动 · {{ report.summary.interest_try_count }} 次兴趣体验
          </div>
        </div>
      </div>

      <!-- 3. ECharts 睡眠与压力周趋势 -->
      <div v-if="report" class="rounded-3xl bg-surface p-5 shadow-soft border border-line space-y-2">
        <div class="flex items-center justify-between">
          <h3 class="text-sm font-semibold text-ink">睡眠时长与压力趋势</h3>
          <span class="text-[11px] text-ink-subtle tabular-nums">{{ report.start_date }} ~ {{ report.end_date }}</span>
        </div>
        <EChartBox :option="sleepStressOption" height="230px" />
      </div>

      <!-- 4. ECharts 主观心情与精力曲线 -->
      <div v-if="report" class="rounded-3xl bg-surface p-5 shadow-soft border border-line space-y-2">
        <div class="flex items-center justify-between">
          <h3 class="text-sm font-semibold text-ink">主观心情与精力波动</h3>
          <span class="text-[11px] text-ink-subtle">1～5 分主观校准</span>
        </div>
        <EChartBox :option="moodEnergyOption" height="210px" />
      </div>

      <!-- 5. 活动与情绪关联分析 -->
      <div v-if="report" class="rounded-3xl bg-surface p-5 shadow-soft border border-line space-y-3.5">
        <div class="flex items-center justify-between">
          <h3 class="text-sm font-semibold text-ink">活动关联分析</h3>
          <span class="text-[11px] text-ink-subtle">同日心情 vs 整体均值</span>
        </div>

        <div
          v-if="!report.activity_correlations.length"
          class="rounded-2xl bg-canvas p-4 text-xs text-ink-muted"
        >
          近 {{ days }} 天暂无活动记录，前往「今日状态」添加运动或学习记录后将自动分析关联。
        </div>

        <template v-else>
          <EChartBox :option="activityCorrelationOption" height="190px" />
          <div class="space-y-2.5">
            <div
              v-for="item in report.activity_correlations"
              :key="item.activity_type"
              class="rounded-2xl bg-canvas p-3.5 border border-line/80 space-y-1"
            >
              <div class="flex items-center justify-between gap-2 text-xs">
                <span class="font-semibold text-ink tabular-nums">
                  {{ activityLabel(item.activity_type) }} · {{ item.count }} 次（{{ item.total_minutes }} 分钟）
                </span>
                <div class="flex items-center gap-1.5 shrink-0">
                  <span class="px-2 py-0.5 rounded-full text-[10px] bg-surface border border-line text-ink-muted tabular-nums">
                    {{ item.sample_days }}天 · {{ confidenceLabel(item.confidence) }}
                  </span>
                  <span
                    v-if="item.mood_delta != null"
                    class="px-2 py-0.5 rounded-full font-medium tabular-nums"
                    :class="
                      item.mood_delta >= 0
                        ? 'bg-brand-50 text-brand-700'
                        : 'bg-rose-50 text-rose-700'
                    "
                  >
                    心情 {{ item.mood_delta >= 0 ? '+' : '' }}{{ item.mood_delta }}
                  </span>
                </div>
              </div>
              <p class="text-xs text-ink-muted leading-relaxed">{{ item.insight }}</p>
            </div>
          </div>
        </template>
      </div>

      <!-- 5.5 陪伴参与与效果验证指标 -->
      <div
        v-if="report?.engagement_metrics"
        class="rounded-3xl bg-surface p-5 shadow-soft border border-line space-y-3"
      >
        <div class="flex items-center justify-between">
          <h3 class="text-sm font-semibold text-ink">陪伴参与与验证指标</h3>
          <span class="text-[11px] text-ink-subtle">近 {{ days }} 天真实互动统计</span>
        </div>
        <div class="grid grid-cols-2 gap-2.5 text-xs">
          <div class="rounded-2xl bg-canvas p-3">
            <div class="text-[11px] text-ink-muted">建议采纳率（接受/修改）</div>
            <div class="mt-1 text-base font-semibold text-brand-700 tabular-nums">
              {{ report.engagement_metrics.acceptance_rate_pct != null ? `${report.engagement_metrics.acceptance_rate_pct}%` : '暂无决策' }}
            </div>
            <div class="text-[10px] text-ink-subtle mt-0.5 tabular-nums">
              接受 {{ report.engagement_metrics.accepted_count }} · 修改 {{ report.engagement_metrics.modified_count }} · 拒绝 {{ report.engagement_metrics.rejected_count }}
            </div>
          </div>
          <div class="rounded-2xl bg-canvas p-3">
            <div class="text-[11px] text-ink-muted">反馈完成率 / 已完成行动</div>
            <div class="mt-1 text-base font-semibold text-ink tabular-nums">
              {{ report.engagement_metrics.feedback_completion_rate_pct != null ? `${report.engagement_metrics.feedback_completion_rate_pct}%` : '暂无反馈' }}
            </div>
            <div class="text-[10px] text-ink-subtle mt-0.5 tabular-nums">
              已完成 {{ report.engagement_metrics.actions_completed_count }} 次 · 反馈 {{ report.engagement_metrics.feedback_count }} 条
            </div>
          </div>
          <div class="col-span-2 rounded-2xl bg-canvas px-3.5 py-2.5 flex items-center justify-between text-[11px] text-ink-muted tabular-nums">
            <span>行动后平均体验评分</span>
            <span class="font-medium text-ink">
              快乐感 {{ report.engagement_metrics.avg_feedback_pleasure ?? '—' }}/5 · 投入感 {{ report.engagement_metrics.avg_feedback_engagement ?? '—' }}/5
            </span>
          </div>
        </div>
      </div>

      <!-- 6. 关键观察与兴趣排行 -->
      <div v-if="report" class="rounded-3xl bg-surface p-5 shadow-soft border border-line space-y-3.5">
        <h3 class="text-sm font-semibold text-ink">阶段小结</h3>
        <ul class="space-y-2 text-xs text-ink-muted">
          <li v-for="(finding, idx) in report.key_findings" :key="idx" class="flex gap-2 leading-relaxed">
            <span class="text-brand-600">•</span>
            <span>{{ finding }}</span>
          </li>
        </ul>

        <div v-if="report.interest_highlights.length" class="pt-3 border-t border-line/80 space-y-2">
          <div class="text-xs font-semibold text-ink">兴趣亲和度排行</div>
          <div
            v-for="interest in report.interest_highlights"
            :key="interest.id"
            class="flex items-center justify-between text-xs bg-canvas rounded-2xl px-3.5 py-2.5"
          >
            <div>
              <span class="font-medium text-ink">{{ interest.name }}</span>
              <span class="text-ink-subtle ml-2 tabular-nums">体验 {{ interest.try_count }} 次</span>
            </div>
            <span class="font-semibold text-brand-700 tabular-nums">
              {{ Math.round(interest.affinity_score * 100) }}%
            </span>
          </div>
        </div>
      </div>

      <p class="text-[11px] text-ink-subtle text-center leading-relaxed px-2">
        仅作日常健康生活方式与自我调节参考，不构成医疗诊断或治疗建议。
      </p>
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
const initialScenario = (() => {
  try {
    return sessionStorage.getItem('mindmate_demo_scenario') || ''
  } catch {
    return ''
  }
})()
const preferDemo = ref(Boolean(initialScenario))
const days = ref(initialScenario === 'recovery_progress' ? 14 : 7)
const report = ref(null)
const errorMsg = ref('')

function activityLabel(type) {
  return ACTIVITY_LABELS[type] || type
}

function confidenceLabel(level) {
  return { high: '高置信', medium: '中置信', low: '低置信' }[level] || '低置信'
}

async function loadReport() {
  if (!isLoggedIn.value) return
  errorMsg.value = ''
  try {
    const query = preferDemo.value ? `&prefer_demo=true` : ''
    report.value = await apiRequest(`/reports/weekly?days=${days.value}${query}`)
  } catch (err) {
    errorMsg.value = err.message
  }
}

function selectDays(d) {
  days.value = d
  loadReport()
}

function setPreferDemo(val) {
  if (preferDemo.value === val) return
  preferDemo.value = val
  loadReport()
}

const sleepStressOption = computed(() => {
  const series = report.value?.daily_series || []
  const labels = series.map((p) => p.date.slice(5))
  return {
    tooltip: { trigger: 'axis' },
    legend: { data: ['睡眠(小时)', '平均压力'], bottom: 0, textStyle: { fontSize: 11, color: '#5E6863' } },
    grid: { top: 32, left: 38, right: 38, bottom: 44 },
    xAxis: {
      type: 'category',
      data: labels,
      axisLine: { lineStyle: { color: '#E8E5DC' } },
      axisTick: { show: false },
      axisLabel: { fontSize: 10, color: '#8B9590' }
    },
    yAxis: [
      {
        type: 'value',
        name: '小时',
        min: 0,
        max: 12,
        nameTextStyle: { color: '#8B9590', fontSize: 10 },
        splitLine: { lineStyle: { color: '#F0EDE5', type: 'dashed' } },
        axisLabel: { fontSize: 10, color: '#8B9590' }
      },
      {
        type: 'value',
        name: '压力',
        min: 0,
        max: 100,
        nameTextStyle: { color: '#8B9590', fontSize: 10 },
        splitLine: { show: false },
        axisLabel: { fontSize: 10, color: '#8B9590' }
      }
    ],
    series: [
      {
        name: '睡眠(小时)',
        type: 'bar',
        yAxisIndex: 0,
        barMaxWidth: 18,
        itemStyle: { color: '#156F5A', borderRadius: [6, 6, 0, 0] },
        data: series.map((p) => p.sleep_hours)
      },
      {
        name: '平均压力',
        type: 'line',
        yAxisIndex: 1,
        smooth: true,
        connectNulls: true,
        lineStyle: { width: 2.5, color: '#C97A1A' },
        itemStyle: { color: '#C97A1A' },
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
    legend: { data: ['心情', '精力'], bottom: 0, textStyle: { fontSize: 11, color: '#5E6863' } },
    grid: { top: 24, left: 34, right: 16, bottom: 44 },
    xAxis: {
      type: 'category',
      data: labels,
      axisLine: { lineStyle: { color: '#E8E5DC' } },
      axisTick: { show: false },
      axisLabel: { fontSize: 10, color: '#8B9590' }
    },
    yAxis: {
      type: 'value',
      min: 1,
      max: 5,
      interval: 1,
      splitLine: { lineStyle: { color: '#F0EDE5', type: 'dashed' } },
      axisLabel: { fontSize: 10, color: '#8B9590' }
    },
    series: [
      {
        name: '心情',
        type: 'line',
        smooth: true,
        connectNulls: true,
        lineStyle: { width: 2.5, color: '#156F5A' },
        itemStyle: { color: '#156F5A' },
        data: series.map((p) => p.mood_valence)
      },
      {
        name: '精力',
        type: 'line',
        smooth: true,
        connectNulls: true,
        lineStyle: { width: 2.5, color: '#C97A1A' },
        itemStyle: { color: '#C97A1A' },
        data: series.map((p) => p.energy_level)
      }
    ]
  }
})

const activityCorrelationOption = computed(() => {
  const corrs = report.value?.activity_correlations || []
  return {
    tooltip: { trigger: 'axis' },
    grid: { top: 14, left: 54, right: 38, bottom: 24 },
    xAxis: {
      type: 'value',
      name: '分钟',
      nameTextStyle: { color: '#8B9590', fontSize: 10 },
      splitLine: { lineStyle: { color: '#F0EDE5', type: 'dashed' } },
      axisLabel: { fontSize: 10, color: '#8B9590' }
    },
    yAxis: {
      type: 'category',
      data: corrs.map((c) => activityLabel(c.activity_type)),
      axisLine: { lineStyle: { color: '#E8E5DC' } },
      axisTick: { show: false },
      axisLabel: { fontSize: 11, color: '#5E6863' }
    },
    series: [
      {
        name: '累计时长',
        type: 'bar',
        barMaxWidth: 16,
        itemStyle: { color: '#1C8A70', borderRadius: [0, 6, 6, 0] },
        data: corrs.map((c) => c.total_minutes)
      }
    ]
  }
})

onMounted(loadReport)
</script>
