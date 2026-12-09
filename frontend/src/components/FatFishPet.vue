<template>
  <div v-if="enabled" class="fixed inset-0 pointer-events-none z-40">
    <!-- 收起态：贴边小猫耳拉环 -->
    <button
      v-if="minimized"
      @click="minimized = false"
      title="呼出小猫陪伴桌宠"
      class="pointer-events-auto fixed right-0 bottom-28 flex items-center gap-1.5 pl-2.5 pr-2 py-2 rounded-l-full bg-surface/95 border border-r-0 border-line shadow-float text-xs text-warm-700 font-medium hover:pr-3 transition-all"
    >
      <span class="w-2.5 h-2.5 rounded-full bg-amber-400"></span>
      <span>小猫</span>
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

      <!-- 糯米团子小橘猫 SVG（按吸附方向自动水平翻面） -->
      <div
        class="relative cursor-grab active:cursor-grabbing"
        :class="motionClass"
        :style="{ transform: facingRight ? 'scaleX(1)' : 'scaleX(-1)' }"
      >
        <svg
          :class="squishing ? 'fish-pet-squish' : ''"
          width="86"
          height="84"
          viewBox="0 0 200 195"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
          class="drop-shadow-[0_8px_14px_rgba(120,83,42,0.18)]"
        >
          <!-- 摇摇晃晃的翘尾巴 -->
          <g class="cat-tail">
            <path
              d="M52 142 C24 136, 18 104, 34 94 C44 88, 52 98, 44 108 C38 116, 44 126, 58 130"
              stroke="#F59E0B"
              stroke-width="14"
              stroke-linecap="round"
              fill="none"
            />
            <path
              d="M52 142 C24 136, 18 104, 34 94 C44 88, 52 98, 44 108"
              stroke="#451A03"
              stroke-width="3.8"
              stroke-linecap="round"
              fill="none"
            />
          </g>

          <!-- 左猫耳 -->
          <path
            d="M56 78 L46 32 C45 26, 53 23, 58 27 L90 52 Z"
            fill="#FDBA74"
            stroke="#451A03"
            stroke-width="4.2"
            stroke-linejoin="round"
          />
          <path d="M60 66 L54 39 L78 55 Z" fill="#FBCFE8" />

          <!-- 右猫耳 -->
          <path
            d="M144 78 L154 32 C155 26, 147 23, 142 27 L110 52 Z"
            fill="#FDBA74"
            stroke="#451A03"
            stroke-width="4.2"
            stroke-linejoin="round"
          />
          <path d="M140 66 L146 39 L122 55 Z" fill="#FBCFE8" />

          <!-- 圆滚滚糯米团子身体 -->
          <path
            d="M42 126 C40 76, 62 46, 100 46 C138 46, 160 76, 158 126 C157 162, 136 172, 100 172 C64 172, 43 162, 42 126 Z"
            fill="#FFFBF2"
            stroke="#451A03"
            stroke-width="4.4"
            stroke-linejoin="round"
          />

          <!-- 头顶温柔橘猫花纹 -->
          <path d="M84 48 C92 46, 108 46, 116 48 C113 62, 87 62, 84 48 Z" fill="#FDBA74" />
          <path d="M93 48 L95 61 M100 47 L100 63 M107 48 L105 61" stroke="#EA580C" stroke-width="3" stroke-linecap="round" />

          <!-- 脸颊软萌粉红腮红 -->
          <ellipse cx="66" cy="112" rx="10" ry="5.5" fill="#FDA4AF" fill-opacity="0.65" />
          <ellipse cx="134" cy="112" rx="10" ry="5.5" fill="#FDA4AF" fill-opacity="0.65" />

          <!-- 小胡须 -->
          <path d="M36 104 L52 107 M35 115 L51 114" stroke="#78350F" stroke-width="2.6" stroke-linecap="round" />
          <path d="M164 104 L148 107 M165 115 L149 114" stroke="#78350F" stroke-width="2.6" stroke-linecap="round" />

          <!-- 眼睛（随真实身心状态切换） -->
          <g v-if="petMood === 'sleepy'">
            <path d="M68 98 Q77 106 86 98" stroke="#451A03" stroke-width="3.8" stroke-linecap="round" fill="none" />
            <path d="M114 98 Q123 106 132 98" stroke="#451A03" stroke-width="3.8" stroke-linecap="round" fill="none" />
            <text x="148" y="64" fill="#78350F" font-size="16" font-weight="800">Zzz</text>
          </g>
          <g v-else-if="petMood === 'stressed'">
            <circle cx="77" cy="98" r="9" fill="#FFFFFF" stroke="#451A03" stroke-width="3.2" />
            <circle cx="78" cy="98" r="3.5" fill="#451A03" />
            <circle cx="123" cy="98" r="9" fill="#FFFFFF" stroke="#451A03" stroke-width="3.2" />
            <circle cx="122" cy="98" r="3.5" fill="#451A03" />
            <path d="M144 74 C144 66, 152 66, 152 74 C152 78, 148 81, 148 81 C148 81, 144 78, 144 74 Z" fill="#7DD3FC" stroke="#0369A1" stroke-width="2" />
          </g>
          <g v-else-if="petMood === 'spark'">
            <path d="M68 100 Q77 88 86 100" stroke="#451A03" stroke-width="4" stroke-linecap="round" fill="none" />
            <path d="M114 100 Q123 88 132 100" stroke="#451A03" stroke-width="4" stroke-linecap="round" fill="none" />
            <!-- 头顶可爱小火花 -->
            <path
              d="M95 8 C100 -1, 109 4, 106 17 C113 13, 117 25, 103 32 C90 32, 88 18, 95 8 Z"
              fill="#F59E0B"
              stroke="#9A3412"
              stroke-width="2.4"
              stroke-linejoin="round"
            />
            <path d="M100 16 C103 12, 106 15, 104 24 C100 26, 98 21, 100 16 Z" fill="#FEF08A" />
          </g>
          <g v-else>
            <circle cx="77" cy="98" r="9" fill="#292524" />
            <circle cx="80" cy="94.5" r="3.4" fill="#FFFFFF" />
            <circle cx="74" cy="101.5" r="1.5" fill="#FFFFFF" />
            <circle cx="123" cy="98" r="9" fill="#292524" />
            <circle cx="126" cy="94.5" r="3.4" fill="#FFFFFF" />
            <circle cx="120" cy="101.5" r="1.5" fill="#FFFFFF" />
          </g>

          <!-- 粉嫩小鼻子 + 可爱 ω 猫嘴 -->
          <path d="M96 108 L104 108 L100 113 Z" fill="#FB7185" />
          <path
            d="M89 116 Q94.5 122 100 116 Q105.5 122 111 116"
            stroke="#451A03"
            stroke-width="3.2"
            stroke-linecap="round"
            stroke-linejoin="round"
            fill="none"
          />

          <!-- 两只小揣手肉垫爪爪 -->
          <ellipse cx="76" cy="158" rx="14" ry="10" fill="#FFFBF2" stroke="#451A03" stroke-width="3.8" />
          <ellipse cx="124" cy="158" rx="14" ry="10" fill="#FFFBF2" stroke="#451A03" stroke-width="3.8" />
          <circle cx="76" cy="160" r="3.2" fill="#FDA4AF" />
          <circle cx="124" cy="160" r="3.2" fill="#FDA4AF" />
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
  '喵呜～别戳我软乎乎的圆肚皮！',
  '蹭蹭你～休息 5 分钟也是恢复身体电量喵～',
  '写完这一小节，本喵陪你一起伸个大懒腰！',
  '呼噜呼噜…再摸摸头我就打呼噜了 🐾',
  '不管今天效率高不高，照顾好自己就已经很棒啦喵。'
]

const defaultStatusLine = computed(() => {
  if (petMood.value === 'spark') return '喵！今天的陪伴火花已点亮，点下面可以听语音陪伴或一起深呼吸～'
  if (petMood.value === 'stressed') return `压力均值 ${latestStress.value ?? '偏高'}，要不要跟小猫一起做 4 秒深呼吸？`
  if (petMood.value === 'sleepy') return `身体电量偏低（${latestBattery.value ?? '不足'}），别硬撑啦，早点揣手手睡觉喵。`
  if (latestBattery.value != null) return `当前身体电量 ${latestBattery.value}，随时点我聊两句或续火花喵～`
  return '我是你的 MindMate 小橘猫，可以拖着我贴边走，也可以点我互动喵～'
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
.cat-tail { transform-origin: 54px 136px; animation: mm-fish-tail 1.4s ease-in-out infinite; }
.fish-tail { transform-origin: 56px 84px; animation: mm-fish-tail 0.9s ease-in-out infinite; }
.fish-fin { transform-origin: 118px 104px; animation: mm-fish-fin 1.2s ease-in-out infinite; }
.fish-pet-squish { animation: mm-fish-squish 0.5s cubic-bezier(0.22, 1, 0.36, 1); }
.fish-bubble { animation: mm-fish-bubble 2.4s ease-out infinite; }
</style>
