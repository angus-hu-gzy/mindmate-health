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
      :style="{ left: `${paw.x}px`, top: `${paw.y}px`, transform: `rotate(${paw.rot}deg)` }"
    >
      🐾
    </span>

    <!-- 点击局部涟漪反馈（移植自 pet_motion.py DUR["RIPPLE"]=320ms） -->
    <span
      v-for="rip in ripples"
      :key="rip.id"
      class="pointer-events-none fixed w-10 h-10 -ml-5 -mt-5 rounded-full border-2 border-amber-400/80 cat-ripple z-50"
      :style="{ left: `${rip.x}px`, top: `${rip.y}px` }"
    ></span>

    <!-- 展开态：60fps 物理引擎驱动（甩抛重力反弹 + 位移耦合步态 + 自主待机微动作） -->
    <div
      v-if="!minimized"
      ref="petRef"
      class="pointer-events-auto fixed select-none touch-none"
      :style="{
        left: '0px',
        top: '0px',
        transform: `translate3d(${pos.x.toFixed(1)}px, ${pos.y.toFixed(1)}px, 0)`,
        willChange: 'transform'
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
        class="absolute bottom-full mb-2 w-60 rounded-2xl bg-surface/95 backdrop-blur border border-line shadow-float p-3 space-y-2 text-xs cat-bubble-in"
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
            <span>可甩抛弹跳 · 滚轮缩放 {{ Math.round(scale * 100) }}%</span>
            <button @click="minimized = true; menuOpen = false" class="hover:text-ink underline">
              收起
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

      <!-- 飘浮特效层（爱心 / 冻干 / 火花） -->
      <span
        v-for="fx in floatingEffects"
        :key="fx.id"
        class="pointer-events-none absolute left-1/2 -top-2 text-base z-30"
        :class="fx.kind === 'snack' ? 'cat-snack-drop' : 'cat-heart-rise'"
        :style="{ marginLeft: `${fx.offsetX}px` }"
      >
        {{ fx.emoji }}
      </span>

      <!-- 小猫实时变形容器（体积守恒压扁 + 速度倾角 + 迈步起伏 + 水平翻面） -->
      <div
        class="relative cursor-grab active:cursor-grabbing origin-bottom"
        :style="{ transform: bodyTransform }"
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
          v-if="!isWalking"
          src="/pet-cat.png"
          alt="MindMate 陪伴小猫"
          draggable="false"
          :class="[actionAnimClass, 'h-[90px] w-auto']"
          class="select-none pointer-events-none drop-shadow-[0_8px_16px_rgba(120,83,42,0.22)]"
        />
        <!-- 行走态：6 图层 60fps 分件骨骼动画（尾巴 + 四条腿交替迈步） -->
        <div
          v-else
          :class="actionAnimClass"
          class="relative h-[90px] w-[110px] select-none pointer-events-none drop-shadow-[0_8px_16px_rgba(120,83,42,0.22)]"
        >
          <img src="/pet-parts/tail.png" alt="" draggable="false" class="absolute inset-0 w-full h-full object-contain" :style="rigStyles.tail" />
          <img src="/pet-parts/leg-rb.png" alt="" draggable="false" class="absolute inset-0 w-full h-full object-contain" :style="rigStyles.legRb" />
          <img src="/pet-parts/leg-rf.png" alt="" draggable="false" class="absolute inset-0 w-full h-full object-contain" :style="rigStyles.legRf" />
          <img src="/pet-parts/body.png" alt="MindMate 陪伴小猫" draggable="false" class="absolute inset-0 w-full h-full object-contain" :style="rigStyles.body" />
          <img src="/pet-parts/leg-lb.png" alt="" draggable="false" class="absolute inset-0 w-full h-full object-contain" :style="rigStyles.legLb" />
          <img src="/pet-parts/leg-lf.png" alt="" draggable="false" class="absolute inset-0 w-full h-full object-contain" :style="rigStyles.legLf" />
        </div>
      </div>

      <!-- 脚底物理阴影（随高度与跳跃实时缩放淡化） -->
      <div
        class="mx-auto -mt-1.5 h-2 rounded-full bg-amber-950/20 blur-[2px]"
        :style="{
          width: `${Math.round(56 * shadowScale)}px`,
          opacity: shadowOpacity
        }"
      ></div>
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { apiFetchBlob, apiRequest, getAuthToken } from '../api/client'

// ---- 物理与动效常量（参考 daifeiyu-desktop-pet pet_physics.py / pet_wander.py / pet_motion.py）----
const PET_ENABLED_KEY = 'mindmate_pet_enabled'
const PET_W = 92
const PET_H = 98
const GRAVITY = 1400.0
const RESTITUTION = 0.72
const GROUND_FRICTION = 2.6
const VELOCITY_THRESHOLD = 460.0
const PAUSE_THRESHOLD_MS = 150
const SAMPLE_WINDOW_MS = 180
const BOUNCE_DURATION_MS = 220
const BOUNCE_C1 = 1.70158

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
const actionAnim = ref('') // 'petpet' | 'chew' | 'stretch' | ''
const scale = ref(1.0)

const latestBattery = ref(null)
const latestStress = ref(null)
const pokeCount = ref(0)
const floatingEffects = ref([])
const pawPrints = ref([])
const ripples = ref([])

// 实时位置与物理变换状态（60fps RAF 驱动）
const pos = reactive({ x: 16, y: 420 })
const facingRight = ref(true)
const dragging = ref(false)
const flying = ref(false)
const isWalking = ref(false)
const rig = reactive({ phase: 0 })
const rigStyles = computed(() => {
  const s = Math.sin(rig.phase)
  const c = Math.cos(rig.phase)
  const lfAng = s * 17.5
  const lfLift = Math.max(0, -c) * -1.4
  const rfAng = 8.0 - s * 16.5
  const rfLift = Math.max(0, c) * -1.4
  const lbAng = -2.0 - s * 15.0
  const lbLift = Math.max(0, c) * -1.2
  const rbAng = 6.0 + s * 15.5
  const rbLift = Math.max(0, -c) * -1.2
  const tailAng = s * 6.5
  const bodyDy = -Math.abs(s) * 0.9

  return {
    tail: {
      transformOrigin: '20.8% 42.0%',
      transform: `rotate(${tailAng.toFixed(1)}deg)`
    },
    legRb: {
      transformOrigin: '34.4% 75.3%',
      transform: `translateY(${rbLift.toFixed(1)}px) rotate(${rbAng.toFixed(1)}deg)`
    },
    legRf: {
      transformOrigin: '73.2% 72.7%',
      transform: `translateY(${rfLift.toFixed(1)}px) rotate(${rfAng.toFixed(1)}deg)`
    },
    body: {
      transform: `translateY(${bodyDy.toFixed(1)}px)`
    },
    legLb: {
      transformOrigin: '17.5% 74.7%',
      transform: `translateY(${lbLift.toFixed(1)}px) rotate(${lbAng.toFixed(1)}deg)`
    },
    legLf: {
      transformOrigin: '58.5% 74.0%',
      transform: `translateY(${lfLift.toFixed(1)}px) rotate(${lfAng.toFixed(1)}deg)`
    }
  }
})
const dyn = reactive({
  scaleX: 1,
  scaleY: 1,
  offsetY: 0,
  tiltDeg: 0
})

let vx = 0
let vy = 0
let dragSamples = []
let dragStart = { px: 0, py: 0, ox: 0, oy: 0, moved: false, relY: 0.5 }
let pointerTarget = { x: 0, y: 0, active: false }
let wanderTarget = null
let walkPhase = 0
let idlePhase = 0
let nextIdleActionAt = Date.now() + 9000
let nextWanderPickAt = 0
let bounceState = null // { startMs, minScaleY }
let lastFrameMs = 0
let mainRaf = null
let bubbleTimer = null
let animTimer = null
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

const idleMicroThoughts = [
  { text: '伸个大大的懒腰喵～', thought: '久坐记得活动一下肩膀', anim: 'stretch' },
  { text: '盯——你在认真学习吗？', thought: '悄悄瞄了一眼你的鼠标', anim: '' },
  { text: '呼噜…喝口水休息 30 秒吧～', thought: '温水补电中', anim: '' }
]

const defaultStatusLine = computed(() => {
  if (petMood.value === 'spark') return '喵！今天的陪伴火花已点亮，快甩我一下试试弹跳物理，或点我切散步模式～'
  if (petMood.value === 'stressed') return `压力均值 ${latestStress.value ?? '偏高'}，要不要跟小猫一起做 4 秒深呼吸？`
  if (petMood.value === 'sleepy') return `身体电量偏低（${latestBattery.value ?? '不足'}），别硬撑啦，早点揣手手睡觉喵。`
  if (latestBattery.value != null) return `当前身体电量 ${latestBattery.value}，可以甩抛弹跳、摸头、喂冻干或切散步模式喵～`
  return '我是你的 MindMate 小猫，快试试甩抛弹跳、摸头、喂冻干或切散步模式喵～'
})

const bodyTransform = computed(() => {
  const sx = (facingRight.value ? 1 : -1) * scale.value * dyn.scaleX
  const sy = scale.value * dyn.scaleY
  return `translateY(${dyn.offsetY.toFixed(1)}px) rotate(${dyn.tiltDeg.toFixed(1)}deg) scale(${sx.toFixed(3)}, ${sy.toFixed(3)})`
})

const shadowScale = computed(() => {
  const heightFactor = Math.max(0.55, 1 + dyn.offsetY / 45)
  return Math.min(1.25, heightFactor * dyn.scaleX)
})

const shadowOpacity = computed(() => {
  if (flying.value || dragging.value) return 0.12
  return Math.max(0.14, 0.32 + dyn.offsetY / 70)
})

const actionAnimClass = computed(() => {
  if (actionAnim.value === 'petpet') return 'cat-petpet'
  if (actionAnim.value === 'chew') return 'cat-chew'
  if (actionAnim.value === 'stretch') return 'cat-stretch'
  return ''
})

function bounds() {
  const vw = window.innerWidth || 400
  const vh = window.innerHeight || 720
  return {
    minX: 8,
    maxX: Math.max(12, vw - PET_W - 8),
    minY: 64,
    maxY: Math.max(80, vh - PET_H - 88) // 留出底部导航栏空间作为“地面”，避免遮挡底栏图标
  }
}

function initPosition() {
  const b = bounds()
  pos.x = b.maxX
  pos.y = b.maxY
  facingRight.value = false
}

function spawnRipple(x, y) {
  const id = ++fxSeq
  ripples.value.push({ id, x, y })
  setTimeout(() => {
    ripples.value = ripples.value.filter((r) => r.id !== id)
  }, 340)
}

function spawnEffect(emoji, kind = 'heart', count = 1) {
  for (let i = 0; i < count; i++) {
    const id = ++fxSeq
    const offsetX = Math.round((Math.random() - 0.5) * 44)
    floatingEffects.value.push({ id, emoji, kind, offsetX })
    setTimeout(() => {
      floatingEffects.value = floatingEffects.value.filter((f) => f.id !== id)
    }, 900)
  }
}

function spawnPawPrint() {
  const now = Date.now()
  if (now - lastPawAt < 420) return
  lastPawAt = now
  const id = ++fxSeq
  const rot = (facingRight.value ? 18 : -18) + Math.round((Math.random() - 0.5) * 18)
  pawPrints.value.push({
    id,
    x: Math.round(pos.x + 36 + (Math.random() - 0.5) * 12),
    y: Math.round(pos.y + 84 + (Math.random() - 0.5) * 6),
    rot
  })
  setTimeout(() => {
    pawPrints.value = pawPrints.value.filter((p) => p.id !== id)
  }, 1100)
}

function triggerLandingBounce(impactSpeed) {
  const ratio = Math.min(1, Math.max(0, (impactSpeed - 240) / 1100))
  const minScaleY = 0.84 - ratio * 0.26 // 轻落 0.84，重砸压扁到 0.58
  bounceState = { startMs: performance.now(), minScaleY }
}

function playAction(name, durationMs = 650) {
  if (animTimer) clearTimeout(animTimer)
  actionAnim.value = ''
  requestAnimationFrame(() => {
    actionAnim.value = name
    animTimer = setTimeout(() => {
      actionAnim.value = ''
    }, durationMs)
  })
}

function showBubble(text, thought = '', autoHideMs = 5000) {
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

// ---- 60fps 主物理与行为循环 ----
function stepEngine(nowMs) {
  if (!lastFrameMs) lastFrameMs = nowMs
  const dt = Math.min(0.05, Math.max(0.001, (nowMs - lastFrameMs) / 1000))
  lastFrameMs = nowMs

  if (!minimized.value && enabled.value) {
    const b = bounds()
    let targetScaleY = 1
    let targetOffsetY = 0
    let targetTilt = 0
    let walkingNow = false

    if (dragging.value) {
      // 拎起来时微微拉长并随拖动速度轻轻摇晃
      const last = dragSamples[dragSamples.length - 1]
      const prev = dragSamples[Math.max(0, dragSamples.length - 3)]
      const dragVx = last && prev && last.t > prev.t ? (last.x - prev.x) / ((last.t - prev.t) / 1000) : 0
      targetScaleY = 1.07
      targetTilt = Math.max(-16, Math.min(16, dragVx * 0.014))
    } else if (flying.value) {
      // 甩抛物理：重力 + 四壁反弹 + 地面摩擦（移植自 pet_physics.py）
      vy += GRAVITY * dt
      pos.x += vx * dt
      pos.y += vy * dt

      if (pos.x <= b.minX) {
        pos.x = b.minX
        vx = Math.abs(vx) * RESTITUTION
        facingRight.value = true
      } else if (pos.x >= b.maxX) {
        pos.x = b.maxX
        vx = -Math.abs(vx) * RESTITUTION
        facingRight.value = false
      }

      if (pos.y <= b.minY) {
        pos.y = b.minY
        vy = Math.abs(vy) * RESTITUTION
      } else if (pos.y >= b.maxY) {
        const impact = Math.abs(vy)
        pos.y = b.maxY
        if (impact > 220) {
          vy = -impact * RESTITUTION
          triggerLandingBounce(impact)
        } else {
          vy = 0
          vx *= Math.exp(-GROUND_FRICTION * dt * 4)
        }
      }

      targetTilt = Math.max(-22, Math.min(22, vx * 0.018))
      if (pos.y >= b.maxY - 1 && Math.abs(vy) < 40 && Math.abs(vx) < 25) {
        flying.value = false
        vx = 0
        vy = 0
        triggerLandingBounce(360)
      }
    } else if (moveMode.value === 'follow' && !menuOpen.value && pointerTarget.active) {
      // 跟随鼠标：dt 归一化位移耦合步态 + 距离滞回 + 水平方向死区
      const tx = Math.max(b.minX, Math.min(b.maxX, pointerTarget.x - PET_W / 2))
      const ty = Math.max(b.minY, Math.min(b.maxY, pointerTarget.y - PET_H / 2))
      const dx = tx - pos.x
      const dy = ty - pos.y
      const dist = Math.hypot(dx, dy)
      const keepWalking = isWalking.value ? dist > 68 : dist > 92
      if (keepWalking) {
        walkingNow = true
        const speed = Math.min(210, Math.max(85, dist * 2.1))
        const move = Math.min(dist - 64, speed * dt)
        pos.x += (dx / dist) * move
        pos.y += (dy / dist) * move
        if (Math.abs(dx) > 14) facingRight.value = dx > 0
        walkPhase += move * 0.085
        const stride = Math.abs(Math.sin(walkPhase))
        targetOffsetY = -stride * 2.2
        targetScaleY = 0.988 + stride * 0.024
        targetTilt = Math.sin(walkPhase) * 1.4
        spawnPawPrint()
      }
    } else if (moveMode.value === 'wander' && !menuOpen.value && !breathing.value) {
      // 自由散步：到达目标后停顿 2.2~4s 再选新目标，走动时自动切侧面走路图
      const now = Date.now()
      if (!wanderTarget && now >= nextWanderPickAt) {
        wanderTarget = {
          x: b.minX + Math.random() * (b.maxX - b.minX),
          y: Math.max(b.minY + 40, b.maxY - Math.random() * 140)
        }
      }
      if (wanderTarget) {
        const dx = wanderTarget.x - pos.x
        const dy = wanderTarget.y - pos.y
        const dist = Math.hypot(dx, dy)
        if (dist > 8) {
          walkingNow = true
          const speed = Math.min(115, Math.max(58, dist * 1.4))
          const move = Math.min(dist, speed * dt)
          pos.x += (dx / dist) * move
          pos.y += (dy / dist) * move
          if (Math.abs(dx) > 14) facingRight.value = dx > 0
          walkPhase += move * 0.095
          const stride = Math.abs(Math.sin(walkPhase))
          targetOffsetY = -stride * 2.0
          targetScaleY = 0.99 + stride * 0.02
          targetTilt = Math.sin(walkPhase) * 1.3
          spawnPawPrint()
        } else {
          wanderTarget = null
          nextWanderPickAt = now + 2200 + Math.random() * 2000
          triggerLandingBounce(260)
        }
      }
    } else {
      // 待命自然呼吸 + 偶尔好奇转头看光标 + 定时自主微动作
      idlePhase += dt * (petMood.value === 'sleepy' ? 1.5 : 2.3)
      targetScaleY = 1 + Math.sin(idlePhase) * 0.025
      targetOffsetY = Math.sin(idlePhase) * -1.8
      if (pointerTarget.active && !menuOpen.value && petMood.value !== 'sleepy') {
        const lookRight = pointerTarget.x > pos.x + PET_W / 2
        if (Math.abs(pointerTarget.x - (pos.x + PET_W / 2)) > 90) {
          facingRight.value = lookRight
        }
      }
      const now = Date.now()
      if (!menuOpen.value && !bubbleText.value && !breathing.value && now >= nextIdleActionAt) {
        nextIdleActionAt = now + 11000 + Math.random() * 7000
        const pick = idleMicroThoughts[Math.floor(Math.random() * idleMicroThoughts.length)]
        if (pick.anim) playAction(pick.anim, 900)
        else triggerLandingBounce(300)
        showBubble(pick.text, pick.thought, 3800)
      }
    }

    // 叠加落地 Q 弹曲线（前 45% ease-in 压扁，后 55% easeOutBack 回弹至 1.12）
    if (bounceState) {
      const t = (nowMs - bounceState.startMs) / BOUNCE_DURATION_MS
      if (t >= 1) {
        bounceState = null
      } else if (t < 0.45) {
        const p = t / 0.45
        targetScaleY = 1 - (1 - bounceState.minScaleY) * (p * p)
      } else {
        const p = (t - 0.45) / 0.55
        const inv = p - 1
        const back = 1 + (BOUNCE_C1 + 1) * inv * inv * inv + BOUNCE_C1 * inv * inv
        targetScaleY = bounceState.minScaleY + (1 - bounceState.minScaleY) * back
      }
    }

    isWalking.value = walkingNow
    if (walkingNow) {
      rig.phase = walkPhase
    } else {
      walkPhase = 0
      rig.phase = 0
    }

    // 体积守恒（scaleX * scaleY ≈ 1）+ 帧率无关指数平滑
    const clampedY = Math.max(0.58, Math.min(1.16, targetScaleY))
    const clampedX = Math.max(0.84, Math.min(1.38, 1 / Math.sqrt(clampedY)))
    const alpha = 1 - Math.exp(-15 * dt)
    const alphaTilt = 1 - Math.exp(-12 * dt)
    dyn.scaleY += (clampedY - dyn.scaleY) * alpha
    dyn.scaleX += (clampedX - dyn.scaleX) * alpha
    dyn.offsetY += (targetOffsetY - dyn.offsetY) * alpha
    dyn.tiltDeg += (targetTilt - dyn.tiltDeg) * alphaTilt
  }

  mainRaf = requestAnimationFrame(stepEngine)
}

function estimateThrowVelocity() {
  if (dragSamples.length < 2) return { vx: 0, vy: 0 }
  const now = performance.now()
  const recent = dragSamples.filter((s) => now - s.t <= SAMPLE_WINDOW_MS)
  if (recent.length < 2) return { vx: 0, vy: 0 }
  // 松手前停顿超过 150ms = 温柔放下，不甩飞
  if (now - recent[recent.length - 1].t > PAUSE_THRESHOLD_MS) return { vx: 0, vy: 0 }
  const first = recent[0]
  const last = recent[recent.length - 1]
  const dt = (last.t - first.t) / 1000
  if (dt < 0.012) return { vx: 0, vy: 0 }
  const rawVx = (last.x - first.x) / dt
  const rawVy = (last.y - first.y) / dt
  const speed = Math.hypot(rawVx, rawVy)
  if (speed < VELOCITY_THRESHOLD) return { vx: 0, vy: 0 }
  const cap = 2200
  const capped = cap * (1 - Math.exp(-speed / cap))
  const ratio = capped / speed
  return { vx: rawVx * ratio, vy: rawVy * ratio }
}

function setMoveMode(mode) {
  moveMode.value = mode
  flying.value = false
  wanderTarget = null
  nextWanderPickAt = Date.now() + 200
  if (mode === 'wander') {
    showBubble('开启自由散步！本喵去巡逻一下屏幕喵～', '左看看，右看看', 2800)
  } else if (mode === 'follow') {
    showBubble('开启跟鼠标模式！你去哪我跟到哪（保持距离不挡点击）', '粘人模式启动', 2800)
  } else {
    showBubble('切回原地待命，乖乖在角落陪你～', '揣手手休息', 2400)
  }
}

function feedSnack() {
  playAction('chew', 950)
  spawnEffect('🐟', 'snack', 1)
  setTimeout(() => spawnEffect('💗', 'heart', 2), 360)
  showBubble('啊呜啊呜～冻干小鱼太香啦！谢谢主人投喂喵！', '幸福值 +10，精神满满', 0)
}

function onWheelZoom(e) {
  const delta = e.deltaY < 0 ? 0.08 : -0.08
  scale.value = Math.round(Math.max(0.75, Math.min(1.45, scale.value + delta)) * 100) / 100
}

function onPointerDown(e) {
  if (e.button === 2) return
  dragging.value = true
  flying.value = false
  vx = 0
  vy = 0
  const rect = e.currentTarget.getBoundingClientRect()
  const relY = rect.height > 0 ? (e.clientY - rect.top) / rect.height : 0.5
  dragStart = { px: e.clientX, py: e.clientY, ox: pos.x, oy: pos.y, moved: false, relY }
  dragSamples = [{ t: performance.now(), x: pos.x, y: pos.y }]
  e.currentTarget.setPointerCapture?.(e.pointerId)
}

function onPointerMove(e) {
  if (!dragging.value) return
  const dx = e.clientX - dragStart.px
  const dy = e.clientY - dragStart.py
  if (Math.abs(dx) > 5 || Math.abs(dy) > 5) dragStart.moved = true
  const b = bounds()
  pos.x = Math.max(b.minX, Math.min(b.maxX, dragStart.ox + dx))
  pos.y = Math.max(b.minY, Math.min(b.maxY, dragStart.oy + dy))
  const now = performance.now()
  dragSamples.push({ t: now, x: pos.x, y: pos.y })
  if (dragSamples.length > 16) dragSamples.shift()
}

function onPointerUp(e) {
  if (!dragging.value) return
  dragging.value = false
  if (dragStart.moved) {
    const est = estimateThrowVelocity()
    if (est.vx !== 0 || est.vy !== 0) {
      vx = est.vx
      vy = est.vy
      flying.value = true
      facingRight.value = vx >= 0
      showBubble('哇呀呀飞起来啦喵——！', '开启弹性抛物线', 2000)
    } else {
      triggerLandingBounce(320)
    }
  } else {
    // 局部涟漪 + 分部位互动
    spawnRipple(e.clientX, e.clientY)
    pokeCount.value += 1
    menuOpen.value = !menuOpen.value
    if (dragStart.relY < 0.48) {
      playAction('petpet', 620)
      spawnEffect('💗', 'heart', 2)
      const pick = petpetLines[(pokeCount.value - 1) % petpetLines.length]
      showBubble(pick.text, pick.thought, 0)
    } else {
      triggerLandingBounce(480)
      const pick = pokeChainLines[(pokeCount.value - 1) % pokeChainLines.length]
      showBubble(pick.text, pick.thought, 0)
    }
  }
}

async function syncStatus() {
  if (!getAuthToken()) return
  try {
    let wantDemo = false
    try {
      wantDemo = Boolean(sessionStorage.getItem('mindmate_demo_scenario'))
    } catch {
      wantDemo = false
    }
    const data = await apiRequest(wantDemo ? '/status/today?prefer_demo=true' : '/status/today')
    latestBattery.value = data?.latest_metric?.body_battery_current ?? null
    latestStress.value = data?.latest_metric?.stress_avg ?? null
    if (data?.spark?.lit_today) petMood.value = 'spark'
    else if (latestStress.value != null && latestStress.value >= 55) petMood.value = 'stressed'
    else if (latestBattery.value != null && latestBattery.value <= 35) petMood.value = 'sleepy'
    else if (latestBattery.value != null && latestBattery.value >= 70) petMood.value = 'energetic'
    else petMood.value = 'calm'
  } catch {
    // 未登录静默忽略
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
    triggerLandingBounce(420)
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
    showBubble('呼～是不是松快一点啦？', '', 3200)
  }
}

function handleToggleEvent(ev) {
  enabled.value = Boolean(ev.detail)
}

function handleStatusUpdated() {
  syncStatus()
}

function handleAgentEvent(ev) {
  const rec = ev.detail?.recommendation
  const trace = rec?.agent_trace
  if (!trace) return
  if (minimized.value) minimized.value = false
  const hint = trace.intervention?.pet_mood_hint
  if (hint) petMood.value = hint
  triggerLandingBounce(460)
  const fxEmoji = trace.perception?.alert_level === 'burnout_alert'
    ? '💧'
    : trace.intervention?.style_tag === '中式轻养生'
      ? '🌿'
      : '🎧'
  spawnEffect(fxEmoji, 'heart', 2)
  const bubble = trace.intervention?.pet_bubble || '收到新的状态提醒，先照顾好自己喵～'
  const thought = trace.perception?.headline || ''
  showBubble(bubble, thought, 9000)
}

function handleWindowPointerMove(e) {
  pointerTarget = { x: e.clientX, y: e.clientY, active: true }
}

onMounted(() => {
  ;[
    '/pet-cat.png',
    '/pet-parts/tail.png',
    '/pet-parts/leg-rb.png',
    '/pet-parts/leg-rf.png',
    '/pet-parts/body.png',
    '/pet-parts/leg-lb.png',
    '/pet-parts/leg-lf.png'
  ].forEach((src) => {
    const img = new Image()
    img.src = src
  })
  initPosition()
  syncStatus()
  mainRaf = requestAnimationFrame(stepEngine)
  window.addEventListener('mindmate-pet-toggle', handleToggleEvent)
  window.addEventListener('mindmate-status-updated', handleStatusUpdated)
  window.addEventListener('mindmate-agent-event', handleAgentEvent)
  window.addEventListener('pointermove', handleWindowPointerMove, { passive: true })
})

onBeforeUnmount(() => {
  if (mainRaf) cancelAnimationFrame(mainRaf)
  stopPetAudio()
  if (bubbleTimer) clearTimeout(bubbleTimer)
  if (animTimer) clearTimeout(animTimer)
  window.removeEventListener('mindmate-pet-toggle', handleToggleEvent)
  window.removeEventListener('mindmate-status-updated', handleStatusUpdated)
  window.removeEventListener('mindmate-agent-event', handleAgentEvent)
  window.removeEventListener('pointermove', handleWindowPointerMove)
})
</script>

<style scoped>
@keyframes mm-bubble-in {
  0% { opacity: 0; transform: translateY(6px) scale(0.95); }
  100% { opacity: 1; transform: translateY(0) scale(1); }
}
@keyframes mm-ripple {
  0% { transform: scale(0.35); opacity: 0.85; }
  100% { transform: scale(1.9); opacity: 0; }
}
@keyframes mm-cat-petpet {
  0%, 100% { transform: scale(1, 1); }
  25% { transform: scale(1.14, 0.83) translateY(5px); }
  50% { transform: scale(0.96, 1.06) translateY(-1px); }
  75% { transform: scale(1.12, 0.85) translateY(4px); }
}
@keyframes mm-cat-chew {
  0%, 100% { transform: scale(1, 1) rotate(0deg); }
  20% { transform: scale(1.08, 0.92) rotate(-4deg); }
  40% { transform: scale(0.95, 1.06) rotate(4deg); }
  60% { transform: scale(1.07, 0.93) rotate(-3deg); }
  80% { transform: scale(0.97, 1.04) rotate(3deg); }
}
@keyframes mm-cat-stretch {
  0%, 100% { transform: scale(1, 1); }
  45% { transform: scale(1.18, 0.86) translateY(4px); }
  75% { transform: scale(0.94, 1.09) translateY(-3px); }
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
@keyframes mm-paw-fade {
  0% { opacity: 0.72; transform: scale(0.92); }
  100% { opacity: 0; transform: scale(0.6) translateY(-4px); }
}
.cat-bubble-in { animation: mm-bubble-in 0.18s ease-out; }
.cat-ripple { animation: mm-ripple 0.32s cubic-bezier(0.16, 1, 0.3, 1) forwards; }
.cat-petpet { animation: mm-cat-petpet 0.62s ease-in-out; }
.cat-chew { animation: mm-cat-chew 0.9s ease-in-out; }
.cat-stretch { animation: mm-cat-stretch 0.9s ease-in-out; }
.cat-heart-rise { animation: mm-heart-rise 0.75s ease-out forwards; }
.cat-snack-drop { animation: mm-snack-drop 0.65s ease-in forwards; }
.cat-paw-fade { animation: mm-paw-fade 1.1s ease-out forwards; }
</style>
