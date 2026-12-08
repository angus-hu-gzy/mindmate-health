<template>
  <section class="space-y-4">
    <!-- 未登录引导 -->
    <div
      v-if="!isLoggedIn"
      class="rounded-2xl bg-white p-5 shadow-sm border border-slate-100 space-y-3"
    >
      <h2 class="text-base font-semibold">兴趣探索与亲和度演化</h2>
      <p class="text-sm text-slate-600">
        登录后可添加你感兴趣的活动，记录每次体验的快乐感与投入感，系统会根据反馈动态演化亲和度排序与下次推荐。
      </p>
      <RouterLink
        to="/"
        class="inline-block rounded-xl bg-brand-600 text-white px-4 py-2 text-sm font-medium"
      >
        返回首页登录 / 一键体验
      </RouterLink>
    </div>

    <template v-else>
      <!-- 1. 动态推荐卡 -->
      <div class="rounded-2xl bg-white p-4 shadow-sm border border-slate-100 space-y-3">
        <div class="flex items-center justify-between">
          <div>
            <h2 class="text-base font-semibold">此刻值得尝试</h2>
            <p class="text-xs text-slate-500 mt-0.5">
              {{ suggestionData?.context_note || '根据你的兴趣反馈与近期状态动态生成' }}
            </p>
          </div>
          <button
            @click="loadAll"
            class="text-xs text-brand-700 hover:underline shrink-0"
          >
            刷新
          </button>
        </div>

        <div
          v-if="suggestionData?.suggestions?.length"
          class="space-y-2.5"
        >
          <div
            v-for="item in suggestionData.suggestions"
            :key="`${item.kind}-${item.name}`"
            class="rounded-xl bg-slate-50 p-3 border border-slate-100 space-y-1.5"
          >
            <div class="flex items-center justify-between gap-2">
              <div class="flex items-center gap-2 min-w-0">
                <span
                  class="px-2 py-0.5 rounded-full text-[11px] font-medium shrink-0"
                  :class="kindBadgeClass(item.kind)"
                >
                  {{ kindLabel(item.kind) }}
                </span>
                <span class="text-sm font-semibold text-slate-900 truncate">{{ item.name }}</span>
              </div>
              <span class="text-[11px] text-slate-500 shrink-0">
                建议 {{ item.suggested_minutes }} 分钟
              </span>
            </div>
            <p class="text-xs text-slate-600 leading-relaxed">{{ item.reason }}</p>
            <div class="pt-1 flex items-center gap-2">
              <button
                v-if="item.interest_id"
                @click="openTryForm(item.interest_id)"
                class="rounded-lg bg-brand-600 text-white px-3 py-1 text-xs font-medium hover:bg-brand-700"
              >
                去记录一次体验
              </button>
              <button
                v-else
                @click="quickAddPreset(item.name, item.category, 'ai_suggested')"
                class="rounded-lg bg-emerald-600 text-white px-3 py-1 text-xs font-medium hover:bg-emerald-700"
              >
                + 加入我的兴趣列表
              </button>
            </div>
          </div>
        </div>
      </div>

      <!-- 2. 添加新兴趣 -->
      <div class="rounded-2xl bg-white p-4 shadow-sm border border-slate-100 space-y-3">
        <h3 class="text-sm font-semibold text-slate-900">添加兴趣项</h3>
        <form @submit.prevent="handleCreateInterest" class="space-y-2.5">
          <div class="flex gap-2">
            <input
              v-model="newName"
              type="text"
              placeholder="例如：夜跑、吉他弹唱、胶片摄影"
              maxlength="100"
              class="flex-1 rounded-xl border border-slate-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-brand-500"
            />
            <select
              v-model="newCategory"
              class="rounded-xl border border-slate-200 px-2.5 py-2 text-sm bg-white"
            >
              <option v-for="(label, key) in CATEGORY_LABELS" :key="key" :value="key">
                {{ label }}
              </option>
            </select>
          </div>
          <button
            type="submit"
            :disabled="submitting || !newName.trim()"
            class="w-full rounded-xl bg-brand-600 text-white py-2 text-sm font-medium disabled:opacity-50"
          >
            {{ submitting ? '添加中...' : '添加到探索列表' }}
          </button>
        </form>

        <!-- 快速预设标签 -->
        <div v-if="availablePresets.length" class="pt-1 space-y-1.5">
          <div class="text-xs text-slate-500">大学生常见轻探索灵感（点击即添加）：</div>
          <div class="flex flex-wrap gap-1.5">
            <button
              v-for="preset in availablePresets"
              :key="preset.name"
              @click="quickAddPreset(preset.name, preset.category, 'preset')"
              class="px-2.5 py-1 rounded-full text-xs bg-slate-100 text-slate-700 hover:bg-brand-50 hover:text-brand-700 transition"
            >
              + {{ preset.name }}
            </button>
          </div>
        </div>

        <p v-if="notice" class="text-xs text-emerald-700 bg-emerald-50 rounded-xl px-3 py-2">
          {{ notice }}
        </p>
        <p v-if="errorMsg" class="text-xs text-rose-700 bg-rose-50 rounded-xl px-3 py-2">
          {{ errorMsg }}
        </p>
      </div>

      <!-- 3. 我的兴趣清单（按亲和度实时排序） -->
      <div class="rounded-2xl bg-white p-4 shadow-sm border border-slate-100 space-y-3">
        <div class="flex items-center justify-between">
          <h3 class="text-sm font-semibold text-slate-900">
            我的兴趣清单（{{ interests.length }}）
          </h3>
          <span class="text-[11px] text-slate-400">按亲和度从高到低排序</span>
        </div>

        <div v-if="loading" class="text-xs text-slate-500 py-4 text-center">加载中...</div>

        <div
          v-else-if="!interests.length"
          class="rounded-xl bg-slate-50 p-4 text-center text-xs text-slate-500"
        >
          还没有兴趣记录，点击上方灵感标签或输入一个你想尝试的活动吧。
        </div>

        <div v-else class="space-y-3">
          <div
            v-for="item in interests"
            :key="item.id"
            class="rounded-xl border border-slate-100 bg-slate-50/60 p-3.5 space-y-2.5"
          >
            <div class="flex items-start justify-between gap-2">
              <div class="min-w-0">
                <div class="flex items-center gap-2">
                  <span class="text-sm font-semibold text-slate-900 truncate">{{ item.name }}</span>
                  <span class="px-2 py-0.5 rounded-full text-[10px] bg-white border border-slate-200 text-slate-600">
                    {{ CATEGORY_LABELS[item.category] || item.category }}
                  </span>
                </div>
                <div class="mt-1 text-[11px] text-slate-500 flex flex-wrap gap-x-3 gap-y-0.5">
                  <span>尝试 {{ item.try_count }} 次</span>
                  <span>快乐感 {{ item.avg_pleasure ?? '—' }}/5</span>
                  <span>投入感 {{ item.avg_engagement ?? '—' }}/5</span>
                </div>
              </div>

              <div class="text-right shrink-0">
                <div class="text-sm font-bold text-brand-700">
                  {{ Math.round(item.affinity_score * 100) }}%
                </div>
                <div class="text-[10px] text-slate-400">亲和度</div>
              </div>
            </div>

            <!-- 亲和度进度条 -->
            <div class="h-2 w-full rounded-full bg-slate-200 overflow-hidden">
              <div
                class="h-full rounded-full bg-gradient-to-r from-brand-500 to-emerald-500 transition-all duration-300"
                :style="{ width: `${Math.round(item.affinity_score * 100)}%` }"
              ></div>
            </div>

            <div class="flex items-center justify-between pt-0.5">
              <button
                @click="toggleTryForm(item.id)"
                class="rounded-lg bg-white border border-brand-200 text-brand-700 px-3 py-1 text-xs font-medium hover:bg-brand-50"
              >
                {{ activeTryId === item.id ? '收起记录' : '记录一次体验' }}
              </button>
              <button
                @click="handleDelete(item.id, item.name)"
                class="text-[11px] text-slate-400 hover:text-rose-600"
              >
                删除
              </button>
            </div>

            <!-- 展开的体验反馈表单 -->
            <form
              v-if="activeTryId === item.id"
              @submit.prevent="submitTry(item.id)"
              class="mt-2 rounded-xl bg-white p-3 border border-slate-200 space-y-2.5"
            >
              <div class="grid grid-cols-2 gap-2.5">
                <label class="block text-xs text-slate-600">
                  投入时长（分钟）
                  <input
                    v-model.number="tryForm.actual_minutes"
                    type="number"
                    min="1"
                    max="480"
                    class="mt-1 w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-sm"
                  />
                </label>
                <label class="block text-xs text-slate-600">
                  行动后恢复感
                  <select
                    v-model="tryForm.recovery_effect"
                    class="mt-1 w-full rounded-lg border border-slate-200 px-2 py-1.5 text-sm bg-white"
                  >
                    <option value="recharged">充电放松</option>
                    <option value="neutral">平平/一般</option>
                    <option value="drained">有点消耗</option>
                  </select>
                </label>
              </div>

              <div class="grid grid-cols-2 gap-3">
                <label class="block text-xs text-slate-600">
                  快乐感：<strong>{{ tryForm.pleasure_score }} / 5</strong>
                  <input
                    v-model.number="tryForm.pleasure_score"
                    type="range"
                    min="1"
                    max="5"
                    class="mt-1 w-full accent-brand-600"
                  />
                </label>
                <label class="block text-xs text-slate-600">
                  投入感：<strong>{{ tryForm.engagement_score }} / 5</strong>
                  <input
                    v-model.number="tryForm.engagement_score"
                    type="range"
                    min="1"
                    max="5"
                    class="mt-1 w-full accent-emerald-600"
                  />
                </label>
              </div>

              <div class="flex items-center gap-2 text-xs text-slate-600">
                <input
                  id="would-repeat"
                  v-model="tryForm.would_repeat"
                  type="checkbox"
                  class="rounded border-slate-300"
                />
                <label for="would-repeat">下次还愿意再尝试</label>
              </div>

              <input
                v-model="tryForm.comment"
                type="text"
                placeholder="可选：记一句当下感受"
                maxlength="200"
                class="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
              />

              <button
                type="submit"
                :disabled="submittingTry"
                class="w-full rounded-lg bg-emerald-600 text-white py-2 text-xs font-medium disabled:opacity-50"
              >
                {{ submittingTry ? '保存中...' : '提交反馈并更新亲和度' }}
              </button>
            </form>
          </div>
        </div>
      </div>
    </template>
  </section>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { apiRequest, getAuthToken } from '../api/client'

const CATEGORY_LABELS = {
  movement: '运动活力',
  creative: '创作表达',
  mindfulness: '放松冥想',
  social: '社交互动',
  learning: '兴趣阅读',
  outdoors: '自然散步',
  other: '其他'
}

const isLoggedIn = computed(() => Boolean(getAuthToken()))
const loading = ref(false)
const submitting = ref(false)
const submittingTry = ref(false)
const notice = ref('')
const errorMsg = ref('')

const interests = ref([])
const suggestionData = ref(null)
const newName = ref('')
const newCategory = ref('creative')

const activeTryId = ref('')
const tryForm = reactive({
  actual_minutes: 20,
  pleasure_score: 4,
  engagement_score: 4,
  recovery_effect: 'recharged',
  would_repeat: true,
  comment: ''
})

const availablePresets = computed(() => {
  const existingNames = new Set(interests.value.map((i) => i.name))
  const presets = suggestionData.value?.presets || []
  return presets.filter((p) => !existingNames.has(p.name))
})

function kindLabel(kind) {
  return {
    favorite: '高亲和推荐',
    revisit: '待探索校准',
    new_idea: '新鲜灵感'
  }[kind] || '推荐'
}

function kindBadgeClass(kind) {
  return {
    favorite: 'bg-brand-100 text-brand-800',
    revisit: 'bg-amber-100 text-amber-800',
    new_idea: 'bg-emerald-100 text-emerald-800'
  }[kind] || 'bg-slate-200 text-slate-700'
}

async function loadAll() {
  if (!isLoggedIn.value) return
  loading.value = true
  errorMsg.value = ''
  try {
    const [listRes, sugRes] = await Promise.all([
      apiRequest('/interests'),
      apiRequest('/interests/suggestions')
    ])
    interests.value = listRes
    suggestionData.value = sugRes
  } catch (err) {
    errorMsg.value = err.message
  } finally {
    loading.value = false
  }
}

async function handleCreateInterest() {
  if (!newName.value.trim()) return
  submitting.value = true
  errorMsg.value = ''
  notice.value = ''
  try {
    await apiRequest('/interests', {
      method: 'POST',
      body: JSON.stringify({
        name: newName.value.trim(),
        category: newCategory.value,
        origin: 'user_added'
      })
    })
    notice.value = `已添加兴趣「${newName.value.trim()}」`
    newName.value = ''
    await loadAll()
  } catch (err) {
    errorMsg.value = err.message
  } finally {
    submitting.value = false
  }
}

async function quickAddPreset(name, category, origin) {
  errorMsg.value = ''
  notice.value = ''
  try {
    await apiRequest('/interests', {
      method: 'POST',
      body: JSON.stringify({ name, category, origin })
    })
    notice.value = `已加入「${name}」，可以记录第一次体验来校准亲和度`
    await loadAll()
  } catch (err) {
    errorMsg.value = err.message
  }
}

function openTryForm(id) {
  activeTryId.value = id
}

function toggleTryForm(id) {
  activeTryId.value = activeTryId.value === id ? '' : id
}

async function submitTry(interestId) {
  submittingTry.value = true
  errorMsg.value = ''
  notice.value = ''
  try {
    const res = await apiRequest(`/interests/${interestId}/try`, {
      method: 'POST',
      body: JSON.stringify({
        actual_minutes: Number(tryForm.actual_minutes) || 20,
        pleasure_score: Number(tryForm.pleasure_score),
        engagement_score: Number(tryForm.engagement_score),
        recovery_effect: tryForm.recovery_effect,
        would_repeat: Boolean(tryForm.would_repeat),
        comment: tryForm.comment.trim() || null
      })
    })
    const deltaPct = Math.round(res.affinity_delta * 100)
    const sign = deltaPct >= 0 ? '+' : ''
    notice.value = `已记录「${res.interest.name}」体验，亲和度变化 ${sign}${deltaPct}%（当前 ${Math.round(res.interest.affinity_score * 100)}%）`
    activeTryId.value = ''
    tryForm.comment = ''
    await loadAll()
  } catch (err) {
    errorMsg.value = err.message
  } finally {
    submittingTry.value = false
  }
}

async function handleDelete(id, name) {
  errorMsg.value = ''
  notice.value = ''
  try {
    await apiRequest(`/interests/${id}`, { method: 'DELETE' })
    notice.value = `已移除「${name}」`
    if (activeTryId.value === id) activeTryId.value = ''
    await loadAll()
  } catch (err) {
    errorMsg.value = err.message
  }
}

onMounted(loadAll)
</script>
