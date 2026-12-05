<template>
  <section class="space-y-4">
    <!-- 1. 账号认证与数据主权 -->
    <div class="rounded-2xl bg-white p-4 shadow-sm border border-slate-100 space-y-3">
      <h2 class="text-base font-semibold">账号与数据主权</h2>
      <p class="text-xs text-slate-500">后端状态：{{ healthText }}</p>

      <div v-if="!token" class="space-y-2">
        <input
          v-model="username"
          type="text"
          placeholder="用户名（3 位以上字母/数字）"
          class="w-full rounded-xl border border-slate-200 px-3 py-2"
        />
        <input
          v-model="password"
          type="password"
          placeholder="密码（至少 6 位）"
          class="w-full rounded-xl border border-slate-200 px-3 py-2"
        />
        <div class="flex gap-2">
          <button
            @click="handleRegister"
            class="flex-1 rounded-xl bg-brand-600 text-white py-2 text-sm font-medium"
          >
            注册并初始化
          </button>
          <button
            @click="handleLogin"
            class="flex-1 rounded-xl bg-slate-800 text-white py-2 text-sm font-medium"
          >
            登录
          </button>
        </div>
      </div>

      <div v-else class="space-y-3">
        <div class="text-sm text-slate-700">
          已登录用户：<span class="font-semibold">{{ profile?.username }}</span>（{{ profile?.nickname }}）
        </div>
        <div class="flex gap-2">
          <button
            @click="handleExport"
            class="flex-1 rounded-xl bg-slate-100 text-slate-800 py-2 text-sm font-medium"
          >
            导出个人数据
          </button>
          <button
            @click="handleDeleteAccount"
            class="flex-1 rounded-xl bg-rose-50 text-rose-700 py-2 text-sm font-medium"
          >
            注销并彻底清空
          </button>
        </div>
        <button
          @click="logout"
          class="w-full rounded-xl border border-slate-200 py-2 text-xs text-slate-600"
        >
          退出登录
        </button>
      </div>
    </div>

    <!-- 2. Garmin 数据导入与演示开关（登录后可用） -->
    <div v-if="token" class="rounded-2xl bg-white p-4 shadow-sm border border-slate-100 space-y-3">
      <h3 class="text-base font-semibold">Garmin 数据导入</h3>
      <p class="text-xs text-slate-500 leading-relaxed">
        支持上传 Garmin Connect 导出的 <code>UDSFile_*.json</code>、<code>*_sleepData.json</code>、活动 <code>Activities.csv</code> 或完整 <code>.zip</code> 导出包；系统会自动校验、去重并保留来源与时间戳。
      </p>

      <input
        ref="fileInput"
        type="file"
        accept=".json,.csv,.zip"
        @change="handleFileUpload"
        class="block w-full text-xs text-slate-600 file:mr-3 file:py-2 file:px-3 file:rounded-xl file:border-0 file:bg-brand-50 file:text-brand-700 file:font-medium"
      />

      <div v-if="lastBatch" class="rounded-xl bg-slate-50 p-3 text-xs text-slate-700 space-y-1">
        <div class="font-medium">最近导入：{{ lastBatch.file_name }}（{{ lastBatch.status }}）</div>
        <div>
          总计 {{ lastBatch.total_records }} · 新增 {{ lastBatch.inserted_count }} · 更新 {{ lastBatch.updated_count }} · 跳过 {{ lastBatch.skipped_count }} · 错误 {{ lastBatch.error_count }}
        </div>
      </div>

      <div class="pt-2 border-t border-slate-100 space-y-2">
        <div class="text-xs font-medium text-slate-600">无设备体验：演示数据开关（明确标注，不混入真实基线）</div>
        <div class="flex gap-2">
          <button
            @click="handleSeedDemo"
            class="flex-1 rounded-xl bg-amber-100 text-amber-900 py-2 text-xs font-semibold"
          >
            加载 5 天演示数据
          </button>
          <button
            @click="handleClearDemo"
            class="flex-1 rounded-xl bg-slate-100 text-slate-700 py-2 text-xs font-medium"
          >
            清除演示数据
          </button>
        </div>
      </div>
    </div>

    <!-- 3. 偏好与 AI 分析授权 -->
    <div v-if="token && prefs" class="rounded-2xl bg-white p-4 shadow-sm border border-slate-100 space-y-3">
      <h3 class="text-base font-semibold">陪伴偏好与授权</h3>
      <label class="flex items-center justify-between text-sm">
        <span>允许 AI 基于健康记录生成建议</span>
        <input type="checkbox" v-model="prefs.allow_ai_analysis" @change="savePrefs" class="h-5 w-5 accent-brand-600" />
      </label>
      <label class="block space-y-1 text-xs">
        <span class="text-slate-600">陪伴沟通风格</span>
        <select
          v-model="prefs.companion_style"
          @change="savePrefs"
          class="w-full rounded-xl border border-slate-200 px-3 py-2 bg-white"
        >
          <option value="gentle_practical">温和共情 + 务实小建议</option>
          <option value="quiet_minimal">极简少打扰</option>
          <option value="playful_coach">轻松鼓励式</option>
        </select>
      </label>
      <div class="grid grid-cols-2 gap-2 text-xs">
        <label class="space-y-1 text-slate-600">静默开始
          <input v-model="prefs.quiet_hours.start" type="time" @change="savePrefs" class="w-full rounded-xl border border-slate-200 px-3 py-2" />
        </label>
        <label class="space-y-1 text-slate-600">静默结束
          <input v-model="prefs.quiet_hours.end" type="time" @change="savePrefs" class="w-full rounded-xl border border-slate-200 px-3 py-2" />
        </label>
      </div>
      <div class="space-y-1">
        <div class="text-xs text-slate-600">屏蔽不想接收的建议类型</div>
        <label v-for="category in preferenceCategories" :key="category.value" class="flex items-center gap-2 text-xs text-slate-600">
          <input v-model="prefs.muted_categories" type="checkbox" :value="category.value" @change="savePrefs" class="accent-brand-600" />
          {{ category.label }}
        </label>
      </div>
      <div class="space-y-1">
        <div class="text-xs text-slate-600">偏好的建议时长（分钟）</div>
        <div class="flex flex-wrap gap-3">
          <label v-for="duration in [5, 10, 15, 20, 30, 45, 60]" :key="duration" class="flex items-center gap-1 text-xs text-slate-600">
            <input v-model.number="prefs.preferred_durations" type="checkbox" :value="duration" @change="savePrefs" class="accent-brand-600" />
            {{ duration }}
          </label>
        </div>
      </div>
    </div>

    <p v-if="message" class="text-xs text-brand-700 text-center">{{ message }}</p>
    <p v-if="error" class="text-xs text-rose-600 text-center">{{ error }}</p>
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
  try {
    const res = await apiRequest('/auth/register', {
      method: 'POST',
      body: JSON.stringify({
        username: username.value,
        password: password.value,
        nickname: username.value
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
  try {
    const res = await apiRequest('/auth/login', {
      method: 'POST',
      body: JSON.stringify({
        username: username.value,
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

async function handleSeedDemo() {
  error.value = ''
  message.value = ''
  try {
    const res = await apiRequest('/demo/seed', { method: 'POST' })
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
    token.value = ''
    profile.value = null
    prefs.value = null
    lastBatch.value = null
    message.value = '账号、数据库记录、上传文件、缓存及个人凭据已全部删除'
  } catch (e) {
    error.value = e.message
  }
}

function logout() {
  setAuthToken('')
  token.value = ''
  profile.value = null
  prefs.value = null
  lastBatch.value = null
  message.value = '已退出登录'
}

onMounted(loadStatus)
</script>
