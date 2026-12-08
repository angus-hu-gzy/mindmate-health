<template>
  <section class="space-y-4">
    <!-- 未登录引导 -->
    <div
      v-if="!isLoggedIn"
      class="rounded-2xl bg-white p-5 shadow-sm border border-slate-100 space-y-3"
    >
      <h2 class="text-base font-semibold">欢迎使用 MindMate</h2>
      <p class="text-sm text-slate-600">
        请先前往「设置与数据」注册或登录账号，然后即可导入 Garmin 数据、加载体验演示数据并记录今日状态。
      </p>
      <div class="flex flex-wrap gap-2 pt-1">
        <button
          @click="quickStartDemo"
          :disabled="startingDemo"
          class="rounded-xl bg-brand-600 text-white px-4 py-2 text-sm font-medium disabled:opacity-50"
        >
          {{ startingDemo ? '正在初始化演示数据...' : '一键体验演示模式' }}
        </button>
        <RouterLink
          to="/settings"
          class="inline-block rounded-xl border border-slate-200 bg-white text-slate-700 px-4 py-2 text-sm font-medium"
        >
          前往登录 / 注册
        </RouterLink>
      </div>
      <p v-if="errorMsg" class="text-xs text-rose-600">{{ errorMsg }}</p>
    </div>

    <template v-else>
      <!-- 1. 完整度与数据来源提示横幅 -->
      <div class="rounded-2xl bg-white p-4 shadow-sm border border-slate-100 space-y-2">
        <div class="flex items-center justify-between gap-2">
          <div class="flex items-center gap-2">
            <h2 class="text-base font-semibold">今日身心状态</h2>
            <span
              v-if="statusData?.latest_metric?.is_demo"
              class="px-2 py-0.5 rounded-full text-[11px] font-semibold bg-amber-100 text-amber-800"
            >
              演示数据
            </span>
            <span
              v-else-if="statusData?.latest_metric"
              class="px-2 py-0.5 rounded-full text-[11px] font-medium bg-emerald-50 text-emerald-700"
            >
              {{ sourceLabel(statusData.latest_metric.source) }}
            </span>
          </div>
          <button
            @click="loadTodayStatus"
            class="text-xs text-brand-700 hover:underline"
          >
            刷新
          </button>
        </div>

        <p v-if="statusData?.completeness" class="text-xs text-slate-600 leading-relaxed">
          {{ statusData.completeness.message }}
        </p>

        <div
          v-if="statusData?.latest_metric"
          class="text-[11px] text-slate-400 flex flex-wrap gap-x-3 gap-y-1"
        >
          <span>日期：{{ statusData.latest_metric.metric_date }}</span>
          <span>测量：{{ formatTime(statusData.latest_metric.measured_at) }}</span>
          <span>同步：{{ formatTime(statusData.latest_metric.synced_at) }}</span>
        </div>

        <div
          v-if="statusData?.latest_metric?.missing_fields?.length"
          class="rounded-xl bg-slate-50 px-3 py-2 text-xs text-slate-500"
        >
          缺失字段（未伪造填充）：{{ statusData.latest_metric.missing_fields.join('、') }}
        </div>
      </div>

      <!-- 2. 核心穿戴四宫格 -->
      <div class="grid grid-cols-2 gap-3">
        <div class="rounded-2xl bg-white p-3.5 shadow-sm border border-slate-100">
          <div class="text-xs text-slate-500">睡眠时长 / 评分</div>
          <div class="mt-1 text-lg font-semibold text-slate-900">
            {{ formatSleep(statusData?.latest_metric?.sleep_minutes) }}
          </div>
          <div class="text-xs text-slate-500 mt-0.5">
            评分：{{ valueOrMissing(statusData?.latest_metric?.sleep_score, '分') }}
          </div>
        </div>

        <div class="rounded-2xl bg-white p-3.5 shadow-sm border border-slate-100">
          <div class="text-xs text-slate-500">Body Battery</div>
          <div class="mt-1 text-lg font-semibold text-slate-900">
            {{ valueOrMissing(statusData?.latest_metric?.body_battery_current, '') }}
          </div>
          <div class="text-xs text-slate-500 mt-0.5">
            高/低：{{ valueOrMissing(statusData?.latest_metric?.body_battery_high, '') }} /
            {{ valueOrMissing(statusData?.latest_metric?.body_battery_low, '') }}
          </div>
        </div>

        <div class="rounded-2xl bg-white p-3.5 shadow-sm border border-slate-100">
          <div class="text-xs text-slate-500">静息心率</div>
          <div class="mt-1 text-lg font-semibold text-slate-900">
            {{ valueOrMissing(statusData?.latest_metric?.resting_hr, ' bpm') }}
          </div>
          <div class="text-xs text-slate-500 mt-0.5">
            平均压力：{{ valueOrMissing(statusData?.latest_metric?.stress_avg, '') }}
          </div>
        </div>

        <div class="rounded-2xl bg-white p-3.5 shadow-sm border border-slate-100">
          <div class="text-xs text-slate-500">今日步数</div>
          <div class="mt-1 text-lg font-semibold text-slate-900">
            {{ valueOrMissing(statusData?.latest_metric?.steps, ' 步') }}
          </div>
          <div class="text-xs text-slate-500 mt-0.5">
            真实基线：{{ statusData?.baseline_7d ? '已就绪' : '样本不足' }}
          </div>
        </div>
      </div>

      <!-- 3. 7 日真实个人基线（仅在样本足够时显示） -->
      <div
        v-if="statusData?.baseline_7d"
        class="rounded-2xl bg-emerald-50/70 p-4 border border-emerald-100 space-y-1.5"
      >
        <div class="text-xs font-semibold text-emerald-900">
          近 7 日个人基线（基于 {{ statusData.baseline_7d.sample_days }} 天真实穿戴数据）
        </div>
        <div class="grid grid-cols-3 gap-2 text-xs text-emerald-800">
          <div>睡眠均值：{{ formatSleep(statusData.baseline_7d.avg_sleep_minutes) }}</div>
          <div>静息心率：{{ valueOrMissing(statusData.baseline_7d.avg_resting_hr, ' bpm') }}</div>
          <div>日均步数：{{ valueOrMissing(statusData.baseline_7d.avg_steps, '') }}</div>
        </div>
      </div>

      <!-- 4. 日内采样趋势图 -->
      <div
        v-if="statusData?.recent_samples?.length"
        class="rounded-2xl bg-white p-4 shadow-sm border border-slate-100 space-y-2"
      >
        <div class="flex items-center justify-between">
          <h3 class="text-sm font-semibold">日内能量采样趋势</h3>
          <span
            v-if="statusData.recent_samples.some((s) => s.is_demo)"
            class="text-[11px] px-2 py-0.5 rounded-full bg-amber-100 text-amber-800"
          >
            含演示采样
          </span>
        </div>
        <EChartBox :option="sampleChartOption" height="190px" />
      </div>

      <!-- 5. 主观情绪与精力校准 -->
      <div class="rounded-2xl bg-white p-4 shadow-sm border border-slate-100 space-y-3">
        <div>
          <h3 class="text-sm font-semibold">主观状态校准（你的真实感受优先）</h3>
          <p class="text-xs text-slate-500 mt-0.5">
            生理指标不等同于情绪，用 5 秒记录精力与心情来校准状态判断。
          </p>
        </div>

        <div class="grid grid-cols-3 gap-2 text-xs">
          <label class="space-y-1">
            <span class="text-slate-600">精力 (1-5)</span>
            <select v-model.number="checkinForm.energy_level" class="w-full rounded-xl border border-slate-200 px-2 py-2 bg-white">
              <option v-for="n in 5" :key="n" :value="n">{{ n }}</option>
            </select>
          </label>
          <label class="space-y-1">
            <span class="text-slate-600">心情 (1-5)</span>
            <select v-model.number="checkinForm.mood_valence" class="w-full rounded-xl border border-slate-200 px-2 py-2 bg-white">
              <option v-for="n in 5" :key="n" :value="n">{{ n }}</option>
            </select>
          </label>
          <label class="space-y-1">
            <span class="text-slate-600">紧绷感 (1-5)</span>
            <select v-model.number="checkinForm.stress_feeling" class="w-full rounded-xl border border-slate-200 px-2 py-2 bg-white">
              <option v-for="n in 5" :key="n" :value="n">{{ n }}</option>
            </select>
          </label>
        </div>

        <div class="flex flex-wrap gap-1.5">
          <button
            v-for="tag in quickTags"
            :key="tag"
            type="button"
            @click="toggleTag(tag)"
            class="px-2.5 py-1 rounded-full text-xs border transition"
            :class="
              checkinForm.mood_tags.includes(tag)
                ? 'bg-brand-600 text-white border-brand-600'
                : 'bg-slate-50 text-slate-600 border-slate-200'
            "
          >
            {{ tag }}
          </button>
        </div>

        <input
          v-model="checkinForm.note"
          type="text"
          placeholder="一句话记录当下的感受或触发原因（可选）"
          class="w-full rounded-xl border border-slate-200 px-3 py-2"
        />

        <button
          @click="submitCheckin"
          :disabled="submittingCheckin"
          class="w-full rounded-xl bg-brand-600 text-white py-2.5 text-sm font-medium disabled:opacity-60"
        >
          {{ submittingCheckin ? '保存中...' : '保存主观校准' }}
        </button>

        <div v-if="statusData?.mood_checkins?.length" class="pt-2 border-t border-slate-100 space-y-2">
          <div class="text-xs font-medium text-slate-500">近期感受记录</div>
          <div
            v-for="c in statusData.mood_checkins"
            :key="c.id"
            class="rounded-xl bg-slate-50 p-2.5 text-xs space-y-1"
          >
            <div class="flex items-center justify-between text-slate-600">
              <span>精力 {{ c.energy_level }}/5 · 心情 {{ c.mood_valence }}/5 · 紧绷 {{ c.stress_feeling ?? '-' }}/5</span>
              <span v-if="c.is_demo" class="text-amber-700 font-medium">演示</span>
              <span v-else class="text-slate-400">{{ formatTime(c.checked_at) }}</span>
            </div>
            <div v-if="c.mood_tags?.length" class="flex flex-wrap gap-1">
              <span
                v-for="t in c.mood_tags"
                :key="t"
                class="px-1.5 py-0.5 rounded bg-white border border-slate-200 text-slate-600"
              >
                {{ t }}
              </span>
            </div>
            <p v-if="c.note" class="text-slate-700">{{ c.note }}</p>
          </div>
        </div>
      </div>

      <!-- 6. 活动时间线与手动补充 -->
      <div class="rounded-2xl bg-white p-4 shadow-sm border border-slate-100 space-y-3">
        <h3 class="text-sm font-semibold">活动时间线（穿戴 + 手动补充）</h3>

        <div class="grid grid-cols-2 gap-2">
          <select v-model="activityForm.activity_type" class="rounded-xl border border-slate-200 px-3 py-2 bg-white">
            <option value="study">自习 / 课程</option>
            <option value="walking">散步</option>
            <option value="running">跑步 / 运动</option>
            <option value="music">音乐 / 创作</option>
            <option value="social">社交交流</option>
            <option value="rest">休息 / 小睡</option>
          </select>
          <input
            v-model.number="activityForm.duration_minutes"
            type="number"
            min="1"
            max="720"
            placeholder="时长（分钟）"
            class="rounded-xl border border-slate-200 px-3 py-2"
          />
        </div>
        <input
          v-model="activityForm.title"
          type="text"
          placeholder="活动名称，如：图书馆高数复习 / 操场慢走"
          class="w-full rounded-xl border border-slate-200 px-3 py-2"
        />
        <button
          @click="submitActivity"
          :disabled="submittingActivity || !activityForm.title.trim()"
          class="w-full rounded-xl bg-slate-900 text-white py-2.5 text-sm font-medium disabled:opacity-50"
        >
          {{ submittingActivity ? '记录中...' : '补充一条活动' }}
        </button>

        <div v-if="statusData?.timeline_activities?.length" class="pt-2 border-t border-slate-100 space-y-2">
          <div
            v-for="act in statusData.timeline_activities"
            :key="act.id"
            class="flex items-center justify-between rounded-xl bg-slate-50 px-3 py-2 text-xs"
          >
            <div>
              <div class="font-medium text-slate-800">{{ act.title }}</div>
              <div class="text-slate-500">
                {{ act.activity_type }} · {{ act.duration_minutes ?? '-' }} 分钟 · {{ formatTime(act.started_at) }}
              </div>
            </div>
            <span
              class="px-2 py-0.5 rounded-full text-[11px]"
              :class="act.is_demo ? 'bg-amber-100 text-amber-800' : 'bg-white border border-slate-200 text-slate-600'"
            >
              {{ act.is_demo ? '演示' : sourceLabel(act.source) }}
            </span>
          </div>
        </div>
      </div>

      <p v-if="feedbackMsg" class="text-xs text-brand-700 text-center">{{ feedbackMsg }}</p>
      <p v-if="errorMsg" class="text-xs text-rose-600 text-center">{{ errorMsg }}</p>
    </template>
  </section>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { apiRequest, getAuthToken, setAuthToken } from '../api/client'
import EChartBox from '../components/EChartBox.vue'

const isLoggedIn = ref(Boolean(getAuthToken()))
const statusData = ref(null)
const feedbackMsg = ref('')
const errorMsg = ref('')
const startingDemo = ref(false)
const submittingCheckin = ref(false)
const submittingActivity = ref(false)

async function quickStartDemo() {
  startingDemo.value = true
  errorMsg.value = ''
  try {
    let authRes
    try {
      authRes = await apiRequest('/auth/login', {
        method: 'POST',
        body: JSON.stringify({ username: 'demo_student', password: 'demo123456' })
      })
    } catch {
      authRes = await apiRequest('/auth/register', {
        method: 'POST',
        body: JSON.stringify({
          username: 'demo_student',
          password: 'demo123456',
          nickname: '体验同学',
          timezone: 'Asia/Shanghai'
        })
      })
    }
    setAuthToken(authRes.access_token)
    isLoggedIn.value = true
    await apiRequest('/demo/seed', { method: 'POST' })
    const existingInterests = await apiRequest('/interests').catch(() => [])
    if (!existingInterests.length) {
      const starters = [
        { name: '校园慢跑', category: 'movement', origin: 'preset' },
        { name: '黄昏散步摄影', category: 'outdoors', origin: 'preset' },
        { name: '手账与涂鸦', category: 'creative', origin: 'preset' }
      ]
      for (const item of starters) {
        await apiRequest('/interests', { method: 'POST', body: JSON.stringify(item) }).catch(() => {})
      }
    }
    await loadTodayStatus()
  } catch (err) {
    errorMsg.value = err.message || '初始化演示模式失败'
  } finally {
    startingDemo.value = false
  }
}

const quickTags = ['轻松', '专注', '用脑疲劳', '困倦', '紧绷', '有成就感']

const checkinForm = reactive({
  energy_level: 3,
  mood_valence: 3,
  stress_feeling: 3,
  mood_tags: [],
  note: ''
})

const activityForm = reactive({
  activity_type: 'study',
  title: '',
  duration_minutes: 45
})

function toggleTag(tag) {
  const idx = checkinForm.mood_tags.indexOf(tag)
  if (idx >= 0) {
    checkinForm.mood_tags.splice(idx, 1)
  } else {
    checkinForm.mood_tags.push(tag)
  }
}

function sourceLabel(src) {
  const map = {
    garmin_file: 'Garmin 导入',
    garmin_personal_api: 'Garmin API',
    manual: '手动记录',
    demo: '演示数据'
  }
  return map[src] || src
}

function valueOrMissing(val, unit = '') {
  if (val === null || val === undefined) return '未采集'
  return `${val}${unit}`
}

function formatSleep(mins) {
  if (mins === null || mins === undefined) return '未采集'
  const h = Math.floor(mins / 60)
  const m = Math.round(mins % 60)
  return `${h}h ${m}m`
}

function formatTime(isoStr) {
  if (!isoStr) return '-'
  const d = new Date(isoStr)
  return d.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
}

const sampleChartOption = computed(() => {
  const samples = statusData.value?.recent_samples || []
  return {
    tooltip: { trigger: 'axis' },
    grid: { left: 32, right: 16, top: 18, bottom: 26 },
    xAxis: {
      type: 'category',
      data: samples.map((s) => formatTime(s.sample_time)),
      axisLabel: { fontSize: 10, color: '#64748b' }
    },
    yAxis: {
      type: 'value',
      axisLabel: { fontSize: 10, color: '#64748b' }
    },
    series: [
      {
        name: 'Body Battery',
        type: 'line',
        smooth: true,
        data: samples.map((s) => s.value_num),
        itemStyle: { color: '#109d7c' },
        areaStyle: { color: 'rgba(16, 157, 124, 0.14)' }
      }
    ]
  }
})

async function loadTodayStatus() {
  if (!getAuthToken()) {
    isLoggedIn.value = false
    return
  }
  errorMsg.value = ''
  try {
    statusData.value = await apiRequest('/status/today')
  } catch (e) {
    errorMsg.value = e.message
  }
}

async function submitCheckin() {
  errorMsg.value = ''
  feedbackMsg.value = ''
  submittingCheckin.value = true
  try {
    await apiRequest('/checkins', {
      method: 'POST',
      body: JSON.stringify({
        energy_level: checkinForm.energy_level,
        mood_valence: checkinForm.mood_valence,
        stress_feeling: checkinForm.stress_feeling,
        mood_tags: checkinForm.mood_tags,
        note: checkinForm.note || null
      })
    })
    checkinForm.note = ''
    checkinForm.mood_tags = []
    feedbackMsg.value = '主观校准已保存'
    await loadTodayStatus()
  } catch (e) {
    errorMsg.value = e.message
  } finally {
    submittingCheckin.value = false
  }
}

async function submitActivity() {
  errorMsg.value = ''
  feedbackMsg.value = ''
  submittingActivity.value = true
  try {
    const idempotencyKey =
      typeof crypto !== 'undefined' && crypto.randomUUID
        ? crypto.randomUUID()
        : `manual-${Date.now()}-${Math.random().toString(16).slice(2)}`
    await apiRequest('/activities', {
      method: 'POST',
      body: JSON.stringify({
        idempotency_key: idempotencyKey,
        activity_type: activityForm.activity_type,
        title: activityForm.title.trim(),
        started_at: new Date().toISOString(),
        duration_minutes: activityForm.duration_minutes || 30
      })
    })
    activityForm.title = ''
    feedbackMsg.value = '活动已记录到今日时间线'
    await loadTodayStatus()
  } catch (e) {
    errorMsg.value = e.message
  } finally {
    submittingActivity.value = false
  }
}

onMounted(loadTodayStatus)
</script>
