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

    <!-- 散步/跟随留下的淡出小猫爪印轨迹 -->
    <span
      v-for="paw in pawPrints"
      :key="paw.id"
      class="pointer-events-none fixed text-xs cat-paw-fade z-30"
      :style="{
        left: `${paw.x}px`,
        top: `${paw.y}px`,
        transform: `rotate(${paw.rot}deg)`
      }"
    >
      🐾
    </span>

    <!-- 展开态：支持散步/跟随/待命、拖拽吸附、分部位戳戳与摸头、投喂冻干、滚轮缩放 -->
    <div
      v-if="!minimized"
      ref="petRef"
      class="pointer-events-auto fixed select-none touch-none"
      :style="{
        left: `${pos.x}px`,
        top: `${pos.y}px`,
        transition: dragging || moveMode === 'follow' ? 'none' : 'left 1.15s ease-in-out, top 1.15s ease-in-out'
      }"
      @pointerdown="onPointerDown"
      @pointermove="onPointerMove"
      @pointerup="onPointerUp"
      @pointercancel="onPointerUp"
      @wheel.prevent="onWheelZoom"
      @contextmenu.prevent="menuOpen = !menuOpen"
    >
      <!-- 台词、心声与快捷动作指令气泡 -->
      <div
        v-if="bubbleText || thoughtText || menuOpen"
        class="absolute bottom-full mb-2 w-60 rounded-2xl bg-surface/95 backdrop-blur border border-line shadow-float p-3 space-y-2 text-xs"
        :class="facingRight ? 'left-0' : 'right-0'"
        @pointerdown.stop
      >
        <div class="flex items-start justify-between gap-2">
          <div class="space-y-1 min-w-0">
            <p class="text-ink leading-relaxed">{{ bubbleText || defaultStatusLine }}</p>
            <p v-if="thoughtText" class="text-[11px] italic text-ink-subtle leading-snug">
              （{{ thoughtText }}）
            </p>
          </div>
          <button
            @click="closeBubble"
            class="text-ink-subtle hover:text-ink text-[11px] shrink-0"
            aria-label="关闭气泡"
          >
            ✕
          </button>
        </div>

        <div v-if="menuOpen" class="pt-2 border-t border-line/70 space-y-2">
          <!-- 行为模式切换（仿大肥鱼：原地待命 / 自由散步 / 跟随鼠标） -->
          <div class="grid grid-cols-3 gap-1 bg-canvas p-0.5 rounded-xl border border-line/70">
            <button
              v-for="m in modeOptions"
              :key="m.value"
              @click="setMoveMode(m.value)"
              class="py-1 rounded-lg text-[11px] font-medium transition"
              :class="moveMode === m.value ? 'bg-surface text-brand-700 shadow-soft' : 'text-ink-muted hover:text-ink'"
            >
              {{ m.label }}
            </button>
          </div>

          <!-- 快捷动作指令 -->
          <div class="grid grid-cols-2 gap-1.5">
            <button
              @click="feedSnack"
              class="px-2 py-1.5 rounded-xl bg-amber-50 border border-amber-200/70 text-amber-800 font-medium hover:bg-amber-100 transition"
            >
              投喂冻干 🐟
            </button>
            <button
              @click="lightSparkFromPet"
              :disabled="busy"
              class="px-2 py-1.5 rounded-xl bg-warm-50 border border-warm-100 text-warm-700 font-medium hover:bg-warm-100 transition disabled:opacity-50"
            >
              点亮火花 🔥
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
          </div>

          <div class="flex items-center justify-between text-[10px] text-ink-subtle pt-0.5">
            <span>滚轮调大小 ({{ Math.round(scale * 100) }}%)</span>
            <button
              @click="minimized = true; menuOpen = false"
              class="hover:text-ink underline"
            >
              躲到侧边
            </button>
          </div>
        </div>
      </div>

      <!-- 呼吸减压光环 -->
      <div
        v-if="breathing"
        class="pointer-events-none absolute -inset-4 rounded-full border-2 border-brand-500/60 bg-brand-500/10 animate-ping"
        style="animation-duration: 3.6s"
      ></div>

      <!-- 飘浮特效层（摸头爱心 / 投喂冻干飞入） -->
      <span
        v-for="fx in floatingEffects"
        :key="fx.id"
        class="pointer-events-none absolute left-1/2 -top-2 text-base z-30"
        :class="fx.kind === 'snack' ? 'cat-snack-drop' : 'cat-heart-rise'"
        :style="{ marginLeft: `${fx.offsetX}px` }"
      >
        {{ fx.emoji }}
      </span>

      <!-- 专属金白长毛小猫透明立绘 -->
      <div
        class="relative cursor-grab active:cursor-grabbing origin-bottom"
        :class="motionClass"
        :style="{ transform: `scale(${scale}) scaleX(${facingRight ? 1 : -1})` }"
      >
        <!-- 状态小挂件 -->
        <span
          v-if="petMood === 'spark'"
          class="pointer-events-none absolute -top-3 left-1/2 text-base drop-shadow-sm animate-bounce"
          :style="{ transform: `translateX(-50%) scaleX(${facingRight ? 1 : -1})` }"
        >
          🔥
        </span>
        <span
          v-else-if="petMood === 'sleepy'"
          class="pointer-events-none absolute -top-2 right-0 text-xs font-extrabold text-amber-800/80"
          :style="{ transform: `scaleX(${facingRight ? 1 : -1})` }"
        >
          Zzz
        </span>
        <span
          v-else-if="petMood === 'stressed'"
          class="pointer-events-none absolute -top-1 right-1 text-sm"
          :style="{ transform: `scaleX(${facingRight ? 1 : -1})` }"
        >
          💧
        </span>

        <img
          src="/pet-cat.png"
          alt="MindMate 陪伴小猫"
          draggable="false"
          :class="actionAnimClass"
          class="w-[92px] h-auto select-none pointer-events-none drop-shadow-[0_8px_16px_rgba(120,83,42,0.22)]"
        />

        <!-- 脚底同步动态阴影（迈步跳起时缩小，落地时变宽） -->
        <div
          class="mx-auto -mt-1.5 h-2 rounded-full bg-amber-950/15 blur-[2px] transition-all"
          :class="isWalking ? 'w-11 cat-shadow-step' : 'w-14'"
        ></div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { apiFetchBlob, apiRequest, getAuthToken } from '../api/client'

const PET_ENABLED_KEY = 'mindmate_pet_enabled'

const modeOptions = [
  { value: 'rest', label: '待命' },
  { value: 'wander', label: '散步' },
  { value: 'follow', label: '跟鼠标' }
]

const enabled = ref(localStorage.getItem(PET_ENABLED_KEY) !== 'false')
const minimized = ref(false)
const menuOpen = ref(false)
const breathing = ref(false)
const busy = ref(false)
const bubbleText = ref('')
const thoughtText = ref('')
const petMood = ref('calm')
const moveMode = ref('rest')
const isWalking = ref(false)
const actionAnim = ref('') // 'petpet' | 'squish' | 'chew' | ''
const scale = ref(1.0)

const latestBattery = ref(null)
const latestStress = ref(null)
const pokeCount = ref(0)
const floatingEffects = ref([])
const pawPrints = ref([])

const pos = reactive({ x: 16, y: 420 })
const facingRight = ref(true)
const dragging = ref(false)
let dragStart = { px: 0, py: 0, ox: 0, oy: 0, moved: false, relY: 0.5 }
let bubbleTimer = null
let animTimer = null
let wanderTimer = null
let walkStopTimer = null
let pawTimer = null
let followRaf = null
let pointerTarget = { x: 0, y: 0, active: false }
let fxSeq = 0
let lastPawAt = 0
let petAudio = null
let petAudioUrl = ''

const petpetLines = [
  { text: '呼噜呼噜～摸头好舒服喵！', thought: '耳朵悄悄飞机耳中…' },
  { text: '再多揉两下，今天的疲惫都揉散啦～', thought: '电量 +1，心情 +1' },
  { text: '蹭蹭你的手心，继续按自己节奏来就好喵。', thought: '其实很喜欢被主人摸头' }
]

const pokeChainLines = [
  { text: '喵呜～别戳我软乎乎的白围脖！', thought: '刚舔整齐的毛毛乱了' },
  { text: '又戳？摸鱼 5 分钟也是恢复身体电量哦～', thought: '暗中观察主人有没有喝水…' },
  { text: '三连戳触发！写完这一小节一起伸个懒腰吧！', thought: '再戳就要举起小肉垫反击了' },
  { text: '好吧好吧给你戳，照顾好自己就已经很棒了喵。', thought: '主人今天也很努力呀' }
]

const defaultStatusLine = computed(() => {
  if (petMood.value === 'spark') return '喵！今天的陪伴火花已点亮，右键或点我可以散步、投喂或听语音陪伴～'
  if (petMood.value === 'stressed') return `压力均值 ${latestStress.value ?? '偏高'}，要不要跟小猫一起做 4 秒深呼吸？`
  if (petMood.value === 'sleepy') return `身体电量偏低（${latestBattery.value ?? '不足'}），别硬撑啦，早点揣手手睡觉喵。`
  if (latestBattery.value != null) return `当前身体电量 ${latestBattery.value}，摸头、戳肚皮或右键切散步模式都可以喵～`
  return '我是你的 MindMate 小猫，摸头会撒娇、右键可切散步/跟鼠标模式喵～'
})

const motionClass = computed(() => {
  if (isWalking.value) return 'cat-trot-gait'
  if (petMood.value === 'sleepy') return 'fish-sleep-bob'
  if (petMood.value === 'stressed') return 'fish-puff-bob'
  return 'fish-normal-bob'
})

const actionAnimClass = computed(() => {
  if (actionAnim.value === 'petpet') return 'cat-petpet'
  if (actionAnim.value === 'chew') return 'cat-chew'
  if (actionAnim.value === 'squish') return 'fish-pet-squish'
  return ''
})

function spawnEffect(emoji, kind = 'heart', count = 1) {
  for (let i = 0; i < count; i++) {
    const id = ++fxSeq
    const offsetX = Math.round((Math.random() - 0.5) * 44)
    floatingEffects.value.push({ id, emoji, kind, offsetX })
    setTimeout(() => {
      floatingEffects.value = floatingEffects.value.filter((f) => f.id !== id)
    }, 950)
  }
}

function playAction(name, durationMs = 600) {
  if (animTimer) clearTimeout(animTimer)
  actionAnim.value = ''
  requestAnimationFrame(() => {
    actionAnim.value = name
    animTimer = setTimeout(() => {
      actionAnim.value = ''
    }, durationMs)
  })
}

function initPosition() {
  const vw = window.innerWidth || 400
  const vh = window.innerHeight || 720
  pos.x = Math.max(12, vw - 108)
  pos.y = Math.max(88, Math.min(vh - 180, vh - 196))
  facingRight.value = false
}

function showBubble(text, thought = '', autoHideMs = 5500) {
  bubbleText.value = text
  thoughtText.value = thought
  if (bubbleTimer) clearTimeout(bubbleTimer)
  if (autoHideMs > 0 && !menuOpen.value) {
    bubbleTimer = setTimeout(() => {
      if (!menuOpen.value) {
        bubbleText.value = ''
        thoughtText.value = ''
      }
    }, autoHideMs)
  }
}

function closeBubble() {
  menuOpen.value = false
  bubbleText.value = ''
  thoughtText.value = ''
}

function spawnPawPrint() {
  const now = Date.now()
  if (now - lastPawAt < 280) return
  lastPawAt = now
  const id = ++fxSeq
  const rot = (facingRight.value ? 18 : -18) + Math.round((Math.random() - 0.5) * 20)
  pawPrints.value.push({
    id,
    x: Math.round(pos.x + 36 + (Math.random() - 0.5) * 14),
    y: Math.round(pos.y + 82 + (Math.random() - 0.5) * 8),
    rot
  })
  setTimeout(() => {
    pawPrints.value = pawPrints.value.filter((p) => p.id !== id)
  }, 1100)
}

function stopMovementLoops() {
  isWalking.value = false
  if (wanderTimer) {
    clearInterval(wanderTimer)
    wanderTimer = null
  }
  if (walkStopTimer) {
    clearTimeout(walkStopTimer)
    walkStopTimer = null
  }
  if (pawTimer) {
    clearInterval(pawTimer)
    pawTimer = null
  }
  if (followRaf) {
    cancelAnimationFrame(followRaf)
    followRaf = null
  }
}

function doOneWanderStep() {
  if (dragging.value || menuOpen.value || breathing.value || minimized.value) return
  const vw = window.innerWidth || 400
  const vh = window.innerHeight || 720
  const stepX = (Math.random() > 0.5 ? 1 : -1) * (80 + Math.random() * 110)
  const stepY = (Math.random() - 0.5) * 60
  const nextX = Math.max(10, Math.min(vw - 104, pos.x + stepX))
  const nextY = Math.max(76, Math.min(vh - 148, pos.y + stepY))
  facingRight.value = nextX >= pos.x
  isWalking.value = true
  pos.x = nextX
  pos.y = nextY
  spawnPawPrint()
  if (pawTimer) clearInterval(pawTimer)
  pawTimer = setInterval(() => {
    if (isWalking.value) spawnPawPrint()
  }, 300)
  if (walkStopTimer) clearTimeout(walkStopTimer)
  walkStopTimer = setTimeout(() => {
    isWalking.value = false
    if (pawTimer) {
      clearInterval(pawTimer)
      pawTimer = null
    }
  }, 1180)
}

function startWanderLoop() {
  stopMovementLoops()
  doOneWanderStep()
  wanderTimer = setInterval(doOneWanderStep, 3000)
}

function startFollowLoop() {
  stopMovementLoops()
  const tick = () => {
    if (moveMode.value !== 'follow') return
    if (!dragging.value && !menuOpen.value && !minimized.value && pointerTarget.active) {
      const targetX = pointerTarget.x - 46
      const targetY = pointerTarget.y - 46
      const dx = targetX - pos.x
      const dy = targetY - pos.y
      const dist = Math.hypot(dx, dy)
      if (dist > 72) {
        isWalking.value = true
        const speed = Math.min(4.4, dist * 0.048)
        pos.x += (dx / dist) * speed
        pos.y += (dy / dist) * speed
        facingRight.value = dx >= 0
        spawnPawPrint()
      } else {
        isWalking.value = false
      }
    } else {
      isWalking.value = false
    }
    followRaf = requestAnimationFrame(tick)
  }
  followRaf = requestAnimationFrame(tick)
}

function setMoveMode(mode) {
  moveMode.value = mode
  if (mode === 'wander') {
    startWanderLoop()
    showBubble('开启自由散步模式！本喵去巡逻一下屏幕喵～', '左看看，右看看', 3200)
  } else if (mode === 'follow') {
    startFollowLoop()
    showBubble('开启跟随鼠标模式！你去哪我跟到哪（不挡你点按钮哦）', '粘人模式启动', 3200)
  } else {
    stopMovementLoops()
    showBubble('切回原地待命，乖乖在角落陪你～', '揣手手休息', 2800)
  }
}

function feedSnack() {
  playAction('chew', 950)
  spawnEffect('🐟', 'snack', 1)
  setTimeout(() => spawnEffect('💗', 'heart', 2), 380)
  showBubble('啊呜啊呜～冻干小鱼太香啦！谢谢主人投喂喵！', '幸福值 +10，精神满满', 0)
}

function onWheelZoom(e) {
  const delta = e.deltaY < 0 ? 0.08 : -0.08
  scale.value = Math.round(Math.max(0.75, Math.min(1.45, scale.value + delta)) * 100) / 100
}

function onPointerDown(e) {
  if (e.button === 2) return
  dragging.value = true
  const rect = e.currentTarget.getBoundingClientRect()
  const relY = rect.height > 0 ? (e.clientY - rect.top) / rect.height : 0.5
  dragStart = { px: e.clientX, py: e.clientY, ox: pos.x, oy: pos.y, moved: false, relY }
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
  pos.x = Math.max(4, Math.min(vw - 96, dragStart.ox + dx))
  pos.y = Math.max(64, Math.min(vh - 140, dragStart.oy + dy))
}

function onPointerUp() {
  if (!dragging.value) return
  dragging.value = false
  const vw = window.innerWidth || 400
  if (dragStart.moved) {
    if (moveMode.value === 'rest') {
      if (pos.x + 46 < vw / 2) {
        pos.x = 8
        facingRight.value = true
      } else {
        pos.x = Math.max(8, vw - 100)
        facingRight.value = false
      }
    }
  } else {
    // 分部位互动：上半区摸头 petpet，下半区戳肚子触发戳戳链
    pokeCount.value += 1
    menuOpen.value = !menuOpen.value
    if (dragStart.relY < 0.48) {
      playAction('petpet', 620)
      spawnEffect('💗', 'heart', 2)
      const pick = petpetLines[(pokeCount.value - 1) % petpetLines.length]
      showBubble(pick.text, pick.thought, 0)
    } else {
      playAction('squish', 520)
      const pick = pokeChainLines[(pokeCount.value - 1) % pokeChainLines.length]
      showBubble(pick.text, pick.thought, 0)
    }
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
    // 忽略未登录状态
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
    playAction('petpet', 650)
    spawnEffect('🔥', 'heart', 2)
    showBubble(`火花已续上！已连续陪伴 ${spark.current_streak} 天 🔥`, '今天也有好好照顾自己', 0)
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
        message: '摸了一下桌宠小猫，给我一句贴合当前状态的轻松鼓励吧',
        history: [],
        mode: 'earphone_brief'
      })
    })
    playAction('squish', 520)
    showBubble(res.reply, '已结合你的近期状态生成', 0)
    const blob = await apiFetchBlob('/companion/tts', {
      method: 'POST',
      body: JSON.stringify({ text: res.reply })
    })
    petAudioUrl = URL.createObjectURL(blob)
    petAudio = new Audio(petAudioUrl)
    petAudio.onended = () => stopPetAudio()
    await petAudio.play().catch(() => {})
  } catch {
    showBubble('暂时没连上语音服务，先深呼吸放松一下吧～', '', 0)
  } finally {
    busy.value = false
  }
}

function toggleBreathing() {
  breathing.value = !breathing.value
  if (breathing.value) {
    showBubble('跟着光环慢慢来：吸气 4 秒… 呼气 4 秒… 肩膀放下来～', '呼噜呼噜同步呼吸中', 0)
  } else {
    showBubble('呼～是不是松快一点啦？', '', 3500)
  }
}

function handleToggleEvent(ev) {
  enabled.value = Boolean(ev.detail)
}

function handleWindowPointerMove(e) {
  pointerTarget = { x: e.clientX, y: e.clientY, active: true }
}

onMounted(() => {
  initPosition()
  syncStatus()
  window.addEventListener('mindmate-pet-toggle', handleToggleEvent)
  window.addEventListener('pointermove', handleWindowPointerMove, { passive: true })
})

onBeforeUnmount(() => {
  stopMovementLoops()
  stopPetAudio()
  if (bubbleTimer) clearTimeout(bubbleTimer)
  if (animTimer) clearTimeout(animTimer)
  window.removeEventListener('mindmate-pet-toggle', handleToggleEvent)
  window.removeEventListener('pointermove', handleWindowPointerMove)
})
</script>

<style scoped>
@keyframes mm-fish-bob {
  0%, 100% { transform: translateY(0px); }
  50% { transform: translateY(-4px); }
}
@keyframes mm-cat-trot {
  0%   { transform: translateY(0px) rotate(-6deg) scale(1.04, 0.96); }
  25%  { transform: translateY(-10px) rotate(0deg) scale(0.97, 1.05); }
  50%  { transform: translateY(0px) rotate(6deg) scale(1.04, 0.96); }
  75%  { transform: translateY(-10px) rotate(0deg) scale(0.97, 1.05); }
  100% { transform: translateY(0px) rotate(-6deg) scale(1.04, 0.96); }
}
@keyframes mm-shadow-step {
  0%, 50%, 100% { transform: scaleX(1.1); opacity: 0.3; }
  25%, 75% { transform: scaleX(0.72); opacity: 0.14; }
}
@keyframes mm-paw-fade {
  0% { opacity: 0.7; transform: scale(0.9); }
  100% { opacity: 0; transform: scale(0.65) translateY(-4px); }
}
@keyframes mm-fish-sleep {
  0%, 100% { transform: translateY(2px) rotate(2deg); }
  50% { transform: translateY(5px) rotate(4deg); }
}
@keyframes mm-fish-puff {
  0%, 100% { transform: scale(1.02); }
  50% { transform: scale(1.07); }
}
@keyframes mm-fish-squish {
  0% { transform: scale(1, 1); }
  28% { transform: scale(1.16, 0.85); }
  60% { transform: scale(0.93, 1.1); }
  100% { transform: scale(1, 1); }
}
@keyframes mm-cat-petpet {
  0%, 100% { transform: scale(1, 1); }
  25% { transform: scale(1.14, 0.84) translateY(5px); }
  50% { transform: scale(0.96, 1.05) translateY(-1px); }
  75% { transform: scale(1.12, 0.86) translateY(4px); }
}
@keyframes mm-cat-chew {
  0%, 100% { transform: scale(1, 1) rotate(0deg); }
  20% { transform: scale(1.08, 0.92) rotate(-4deg); }
  40% { transform: scale(0.95, 1.06) rotate(4deg); }
  60% { transform: scale(1.07, 0.93) rotate(-3deg); }
  80% { transform: scale(0.97, 1.04) rotate(3deg); }
}
@keyframes mm-heart-rise {
  0% { transform: translate(-50%, 6px) scale(0.7); opacity: 0; }
  25% { opacity: 1; }
  100% { transform: translate(-50%, -36px) scale(1.15); opacity: 0; }
}
@keyframes mm-snack-drop {
  0% { transform: translate(-50%, -34px) scale(1.1) rotate(-18deg); opacity: 0; }
  25% { opacity: 1; }
  100% { transform: translate(-50%, 24px) scale(0.45) rotate(12deg); opacity: 0; }
}
.fish-normal-bob { animation: mm-fish-bob 2.8s ease-in-out infinite; }
.cat-trot-gait { animation: mm-cat-trot 0.56s ease-in-out infinite; }
.cat-shadow-step { animation: mm-shadow-step 0.56s ease-in-out infinite; }
.cat-paw-fade { animation: mm-paw-fade 1.1s ease-out forwards; }
.fish-sleep-bob { animation: mm-fish-sleep 4s ease-in-out infinite; }
.fish-puff-bob { animation: mm-fish-puff 1.6s ease-in-out infinite; }
.fish-pet-squish { animation: mm-fish-squish 0.5s cubic-bezier(0.22, 1, 0.36, 1); }
.cat-petpet { animation: mm-cat-petpet 0.62s ease-in-out; }
.cat-chew { animation: mm-cat-chew 0.9s ease-in-out; }
.cat-heart-rise { animation: mm-heart-rise 0.9s ease-out forwards; }
.cat-snack-drop { animation: mm-snack-drop 0.65s ease-in forwards; }
</style>
