<template>
  <section class="space-y-5">
    <!-- 1. 账号认证与数据主权 -->
    <div class="rounded-3xl bg-surface p-5 shadow-soft border border-line space-y-4">
      <div class="flex items-center justify-between">
        <h2 class="text-lg font-semibold tracking-tight text-ink">账号与数据主权</h2>
        <span class="text-[11px] px-2.5 py-0.5 rounded-full bg-canvas text-ink-muted">
          {{ healthText }}
        </span>
      </div>

      <div v-if="!token" class="space-y-2.5">
        <input
          v-model="username"
          type="text"
          placeholder="用户名（3 位以上字母/数字）"
          class="w-full rounded-2xl border border-line bg-canvas/60 px-3.5 py-2.5 text-sm text-ink focus:outline-none focus:border-brand-500 focus:bg-surface"
        />
        <input
          v-model="password"
          type="password"
          placeholder="密码（至少 6 位）"
          class="w-full rounded-2xl border border-line bg-canvas/60 px-3.5 py-2.5 text-sm text-ink focus:outline-none focus:border-brand-500 focus:bg-surface"
        />
        <div class="flex gap-2 pt-1">
          <button
            @click="handleRegister"
            class="flex-1 rounded-2xl bg-brand-600 text-white py-2.5 text-sm font-medium hover:bg-brand-700 transition"
          >
            注册并初始化
          </button>
          <button
            @click="handleLogin"
            class="flex-1 rounded-2xl bg-slate-900 text-white py-2.5 text-sm font-medium hover:bg-slate-800 transition"
          >
            登录
          </button>
        </div>
      </div>

      <div v-else class="space-y-3">
        <div class="rounded-2xl bg-canvas px-4 py-3 flex items-center justify-between">
          <div>
            <div class="text-sm font-semibold text-ink">{{ profile?.nickname || profile?.username }}</div>
            <div class="text-xs text-ink-muted">@{{ profile?.username }}</div>
          </div>
          <button
            @click="logout"
            class="text-xs px-3 py-1.5 rounded-full bg-surface border border-line text-ink-muted hover:text-ink transition"
          >
            退出登录
          </button>
        </div>
        <div class="flex gap-2">
          <button
            @click="handleExport"
            class="flex-1 rounded-2xl bg-canvas border border-line text-ink py-2.5 text-xs font-medium hover:bg-line/40 transition"
          >
            导出个人数据
          </button>
          <button
            @click="handleDeleteAccount"
            class="flex-1 rounded-2xl bg-rose-50 text-rose-700 py-2.5 text-xs font-medium hover:bg-rose-100 transition"
          >
            注销并彻底清空
          </button>
        </div>
      </div>
    </div>

    <!-- 2. Garmin 数据导入与演示开关（登录后可用） -->
    <div v-if="token" class="rounded-3xl bg-surface p-5 shadow-soft border border-line space-y-4">
      <div>
        <h3 class="text-base font-semibold text-ink">Garmin 数据导入</h3>
        <p class="mt-1 text-xs text-ink-muted leading-relaxed">
          支持上传 Garmin Connect 导出的 <code>UDSFile_*.json</code>、<code>*_sleepData.json</code>、活动 <code>Activities.csv</code> 或完整 <code>.zip</code> 导出包；系统自动校验、去重并保留来源与时间戳。
        </p>
      </div>

      <input
        ref="fileInput"
        type="file"
        accept=".json,.csv,.zip"
        @change="handleFileUpload"
        class="block w-full text-xs text-ink-muted file:mr-3 file:py-2 file:px-3.5 file:rounded-xl file:border-0 file:bg-brand-50 file:text-brand-700 file:font-medium hover:file:bg-brand-100"
      />

      <div v-if="lastBatch" class="rounded-2xl bg-canvas p-3.5 text-xs text-ink-muted space-y-1 tabular-nums">
        <div class="font-medium text-ink">最近导入：{{ lastBatch.file_name }}（{{ lastBatch.status }}）</div>
        <div>
          总计 {{ lastBatch.total_records }} · 新增 {{ lastBatch.inserted_count }} · 更新 {{ lastBatch.updated_count }} · 跳过 {{ lastBatch.skipped_count }} · 错误 {{ lastBatch.error_count }}
        </div>
      </div>

      <div class="pt-3 border-t border-line/80 space-y-2.5">
        <div class="text-xs font-medium text-ink-muted">无设备体验：双剧本演示预设（明确标注 is_demo=True，不混入真实基线）</div>
        <div class="grid grid-cols-2 gap-2">
          <button
            @click="handleSeedDemo('exam_burnout')"
            class="rounded-2xl bg-amber-50 border border-amber-300/60 text-amber-900 py-2.5 px-2 text-xs font-semibold hover:bg-amber-100/80 transition"
          >
            期末连熬报警（7天）
          </button>
          <button
            @click="handleSeedDemo('recovery_progress')"
            class="rounded-2xl bg-brand-50 border border-brand-200 text-brand-700 py-2.5 px-2 text-xs font-semibold hover:bg-brand-100 transition"
          >
            微行动回升（14天）
          </button>
        </div>
        <div class="flex gap-2">
          <button
            @click="handleSeedDemo('default')"
            class="flex-1 rounded-2xl bg-warm-100 border border-warm-600/20 text-warm-700 py-2 text-xs font-medium hover:bg-warm-100/80 transition"
          >
            默认 5 天演示
          </button>
          <button
            @click="handleClearDemo"
            class="flex-1 rounded-2xl bg-canvas border border-line text-ink-muted py-2 text-xs font-medium hover:text-ink transition"
          >
            清除演示数据
          </button>
        </div>
      </div>
    </div>

    <!-- 3. 偏好与 AI 分析授权 -->
    <div v-if="token && prefs" class="rounded-3xl bg-surface p-5 shadow-soft border border-line space-y-4">
      <h3 class="text-base font-semibold text-ink">陪伴偏好与授权</h3>

      <label class="flex items-center justify-between text-sm text-ink rounded-2xl bg-canvas px-4 py-3">
        <span>允许 AI 基于健康记录生成建议</span>
        <input type="checkbox" v-model="prefs.allow_ai_analysis" @change="savePrefs" class="h-5 w-5 accent-brand-600" />
      </label>

      <label class="flex items-center justify-between text-sm text-ink rounded-2xl bg-canvas px-4 py-3">
        <span>显示悬浮陪伴桌宠（小橘猫）</span>
        <input type="checkbox" v-model="petEnabled" @change="togglePet" class="h-5 w-5 accent-brand-600" />
      </label>

      <label class="block space-y-1.5 text-xs">
        <span class="text-ink-muted font-medium">陪伴沟通风格</span>
        <select
          v-model="prefs.companion_style"
          @change="savePrefs"
          class="w-full rounded-2xl border border-line px-3.5 py-2.5 bg-canvas/60 text-sm text-ink"
        >
          <option value="gentle_practical">温和共情 + 务实小建议</option>
          <option value="quiet_minimal">极简少打扰</option>
          <option value="playful_coach">轻松鼓励式</option>
        </select>
      </label>

      <div class="grid grid-cols-2 gap-2.5 text-xs">
        <label class="space-y-1.5 text-ink-muted">
          <span>静默开始</span>
          <input v-model="prefs.quiet_hours.start" type="time" @change="savePrefs" class="w-full rounded-2xl border border-line bg-canvas/60 px-3 py-2 text-ink tabular-nums" />
        </label>
        <label class="space-y-1.5 text-ink-muted">
          <span>静默结束</span>
          <input v-model="prefs.quiet_hours.end" type="time" @change="savePrefs" class="w-full rounded-2xl border border-line bg-canvas/60 px-3 py-2 text-ink tabular-nums" />
        </label>
      </div>

      <div class="space-y-2">
        <div class="text-xs font-medium text-ink-muted">屏蔽不想接收的建议类型</div>
        <div class="flex flex-wrap gap-2">
          <label
            v-for="category in preferenceCategories"
            :key="category.value"
            class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs cursor-pointer transition"
            :class="prefs.muted_categories.includes(category.value) ? 'bg-brand-700 text-white border border-brand-700' : 'bg-canvas border border-line text-ink-muted'"
          >
            <input v-model="prefs.muted_categories" type="checkbox" :value="category.value" @change="savePrefs" class="sr-only" />
            {{ category.label }}
          </label>
        </div>
      </div>

      <div class="space-y-2">
        <div class="text-xs font-medium text-ink-muted">偏好的建议时长（分钟）</div>
        <div class="flex flex-wrap gap-2">
          <label
            v-for="duration in [5, 10, 15, 20, 30, 45, 60]"
            :key="duration"
            class="inline-flex items-center justify-center min-w-[44px] px-3 py-1.5 rounded-full text-xs font-medium tabular-nums cursor-pointer transition"
            :class="prefs.preferred_durations.includes(duration) ? 'bg-brand-600 text-white border border-brand-600' : 'bg-canvas border border-line text-ink-muted'"
          >
            <input v-model.number="prefs.preferred_durations" type="checkbox" :value="duration" @change="savePrefs" class="sr-only" />
            {{ duration }}
          </label>
        </div>
      </div>
    </div>

    <p v-if="message" class="text-xs text-brand-700 text-center font-medium">{{ message }}</p>
    <p v-if="error" class="text-xs text-rose-700 text-center">{{ error }}</p>
  </section>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { apiRequest, getAuthToken, setAuthToken } from '../api/client'

const healthText = ref('检查中...')
const token = ref(getAuthToken())
const username = ref('')
const password = ref('')
const profile = ref(null)
const prefs = ref(null)
const lastBatch = ref(null)
const fileInput = ref(null)
const message = ref('')
const error = ref('')
const petEnabled = ref(localStorage.getItem('mindmate_pet_enabled') !== 'false')

function togglePet() {
  localStorage.setItem('mindmate_pet_enabled', petEnabled.value ? 'true' : 'false')
  window.dispatchEvent(new CustomEvent('mindmate-pet-toggle', { detail: petEnabled.value }))
  message.value = petEnabled.value ? '已开启悬浮桌宠小橘猫' : '已隐藏悬浮桌宠小橘猫'
}
const preferenceCategories = [
  { value: 'rest', label: '休息' },
  { value: 'movement', label: '轻量活动' },
  { value: 'study_break', label: '学习间歇' },
  { value: 'social', label: '社交' },
  { value: 'self_checkin', label: '主观打卡' },
  { value: 'creative', label: '兴趣与创作' }
]

async function loadAuthenticatedData() {
  if (!token.value) return
  try {
    profile.value = await apiRequest('/me')
    prefs.value = await apiRequest('/me/preferences')
    const batches = await apiRequest('/garmin/batches')
    lastBatch.value = batches[0] || null
  } catch {
    setAuthToken('')
    token.value = ''
  }
}

async function loadStatus() {
  try {
    const h = await apiRequest('/healthz')
    healthText.value = `${h.status} (${h.database})`
  } catch (e) {
    healthText.value = `连接失败: ${e.message}`
  }
  await loadAuthenticatedData()
}

async function handleRegister() {
  error.value = ''
  message.value = ''
  const cleanUser = username.value.trim()
  if (!/^[a-zA-Z0-9_.-]{3,64}$/.test(cleanUser)) {
    error.value = '用户名需为 3～64 位英文字母、数字或 _ . -（暂不支持中文或空格）'
    return
  }
  if (!password.value || password.value.length < 6) {
    error.value = '密码长度至少为 6 位'
    return
  }
  try {
    const res = await apiRequest('/auth/register', {
      method: 'POST',
      body: JSON.stringify({
        username: cleanUser,
        password: password.value,
        nickname: cleanUser
      })
    })
    setAuthToken(res.access_token)
    token.value = res.access_token
    await loadAuthenticatedData()
    message.value = '注册并初始化成功'
  } catch (e) {
    error.value = e.message
  }
}

async function handleLogin() {
  error.value = ''
  message.value = ''
  const cleanUser = username.value.trim()
  if (!cleanUser || !password.value) {
    error.value = '请先输入用户名和密码'
    return
  }
  try {
    const res = await apiRequest('/auth/login', {
      method: 'POST',
      body: JSON.stringify({
        username: cleanUser,
        password: password.value
      })
    })
    setAuthToken(res.access_token)
    token.value = res.access_token
    await loadAuthenticatedData()
    message.value = '登录成功'
  } catch (e) {
    error.value = e.message
  }
}

async function handleFileUpload(event) {
  const file = event.target.files?.[0]
  if (!file) return
  error.value = ''
  message.value = ''
  try {
    const formData = new FormData()
    formData.append('file', file)
    lastBatch.value = await apiRequest('/garmin/import-file', {
      method: 'POST',
      body: formData
    })
    message.value = `导入完成：新增 ${lastBatch.value.inserted_count}，更新 ${lastBatch.value.updated_count}，跳过 ${lastBatch.value.skipped_count}`
  } catch (e) {
    error.value = e.message
  } finally {
    if (fileInput.value) fileInput.value.value = ''
  }
}

async function handleSeedDemo(scenario = 'default') {
  error.value = ''
  message.value = ''
  try {
    const res = await apiRequest('/demo/seed', {
      method: 'POST',
      body: JSON.stringify({ scenario })
    })
    try {
      sessionStorage.setItem('mindmate_demo_scenario', scenario)
    } catch {
      // ignore storage errors
    }
    window.dispatchEvent(new CustomEvent('mindmate-status-updated'))
    message.value = res.message
  } catch (e) {
    error.value = e.message
  }
}

async function handleClearDemo() {
  error.value = ''
  message.value = ''
  try {
    const res = await apiRequest('/demo/clear', { method: 'DELETE' })
    try {
      sessionStorage.removeItem('mindmate_demo_scenario')
    } catch {
      // ignore storage errors
    }
    window.dispatchEvent(new CustomEvent('mindmate-status-updated'))
    message.value = `已清除演示数据（指标 ${res.deleted_metrics} 条，活动 ${res.deleted_activities} 条）`
  } catch (e) {
    error.value = e.message
  }
}

async function savePrefs() {
  if (!prefs.value) return
  error.value = ''
  try {
    prefs.value = await apiRequest('/me/preferences', {
      method: 'PUT',
      body: JSON.stringify({
        companion_style: prefs.value.companion_style,
        allow_ai_analysis: prefs.value.allow_ai_analysis,
        quiet_hours: prefs.value.quiet_hours,
        muted_categories: prefs.value.muted_categories,
        preferred_durations: prefs.value.preferred_durations
      })
    })
    message.value = '偏好设置已保存'
  } catch (e) {
    error.value = e.message
  }
}

async function handleExport() {
  error.value = ''
  try {
    const data = await apiRequest('/me/export')
    const blob = new Blob([JSON.stringify(data, null, 2)], {
      type: 'application/json'
    })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `mindmate-export-${profile.value?.username || 'user'}.json`
    a.click()
    URL.revokeObjectURL(url)
    message.value = '个人数据已导出'
  } catch (e) {
    error.value = e.message
  }
}

async function handleDeleteAccount() {
  error.value = ''
  try {
    await apiRequest('/me', { method: 'DELETE' })
    setAuthToken('')
    clearLocalChatCache()
    token.value = ''
    profile.value = null
    prefs.value = null
    lastBatch.value = null
    message.value = '账号、数据库记录、上传文件、缓存及个人凭据已全部删除'
  } catch (e) {
    error.value = e.message
  }
}

function clearLocalChatCache() {
  try {
    sessionStorage.removeItem('mindmate_demo_scenario')
    Object.keys(localStorage)
      .filter((k) => k.startsWith('mindmate_chat_'))
      .forEach((k) => localStorage.removeItem(k))
  } catch {
    // ignore
  }
}

function logout() {
  setAuthToken('')
  clearLocalChatCache()
  token.value = ''
  profile.value = null
  prefs.value = null
  lastBatch.value = null
  message.value = '已退出登录'
}

onMounted(loadStatus)
</script>
