<template>
  <section class="space-y-4">
    <div class="rounded-2xl bg-white p-4 shadow-sm border border-slate-100 space-y-3">
      <h2 class="text-base font-semibold">账号与数据主权（阶段 1 可用）</h2>
      <p class="text-xs text-slate-500">
        后端状态：{{ healthText }}
      </p>

      <div v-if="!token" class="space-y-2">
        <input
          v-model="username"
          type="text"
          placeholder="用户名"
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
            导出我的数据
          </button>
          <button
            @click="handleDeleteAccount"
            class="flex-1 rounded-xl bg-rose-50 text-rose-700 py-2 text-sm font-medium"
          >
            注销并清空全部数据
          </button>
        </div>
        <button
          @click="logout"
          class="w-full rounded-xl border border-slate-200 py-2 text-xs text-slate-600"
        >
          退出登录
        </button>
      </div>

      <p v-if="message" class="text-xs text-brand-700">{{ message }}</p>
      <p v-if="error" class="text-xs text-rose-600">{{ error }}</p>
    </div>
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
const message = ref('')
const error = ref('')

async function loadStatus() {
  try {
    const h = await apiRequest('/healthz')
    healthText.value = `${h.status} (${h.database})`
  } catch (e) {
    healthText.value = `连接失败: ${e.message}`
  }

  if (token.value) {
    try {
      profile.value = await apiRequest('/me')
    } catch {
      setAuthToken('')
      token.value = ''
    }
  }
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
    profile.value = res.user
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
    profile.value = res.user
    message.value = '登录成功'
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
    message.value = '账号、数据库记录、上传文件、缓存及个人凭据已全部删除'
  } catch (e) {
    error.value = e.message
  }
}

function logout() {
  setAuthToken('')
  token.value = ''
  profile.value = null
  message.value = '已退出登录'
}

onMounted(loadStatus)
</script>
