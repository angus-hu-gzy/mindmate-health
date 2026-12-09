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

      <!-- 专属金白长毛小猫透明立绘（按吸附方向自动水平翻面） -->
      <div
        class="relative cursor-grab active:cursor-grabbing"
        :class="motionClass"
        :style="{ transform: facingRight ? 'scaleX(1)' : 'scaleX(-1)' }"
      >
        <!-- 状态小挂件（浮在小猫耳尖上方） -->
        <span
          v-if="petMood === 'spark'"
          class="pointer-events-none absolute -top-3 left-1/2 -translate-x-1/2 text-base drop-shadow-sm animate-bounce"
          :style="{ transform: facingRight ? 'translateX(-50%) scaleX(1)' : 'translateX(-50%) scaleX(-1)' }"
        >
          🔥
        </span>
        <span
          v-else-if="petMood === 'sleepy'"
          class="pointer-events-none absolute -top-2 right-0 text-xs font-extrabold text-amber-800/80"
          :style="{ transform: facingRight ? 'scaleX(1)' : 'scaleX(-1)' }"
        >
          Zzz
        </span>
        <span
          v-else-if="petMood === 'stressed'"
          class="pointer-events-none absolute -top-1 right-1 text-sm"
          :style="{ transform: facingRight ? 'scaleX(1)' : 'scaleX(-1)' }"
        >
          💧
        </span>

        <img
          src="/pet-cat.png"
          alt="MindMate 陪伴小猫"
          draggable="false"
          :class="squishing ? 'fish-pet-squish' : ''"
          class="w-[92px] h-auto select-none pointer-events-none drop-shadow-[0_8px_16px_rgba(120,83,42,0.22)]"
        />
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
