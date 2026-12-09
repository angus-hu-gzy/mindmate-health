<template>
  <div v-if="enabled" class="fixed inset-0 pointer-events-none z-40">
    <!-- 收起态：贴边小鱼尾拉环 -->
    <button
      v-if="minimized"
      @click="minimized = false"
      title="呼出大肥鱼陪伴桌宠"
      class="pointer-events-auto fixed right-0 bottom-28 flex items-center gap-1 pl-2.5 pr-2 py-2 rounded-l-full bg-surface/95 border border-r-0 border-line shadow-float text-xs text-brand-700 font-medium hover:pr-3 transition-all"
    >
      <span class="w-2.5 h-2.5 rounded-full bg-sky-400"></span>
      <span>大肥鱼</span>
    </button>

    <!-- 展开态：可拖拽、自动贴边翻面的悬浮大肥鱼 -->
    <div
      v-else
      ref="petRef"
      class="pointer-events-auto fixed select-none touch-none"
      :style="{
        left: `${pos.x}px`,
        top: `${pos.y}px`,
        transition: dragging ? 'none' : 'left 0.32s cubic-bezier(0.22,1,0.36,1), top 0.32s cubic-bezier(0.22,1,0.36,1)'
      }"
      @pointerdown="onPointerDown"
      @pointermove="onPointerMove"
      @pointerup="onPointerUp"
      @pointercancel="onPointerUp"
    >
      <!-- 台词与快捷操作气泡 -->
      <div
        v-if="bubbleText || menuOpen"
        class="absolute bottom-full mb-2 w-56 rounded-2xl bg-surface/95 backdrop-blur border border-line shadow-float p-3 space-y-2 text-xs"
        :class="facingRight ? 'left-0' : 'right-0'"
        @pointerdown.stop
      >
        <div class="flex items-start justify-between gap-2">
          <p class="text-ink leading-relaxed">{{ bubbleText || defaultStatusLine }}</p>
          <button
            @click="closeBubble"
            class="text-ink-subtle hover:text-ink text-[11px] shrink-0"
            aria-label="关闭气泡"
          >
            ✕
          </button>
        </div>

        <div v-if="menuOpen" class="pt-1.5 border-t border-line/70 grid grid-cols-2 gap-1.5">
          <button
            @click="lightSparkFromPet"
            :disabled="busy"
            class="px-2 py-1.5 rounded-xl bg-warm-50 border border-warm-100 text-warm-700 font-medium hover:bg-warm-100 transition disabled:opacity-50"
          >
            点亮火花
          </button>
          <button
            @click="voiceCompanionFromPet"
            :disabled="busy"
            class="px-2 py-1.5 rounded-xl bg-brand-50 border border-brand-200/70 text-brand-700 font-medium hover:bg-brand-100 transition disabled:opacity-50"
          >
            {{ busy ? '思考中...' : '语音陪伴' }}
          </button>
          <button
            @click="toggleBreathing"
            class="px-2 py-1.5 rounded-xl bg-canvas border border-line text-ink-muted hover:text-ink transition"
          >
            {{ breathing ? '结束呼吸' : '4秒深呼吸' }}
          </button>
          <button
            @click="minimized = true; menuOpen = false"
            class="px-2 py-1.5 rounded-xl bg-canvas border border-line text-ink-subtle hover:text-ink transition"
          >
            躲到侧边
          </button>
        </div>
      </div>

      <!-- 呼吸减压光环 -->
      <div
        v-if="breathing"
        class="pointer-events-none absolute -inset-4 rounded-full border-2 border-brand-500/60 bg-brand-500/10 animate-ping"
        style="animation-duration: 3.6s"
      ></div>

      <!-- 大肥鱼本体 SVG（Q 版胖蓝鲸手绘描边风，按吸附方向自动水平翻面） -->
      <div
        class="relative cursor-grab active:cursor-grabbing"
        :class="motionClass"
        :style="{ transform: facingRight ? 'scaleX(1)' : 'scaleX(-1)' }"
      >
        <svg
          :class="squishing ? 'fish-pet-squish' : ''"
          width="96"
          height="78"
          viewBox="0 0 240 190"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
          class="drop-shadow-[0_8px_16px_rgba(14,116,144,0.22)]"
        >
          <!-- 浮升小泡泡 -->
          <g v-if="petMood !== 'sleepy'" class="fish-bubble">
            <circle cx="204" cy="54" r="6.5" fill="#E0F2FE" stroke="#38BDF8" stroke-width="2" />
            <circle cx="202" cy="52" r="2" fill="#FFFFFF" />
            <circle cx="216" cy="34" r="4" fill="#E0F2FE" stroke="#7DD3FC" stroke-width="1.6" />
          </g>

          <!-- 圆润小鲸尾 -->
          <g class="fish-tail">
            <path
              d="M64 108 C42 96, 22 72, 34 62 C44 54, 58 74, 68 92 C58 106, 46 130, 32 126 C20 122, 36 106, 64 108 Z"
              fill="url(#mmTailGrad)"
              stroke="#1B4965"
              stroke-width="4.5"
              stroke-linecap="round"
              stroke-linejoin="round"
            />
          </g>

          <!-- 背后小侧鳍 -->
          <path
            d="M170 132 C184 142, 186 156, 174 157 C164 158, 158 146, 162 135 Z"
            fill="#38BDF8"
            stroke="#1B4965"
            stroke-width="4"
            stroke-linejoin="round"
          />

          <!-- 超圆滚滚 Q 版大肥鱼/小蓝鲸身体轮廓 -->
          <path
            d="M62 110 C60 66, 98 34, 146 36 C192 38, 214 68, 212 108 C210 144, 180 158, 134 158 C92 158, 64 140, 62 110 Z"
            fill="url(#mmWhaleGrad)"
            stroke="#1B4965"
            stroke-width="4.8"
            stroke-linejoin="round"
          />

          <!-- 顶部水润高光 -->
          <ellipse cx="128" cy="56" rx="28" ry="10" transform="rotate(-10 128 56)" fill="#FFFFFF" fill-opacity="0.38" />
          <circle cx="164" cy="54" r="4.5" fill="#FFFFFF" fill-opacity="0.45" />

          <!-- 奶油白圆肚皮（带温柔波浪纹） -->
          <path
            d="M84 128 C108 118, 156 118, 198 128 C186 149, 162 155, 134 155 C108 155, 92 146, 84 128 Z"
            fill="#FFFDF7"
          />
          <path
            d="M116 135 Q122 141 128 135 M138 137 Q144 143 150 137 M160 135 Q166 141 172 135"
            stroke="#BAE6FD"
            stroke-width="2.6"
            stroke-linecap="round"
            fill="none"
          />

          <!-- 前面可爱小短鳍 -->
          <g class="fish-fin">
            <path
              d="M126 118 C108 126, 102 146, 116 150 C128 153, 140 138, 136 122 Z"
              fill="#60A5FA"
              stroke="#1B4965"
              stroke-width="4.2"
              stroke-linejoin="round"
            />
          </g>

          <!-- 粉嫩圆腮红 -->
          <ellipse cx="164" cy="112" rx="11" ry="6.5" fill="#FDA4AF" fill-opacity="0.65" />

          <!-- 眼睛（按真实状态切换） -->
          <g v-if="petMood === 'sleepy'">
            <path d="M168 95 Q178 103 188 95" stroke="#1B4965" stroke-width="4.2" stroke-linecap="round" fill="none" />
            <text x="192" y="64" fill="#1B4965" font-size="18" font-weight="800">Zzz</text>
          </g>
          <g v-else-if="petMood === 'stressed'">
            <circle cx="178" cy="95" r="10.5" fill="#FFFFFF" stroke="#1B4965" stroke-width="3.5" />
            <circle cx="179" cy="95" r="4" fill="#1B4965" />
            <path d="M156 72 C156 63, 165 63, 165 72 C165 76, 160.5 80, 160.5 80 C160.5 80, 156 76, 156 72 Z" fill="#7DD3FC" stroke="#1B4965" stroke-width="2.2" />
          </g>
          <g v-else-if="petMood === 'spark'">
            <path d="M168 97 Q178 85 188 97" stroke="#1B4965" stroke-width="4.4" stroke-linecap="round" fill="none" />
            <!-- 头顶可爱小火花 -->
            <path
              d="M142 10 C148 0, 158 6, 155 19 C162 15, 166 27, 152 34 C139 34, 136 20, 142 10 Z"
              fill="#F59E0B"
              stroke="#9A3412"
              stroke-width="2.5"
              stroke-linejoin="round"
            />
            <path d="M148 18 C151 13, 155 17, 153 27 C148 29, 146 23, 148 18 Z" fill="#FEF08A" />
          </g>
          <g v-else>
            <circle cx="178" cy="95" r="10" fill="#1B4965" />
            <circle cx="181.5" cy="91" r="3.8" fill="#FFFFFF" />
            <circle cx="174.5" cy="99" r="1.8" fill="#FFFFFF" />
          </g>

          <!-- 可爱小猫嘴/微笑 -->
          <path
            v-if="petMood === 'stressed'"
            d="M190 112 Q196 107 202 112"
            stroke="#1B4965"
            stroke-width="3.4"
            stroke-linecap="round"
            fill="none"
          />
          <path
            v-else
            d="M188 109 Q195 117 201 110"
            stroke="#1B4965"
            stroke-width="3.6"
            stroke-linecap="round"
            fill="none"
          />

          <defs>
            <linearGradient id="mmWhaleGrad" x1="72" y1="36" x2="196" y2="152" gradientUnits="userSpaceOnUse">
              <stop offset="0%" stop-color="#60A5FA" />
              <stop offset="55%" stop-color="#38BDF8" />
              <stop offset="100%" stop-color="#7DD3FC" />
            </linearGradient>
            <linearGradient id="mmTailGrad" x1="24" y1="62" x2="66" y2="126" gradientUnits="userSpaceOnUse">
              <stop offset="0%" stop-color="#3B82F6" />
              <stop offset="100%" stop-color="#38BDF8" />
            </linearGradient>
          </defs>
        </svg>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { apiFetchBlob, apiRequest, getAuthToken } from '../api/client'

const PET_ENABLED_KEY = 'mindmate_pet_enabled'

const enabled = ref(localStorage.getItem(PET_ENABLED_KEY) !== 'false')
const minimized = ref(false)
const menuOpen = ref(false)
const breathing = ref(false)
const squishing = ref(false)
const busy = ref(false)
const bubbleText = ref('')
const petMood = ref('calm')
const latestBattery = ref(null)
const latestStress = ref(null)
const pokeCount = ref(0)

const pos = reactive({ x: 16, y: 420 })
const facingRight = ref(true)
const dragging = ref(false)
let dragStart = { px: 0, py: 0, ox: 0, oy: 0, moved: false }
let bubbleTimer = null
let petAudio = null
let petAudioUrl = ''

const pokeLines = [
  '咕噜～戳我圆肚皮干嘛呀！',
  '摸鱼 5 分钟也是恢复身体电量哦～',
  '写完这一小节，我就陪你伸个懒腰！',
  '再戳我就要吐大泡泡啦 🫧',
  '不管今天效率高不高，照顾好自己就已经很棒了。'
]

const defaultStatusLine = computed(() => {
  if (petMood.value === 'spark') return '今天的陪伴火花已点亮！点下面可以听语音陪伴或一起深呼吸～'
  if (petMood.value === 'stressed') return `压力均值 ${latestStress.value ?? '偏高'}，要不要跟我一起做 4 秒深呼吸？`
  if (petMood.value === 'sleepy') return `身体电量偏低（${latestBattery.value ?? '不足'}），别硬撑啦，记得早点休息。`
  if (latestBattery.value != null) return `当前身体电量 ${latestBattery.value}，随时点我聊两句或续火花～`
  return '我是你的 MindMate 大肥鱼，可以拖着我贴边走，也可以点我互动～'
})

const motionClass = computed(() => {
  if (petMood.value === 'sleepy') return 'fish-sleep-bob'
  if (petMood.value === 'stressed') return 'fish-puff-bob'
  return 'fish-normal-bob'
})

function initPosition() {
  const vw = window.innerWidth || 400
  const vh = window.innerHeight || 720
  pos.x = Math.max(12, vw - 102)
  pos.y = Math.max(88, Math.min(vh - 178, vh - 190))
  facingRight.value = false
}

function showBubble(text, autoHideMs = 5500) {
  bubbleText.value = text
  if (bubbleTimer) clearTimeout(bubbleTimer)
  if (autoHideMs > 0 && !menuOpen.value) {
    bubbleTimer = setTimeout(() => {
      if (!menuOpen.value) bubbleText.value = ''
    }, autoHideMs)
  }
}

function closeBubble() {
  menuOpen.value = false
  bubbleText.value = ''
}

function squish() {
  squishing.value = false
  requestAnimationFrame(() => {
    squishing.value = true
    setTimeout(() => {
      squishing.value = false
    }, 520)
  })
}

function onPointerDown(e) {
  dragging.value = true
  dragStart = { px: e.clientX, py: e.clientY, ox: pos.x, oy: pos.y, moved: false }
  e.currentTarget.setPointerCapture?.(e.pointerId)
}

function onPointerMove(e) {
  if (!dragging.value) return
  const dx = e.clientX - dragStart.px
  const dy = e.clientY - dragStart.py
  if (Math.abs(dx) > 5 || Math.abs(dy) > 5) {
    dragStart.moved = true
  }
  const vw = window.innerWidth || 400
  const vh = window.innerHeight || 720
  pos.x = Math.max(4, Math.min(vw - 92, dragStart.ox + dx))
  pos.y = Math.max(64, Math.min(vh - 140, dragStart.oy + dy))
}

function onPointerUp() {
  if (!dragging.value) return
  dragging.value = false
  const vw = window.innerWidth || 400
  if (dragStart.moved) {
    // 贴近左右边缘自动吸附并翻面
    if (pos.x + 44 < vw / 2) {
      pos.x = 8
      facingRight.value = true
    } else {
      pos.x = Math.max(8, vw - 96)
      facingRight.value = false
    }
  } else {
    // 单击：Q 弹互动 + 展开快捷菜单
    squish()
    pokeCount.value += 1
    menuOpen.value = !menuOpen.value
    showBubble(pokeLines[(pokeCount.value - 1) % pokeLines.length], 0)
  }
}

async function syncStatus() {
  if (!getAuthToken()) return
  try {
    const data = await apiRequest('/status/today')
    latestBattery.value = data?.latest_metric?.body_battery_current ?? null
    latestStress.value = data?.latest_metric?.stress_avg ?? null
    if (data?.spark?.lit_today) {
      petMood.value = 'spark'
    } else if (latestStress.value != null && latestStress.value >= 55) {
      petMood.value = 'stressed'
    } else if (latestBattery.value != null && latestBattery.value <= 35) {
      petMood.value = 'sleepy'
    } else if (latestBattery.value != null && latestBattery.value >= 70) {
      petMood.value = 'energetic'
    } else {
      petMood.value = 'calm'
    }
  } catch {
    // 未登录或离线时保持静默
  }
}

async function lightSparkFromPet() {
  if (!getAuthToken()) {
    showBubble('先登录或开启演示模式，就能跟我一起续火花啦～')
    return
  }
  busy.value = true
  try {
    const spark = await apiRequest('/spark/checkin', { method: 'POST' })
    petMood.value = 'spark'
    squish()
    showBubble(`火花已续上！已连续陪伴 ${spark.current_streak} 天 🔥`, 0)
  } catch (e) {
    showBubble(e.message || '点亮失败，请稍后再试')
  } finally {
    busy.value = false
  }
}

function stopPetAudio() {
  if (petAudio) {
    petAudio.pause()
    petAudio = null
  }
  if (petAudioUrl) {
    URL.revokeObjectURL(petAudioUrl)
    petAudioUrl = ''
  }
}

async function voiceCompanionFromPet() {
  if (!getAuthToken()) {
    showBubble('先登录账号，我就能调 DeepSeek 陪你说话啦～')
    return
  }
  busy.value = true
  stopPetAudio()
  try {
    const res = await apiRequest('/companion/chat', {
      method: 'POST',
      body: JSON.stringify({
        message: '戳了一下桌宠大肥鱼，给我一句贴合当前状态的轻松鼓励吧',
        history: [],
        mode: 'earphone_brief'
      })
    })
    squish()
    showBubble(res.reply, 0)
    const blob = await apiFetchBlob('/companion/tts', {
      method: 'POST',
      body: JSON.stringify({ text: res.reply })
    })
    petAudioUrl = URL.createObjectURL(blob)
    petAudio = new Audio(petAudioUrl)
    petAudio.onended = () => stopPetAudio()
    await petAudio.play().catch(() => {})
  } catch {
    showBubble('暂时没连上语音服务，先深呼吸放松一下吧～', 0)
  } finally {
    busy.value = false
  }
}

function toggleBreathing() {
  breathing.value = !breathing.value
  if (breathing.value) {
    showBubble('跟着光环慢慢来：吸气 4 秒… 呼气 4 秒… 肩膀放下来～', 0)
  } else {
    showBubble('呼～是不是松快一点啦？', 3500)
  }
}

function handleToggleEvent(ev) {
  enabled.value = Boolean(ev.detail)
}

onMounted(() => {
  initPosition()
  syncStatus()
  window.addEventListener('mindmate-pet-toggle', handleToggleEvent)
})

onBeforeUnmount(() => {
  stopPetAudio()
  if (bubbleTimer) clearTimeout(bubbleTimer)
  window.removeEventListener('mindmate-pet-toggle', handleToggleEvent)
})
</script>

<style scoped>
@keyframes mm-fish-bob {
  0%, 100% { transform: translateY(0px); }
  50% { transform: translateY(-5px); }
}
@keyframes mm-fish-sleep {
  0%, 100% { transform: translateY(2px) rotate(3deg); }
  50% { transform: translateY(6px) rotate(6deg); }
}
@keyframes mm-fish-puff {
  0%, 100% { transform: scale(1.03); }
  50% { transform: scale(1.09); }
}
@keyframes mm-fish-tail {
  0%, 100% { transform: rotate(-10deg); }
  50% { transform: rotate(12deg); }
}
@keyframes mm-fish-fin {
  0%, 100% { transform: rotate(-6deg); }
  50% { transform: rotate(14deg); }
}
@keyframes mm-fish-squish {
  0% { transform: scale(1, 1); }
  28% { transform: scale(1.18, 0.84); }
  60% { transform: scale(0.92, 1.12); }
  100% { transform: scale(1, 1); }
}
@keyframes mm-fish-bubble {
  0% { transform: translateY(0); opacity: 0; }
  25% { opacity: 0.85; }
  100% { transform: translateY(-28px); opacity: 0; }
}
.fish-normal-bob { animation: mm-fish-bob 2.8s ease-in-out infinite; }
.fish-sleep-bob { animation: mm-fish-sleep 4s ease-in-out infinite; }
.fish-puff-bob { animation: mm-fish-puff 1.6s ease-in-out infinite; }
.fish-tail { transform-origin: 56px 84px; animation: mm-fish-tail 0.9s ease-in-out infinite; }
.fish-fin { transform-origin: 118px 104px; animation: mm-fish-fin 1.2s ease-in-out infinite; }
.fish-pet-squish { animation: mm-fish-squish 0.5s cubic-bezier(0.22, 1, 0.36, 1); }
.fish-bubble { animation: mm-fish-bubble 2.4s ease-out infinite; }
</style>
