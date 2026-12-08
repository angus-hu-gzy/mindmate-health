<template>
  <div
    v-if="open"
    class="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/55 backdrop-blur-sm p-4"
    @click.self="$emit('close')"
  >
    <div class="w-full max-w-sm rounded-3xl bg-surface p-5 shadow-float border border-line space-y-4">
      <!-- 弹窗顶栏 -->
      <div class="flex items-center justify-between">
        <div>
          <h3 class="text-sm font-semibold text-ink">智能手表快捷入口</h3>
          <p class="text-[11px] text-ink-muted">模拟手表端抬腕交互，实时同步至手机数据</p>
        </div>
        <button
          @click="$emit('close')"
          class="w-7 h-7 rounded-full bg-canvas text-ink-muted hover:text-ink flex items-center justify-center text-sm"
          aria-label="关闭"
        >
          ✕
        </button>
      </div>

      <!-- 圆形手表表盘模拟器 -->
      <div class="flex justify-center py-1">
        <div class="relative flex items-center">
          <!-- 表身 -->
          <div
            class="w-[268px] h-[268px] rounded-full bg-[#111615] text-white border-[10px] border-[#29302D] shadow-float flex flex-col items-center justify-between px-6 py-5 text-center select-none overflow-hidden"
          >
            <!-- 顶部时间与页码点 -->
            <div class="space-y-1">
              <div class="text-[11px] font-medium text-emerald-300/90 tabular-nums tracking-wider">
                {{ watchTime }}
              </div>
              <div class="flex items-center justify-center gap-1.5">
                <button
                  v-for="(tab, idx) in watchPages"
                  :key="tab"
                  @click="page = idx"
                  class="h-1.5 rounded-full transition-all"
                  :class="page === idx ? 'w-4 bg-emerald-400' : 'w-1.5 bg-white/25'"
                  :aria-label="tab"
                ></button>
              </div>
            </div>

            <!-- 未登录状态 -->
            <div v-if="!isLoggedIn" class="space-y-2 px-2">
              <p class="text-xs text-white/80 leading-relaxed">请先在手机端登录或开启演示模式，手表将自动同步今日状态</p>
            </div>

            <!-- 表盘 1：状态速览 -->
            <div v-else-if="page === 0" class="w-full space-y-2.5">
              <div class="relative w-24 h-24 mx-auto">
                <svg class="w-full h-full -rotate-90" viewBox="0 0 100 100">
                  <circle cx="50" cy="50" r="42" fill="none" stroke="rgba(255,255,255,0.12)" stroke-width="8" />
                  <circle
                    cx="50"
                    cy="50"
                    r="42"
                    fill="none"
                    stroke="#34d399"
                    stroke-width="8"
                    stroke-linecap="round"
                    :stroke-dasharray="RING_C"
                    :stroke-dashoffset="ringOffset"
                  />
                </svg>
                <div class="absolute inset-0 flex flex-col items-center justify-center">
                  <span class="text-2xl font-semibold tabular-nums">{{ batteryVal ?? '—' }}</span>
                  <span class="text-[9px] text-white/60">身体电量</span>
                </div>
              </div>
              <div class="grid grid-cols-2 gap-1 text-[11px] text-white/80 tabular-nums">
                <div>心率 {{ statusData?.latest_metric?.resting_hr ?? '—' }}</div>
                <div>睡眠 {{ formatSleep(statusData?.latest_metric?.sleep_minutes) }}</div>
              </div>
            </div>

            <!-- 表盘 2：抬腕 3 秒打卡 -->
            <div v-else-if="page === 1" class="w-full space-y-2">
              <div class="text-[11px] text-white/75">此刻感受如何？</div>
              <div class="space-y-1.5">
                <button
                  v-for="preset in quickCheckins"
                  :key="preset.label"
                  @click="sendWatchCheckin(preset)"
                  :disabled="busy"
                  class="w-full py-1.5 rounded-full text-xs font-medium bg-white/10 hover:bg-emerald-500/30 border border-white/15 transition disabled:opacity-50"
                >
                  {{ preset.label }}
                </button>
              </div>
              <div v-if="watchToast" class="text-[10px] text-emerald-300">{{ watchToast }}</div>
            </div>

            <!-- 表盘 3：耳机简短陪伴 -->
            <div v-else class="w-full space-y-2 px-1">
              <div class="text-[11px] text-emerald-300 font-medium">耳机简短陪伴</div>
              <p v-if="briefReply" class="text-[11px] text-white/90 leading-relaxed line-clamp-4">
                {{ briefReply }}
              </p>
              <p v-else class="text-[11px] text-white/65 leading-relaxed">
                点下方按钮获取一句结合你当前状态的 10 秒语音陪伴
              </p>
              <div class="flex items-center justify-center gap-2 pt-0.5">
                <button
                  @click="triggerEarphoneBrief"
                  :disabled="busy"
                  class="px-3.5 py-1.5 rounded-full bg-emerald-500 text-[#0c1412] text-[11px] font-semibold hover:bg-emerald-400 transition disabled:opacity-50"
                >
                  {{ busy ? '连接中...' : '获取陪伴' }}
                </button>
                <button
                  v-if="briefReply && canSpeak"
                  @click="speakBrief"
                  class="px-2.5 py-1.5 rounded-full bg-white/15 text-white text-[11px] hover:bg-white/25 transition"
                >
                  播报
                </button>
              </div>
            </div>

            <!-- 底部快捷切换 -->
            <div class="flex items-center justify-center gap-3 text-[11px] text-white/70 pb-1">
              <button @click="page = (page + 2) % 3" class="hover:text-white px-2 py-0.5 rounded-full bg-white/10" aria-label="上一屏">‹</button>
              <span class="text-white/90 text-[10px]">{{ watchPages[page] }}</span>
              <button @click="page = (page + 1) % 3" class="hover:text-white px-2 py-0.5 rounded-full bg-white/10" aria-label="下一屏">›</button>
            </div>
          </div>

          <!-- 右侧表冠装饰 -->
          <div class="w-2 h-9 rounded-r-md bg-[#343C39] -ml-0.5 shadow-sm"></div>
        </div>
      </div>

      <!-- 多设备协同分工说明 -->
      <div class="rounded-2xl bg-canvas px-3.5 py-2.5 border border-line/80 text-[11px] text-ink-muted leading-relaxed">
        <span class="font-semibold text-ink">多设备协同分工：</span>
        手表负责抬腕速览与 3 秒打卡 · 耳机提供不打扰的简短陪伴 · 手机端承接完整时间线、兴趣探索与周报复盘。
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { apiFetchBlob, apiRequest, getAuthToken } from '../api/client'

const props = defineProps({
  open: { type: Boolean, default: false }
})
defineEmits(['close'])

const RING_C = 2 * Math.PI * 42
const watchPages = ['状态速览', '快捷打卡', '耳机陪伴']
const page = ref(0)
const statusData = ref(null)
const busy = ref(false)
const watchToast = ref('')
const briefReply = ref('')
const canSpeak = true
let watchAudio = null
let watchAudioUrl = ''

const isLoggedIn = computed(() => Boolean(getAuthToken()))
const watchTime = computed(() =>
  new Date().toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
)
const batteryVal = computed(() => statusData.value?.latest_metric?.body_battery_current ?? null)
const ringOffset = computed(() => {
  if (batteryVal.value === null || batteryVal.value === undefined) return RING_C
  const pct = Math.max(0, Math.min(100, Number(batteryVal.value))) / 100
  return RING_C * (1 - pct)
})

const quickCheckins = [
  { label: '轻松充沛', energy: 4, mood: 4, stress: 2, tags: ['轻松'] },
  { label: '平稳一般', energy: 3, mood: 3, stress: 3, tags: ['专注'] },
  { label: '疲惫紧绷', energy: 2, mood: 2, stress: 4, tags: ['用脑疲劳', '紧绷'] }
]

function formatSleep(mins) {
  if (mins === null || mins === undefined) return '—'
  const h = Math.floor(mins / 60)
  const m = String(Math.round(mins % 60)).padStart(2, '0')
  return `${h}h${m}m`
}

async function loadWatchStatus() {
  if (!isLoggedIn.value) return
  try {
    statusData.value = await apiRequest('/status/today')
  } catch {
    // 忽略未登录或网络错误
  }
}

async function sendWatchCheckin(preset) {
  if (!isLoggedIn.value || busy.value) return
  busy.value = true
  watchToast.value = ''
  try {
    await apiRequest('/checkins', {
      method: 'POST',
      body: JSON.stringify({
        energy_level: preset.energy,
        mood_valence: preset.mood,
        stress_feeling: preset.stress,
        mood_tags: preset.tags,
        note: '手表端抬腕快捷打卡'
      })
    })
    watchToast.value = '已同步至手机端 ✓'
    await loadWatchStatus()
  } catch {
    watchToast.value = '同步失败'
  } finally {
    busy.value = false
  }
}

async function triggerEarphoneBrief() {
  if (!isLoggedIn.value || busy.value) return
  busy.value = true
  try {
    const res = await apiRequest('/companion/chat', {
      method: 'POST',
      body: JSON.stringify({
        message: '刚抬腕看了一眼状态，给我一句简短的当下陪伴提醒吧',
        history: [],
        mode: 'earphone_brief'
      })
    })
    briefReply.value = res.reply
  } catch {
    briefReply.value = '暂时无法获取陪伴内容，稍后再试。'
  } finally {
    busy.value = false
  }
}

function stopWatchAudio() {
  if (watchAudio) {
    watchAudio.pause()
    watchAudio = null
  }
  if (watchAudioUrl) {
    URL.revokeObjectURL(watchAudioUrl)
    watchAudioUrl = ''
  }
}

async function speakBrief() {
  if (!briefReply.value) return
  stopWatchAudio()
  try {
    const blob = await apiFetchBlob('/companion/tts', {
      method: 'POST',
      body: JSON.stringify({ text: briefReply.value })
    })
    watchAudioUrl = URL.createObjectURL(blob)
    watchAudio = new Audio(watchAudioUrl)
    watchAudio.onended = () => stopWatchAudio()
    watchAudio.onerror = () => stopWatchAudio()
    await watchAudio.play()
  } catch {
    stopWatchAudio()
  }
}

watch(
  () => props.open,
  (val) => {
    if (val) {
      watchToast.value = ''
      loadWatchStatus()
    } else {
      stopWatchAudio()
    }
  }
)
</script>
