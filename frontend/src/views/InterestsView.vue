<template>
  <section class="space-y-5">
    <!-- 未登录引导 -->
    <div
      v-if="!isLoggedIn"
      class="rounded-3xl bg-surface p-6 shadow-soft border border-line space-y-4"
    >
      <div class="space-y-1.5">
        <p class="text-xs font-medium text-brand-600">兴趣探索</p>
        <h2 class="text-xl font-semibold tracking-tight text-ink">发现带来放松与投入感的小事</h2>
        <p class="text-sm text-ink-muted leading-relaxed">
          登录后可记录想尝试的活动，每次体验后用快乐感与投入感反馈，动态演化你的兴趣亲和度。
        </p>
      </div>
      <RouterLink
        to="/"
        class="inline-flex items-center justify-center rounded-2xl bg-brand-600 text-white px-5 py-2.5 text-sm font-medium hover:bg-brand-700 transition"
      >
        返回首页登录 / 一键体验
      </RouterLink>
    </div>

    <template v-else>
      <!-- 1. 此刻值得尝试 -->
      <div class="rounded-3xl bg-surface p-5 shadow-soft border border-line space-y-4">
        <div class="flex items-start justify-between gap-2">
          <div>
            <h2 class="text-xl font-semibold tracking-tight text-ink">此刻值得尝试</h2>
            <p class="text-xs text-ink-muted mt-0.5 leading-relaxed">
              {{ suggestionData?.context_note || '结合兴趣亲和度与近期主观状态动态推荐' }}
            </p>
          </div>
          <button
            @click="loadAll"
            title="刷新推荐"
            class="w-8 h-8 rounded-full border border-line bg-canvas/70 text-ink-muted hover:text-ink flex items-center justify-center transition shrink-0"
          >
            <svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <path d="M21 12a9 9 0 1 1-2.64-6.36" />
              <path d="M21 3v6h-6" />
            </svg>
          </button>
        </div>

        <div v-if="suggestionData?.suggestions?.length" class="space-y-2.5">
          <div
            v-for="item in suggestionData.suggestions"
            :key="`${item.kind}-${item.name}`"
            class="rounded-2xl bg-canvas p-3.5 border border-line/80 space-y-2"
          >
            <div class="flex items-center justify-between gap-2">
              <div class="flex items-center gap-2 min-w-0">
                <span
                  class="px-2.5 py-0.5 rounded-full text-[11px] font-medium shrink-0"
                  :class="kindBadgeClass(item.kind)"
                >
                  {{ kindLabel(item.kind) }}
                </span>
                <span class="text-sm font-semibold text-ink truncate">{{ item.name }}</span>
              </div>
              <span class="text-[11px] text-ink-subtle shrink-0 tabular-nums">
                {{ item.suggested_minutes }} 分钟
              </span>
            </div>
            <p class="text-xs text-ink-muted leading-relaxed">{{ item.reason }}</p>
            <div class="pt-0.5">
              <button
                v-if="item.interest_id"
                @click="openTryForm(item.interest_id)"
                class="rounded-xl bg-brand-600 text-white px-3.5 py-1.5 text-xs font-medium hover:bg-brand-700 transition"
              >
                去记录体验
              </button>
              <button
                v-else
                @click="quickAddPreset(item.name, item.category, 'ai_suggested')"
                class="rounded-xl bg-surface border border-line text-ink px-3.5 py-1.5 text-xs font-medium hover:bg-brand-50 hover:text-brand-700 transition"
              >
                + 加入兴趣清单
              </button>
            </div>
          </div>
        </div>
      </div>

      <!-- 2. 我的兴趣清单（优先展示，添加收进右上角切换） -->
      <div class="rounded-3xl bg-surface p-5 shadow-soft border border-line space-y-4">
        <div class="flex items-center justify-between">
          <div>
            <h3 class="text-sm font-semibold text-ink">
              我的兴趣清单（{{ interests.length }}）
            </h3>
            <p class="text-[11px] text-ink-subtle mt-0.5">按体验后的亲和度自动排序</p>
          </div>
          <button
            @click="showAddForm = !showAddForm"
            class="text-xs font-medium px-3 py-1.5 rounded-full transition"
            :class="showAddForm ? 'bg-canvas text-ink-muted' : 'bg-brand-50 text-brand-700 hover:bg-brand-100'"
          >
            {{ showAddForm ? '收起' : '+ 添加兴趣' }}
          </button>
        </div>

        <!-- 按需展开的新增表单 -->
        <div v-if="showAddForm" class="rounded-2xl bg-canvas p-3.5 border border-line/80 space-y-3">
          <form @submit.prevent="handleCreateInterest" class="space-y-2.5">
            <div class="flex gap-2">
              <input
                v-model="newName"
                type="text"
                placeholder="例如：夜跑、吉他弹唱、胶片摄影"
                maxlength="100"
                class="flex-1 rounded-xl border border-line bg-surface px-3 py-2 text-sm text-ink focus:outline-none focus:border-brand-500"
              />
              <select
                v-model="newCategory"
                class="rounded-xl border border-line px-2.5 py-2 text-sm bg-surface text-ink"
              >
                <option v-for="(label, key) in CATEGORY_LABELS" :key="key" :value="key">
                  {{ label }}
                </option>
              </select>
            </div>
            <button
              type="submit"
              :disabled="submitting || !newName.trim()"
              class="w-full rounded-xl bg-slate-900 text-white py-2.5 text-sm font-medium disabled:opacity-50"
            >
              {{ submitting ? '添加中...' : '添加到探索清单' }}
            </button>
          </form>

          <div v-if="availablePresets.length" class="space-y-1.5">
            <div class="text-[11px] text-ink-subtle">快速灵感（点击即添加）：</div>
            <div class="flex flex-wrap gap-1.5">
              <button
                v-for="preset in availablePresets"
                :key="preset.name"
                @click="quickAddPreset(preset.name, preset.category, 'preset')"
                class="px-2.5 py-1 rounded-full text-xs bg-surface border border-line text-ink-muted hover:text-brand-700 hover:border-brand-200 transition"
              >
                + {{ preset.name }}
              </button>
            </div>
          </div>
        </div>

        <p v-if="notice" class="text-xs text-brand-700 bg-brand-50 border border-brand-200/70 rounded-2xl px-3.5 py-2.5">
          {{ notice }}
        </p>
        <p v-if="errorMsg" class="text-xs text-rose-700 bg-rose-50 rounded-2xl px-3.5 py-2.5">
          {{ errorMsg }}
        </p>

        <div v-if="loading" class="text-xs text-ink-subtle py-4 text-center">加载中...</div>

        <div
          v-else-if="!interests.length"
          class="rounded-2xl bg-canvas p-5 text-center text-xs text-ink-muted"
        >
          还没有兴趣记录，点击右上角「+ 添加兴趣」或从上方灵感一键加入吧。
        </div>

        <div v-else class="space-y-3">
          <div
            v-for="item in interests"
            :key="item.id"
            class="rounded-2xl border border-line/90 bg-canvas/50 p-4 space-y-3"
          >
            <div class="flex items-start justify-between gap-2">
              <div class="min-w-0">
                <div class="flex items-center gap-2">
                  <span class="text-sm font-semibold text-ink truncate">{{ item.name }}</span>
                  <span class="px-2 py-0.5 rounded-full text-[10px] bg-surface border border-line text-ink-muted">
                    {{ CATEGORY_LABELS[item.category] || item.category }}
                  </span>
                </div>
                <div class="mt-1 text-[11px] text-ink-muted flex flex-wrap gap-x-3 gap-y-0.5 tabular-nums">
                  <span>体验 {{ item.try_count }} 次</span>
                  <span>快乐 {{ item.avg_pleasure ?? '—' }}/5</span>
                  <span>投入 {{ item.avg_engagement ?? '—' }}/5</span>
                </div>
              </div>

              <div class="text-right shrink-0">
                <div class="text-base font-semibold text-brand-700 tabular-nums">
                  {{ Math.round(item.affinity_score * 100) }}%
                </div>
                <div class="text-[10px] text-ink-subtle">亲和度</div>
              </div>
            </div>

            <!-- 亲和度进度条 -->
            <div class="h-1.5 w-full rounded-full bg-line overflow-hidden">
              <div
                class="h-full rounded-full bg-brand-600 transition-all duration-300"
                :style="{ width: `${Math.round(item.affinity_score * 100)}%` }"
              ></div>
            </div>

            <div class="flex items-center justify-between pt-0.5">
              <button
                @click="toggleTryForm(item.id)"
                class="rounded-xl bg-surface border border-line text-ink px-3 py-1.5 text-xs font-medium hover:border-brand-500 hover:text-brand-700 transition"
              >
                {{ activeTryId === item.id ? '收起记录' : '记录一次体验' }}
              </button>
              <button
                @click="handleDelete(item.id, item.name)"
                class="text-[11px] text-ink-subtle hover:text-rose-600 transition"
              >
                移除
              </button>
            </div>

            <!-- 体验反馈表单（点按刻度条） -->
            <form
              v-if="activeTryId === item.id"
              @submit.prevent="submitTry(item.id)"
              class="mt-1 rounded-2xl bg-surface p-3.5 border border-line space-y-3"
            >
              <div class="grid grid-cols-2 gap-2.5">
                <label class="block text-xs text-ink-muted">
                  投入时长（分钟）
                  <input
                    v-model.number="tryForm.actual_minutes"
                    type="number"
                    min="1"
                    max="480"
                    class="mt-1 w-full rounded-xl border border-line bg-canvas/50 px-2.5 py-1.5 text-sm text-ink tabular-nums"
                  />
                </label>
                <div class="block text-xs text-ink-muted">
                  行动后感受
                  <div class="mt-1 grid grid-cols-3 gap-1">
                    <button
                      v-for="opt in recoveryOptions"
                      :key="opt.value"
                      type="button"
                      @click="tryForm.recovery_effect = opt.value"
                      class="py-1.5 rounded-xl text-[11px] font-medium transition"
                      :class="
                        tryForm.recovery_effect === opt.value
                          ? 'bg-slate-900 text-white'
                          : 'bg-canvas text-ink-muted'
                      "
                    >
                      {{ opt.label }}
                    </button>
                  </div>
                </div>
              </div>

              <div class="space-y-2">
                <div class="flex items-center justify-between gap-2">
                  <span class="text-xs text-ink-muted w-12">快乐感</span>
                  <div class="flex-1 grid grid-cols-5 gap-1.5">
                    <button
                      v-for="n in 5"
                      :key="`tp-${n}`"
                      type="button"
                      @click="tryForm.pleasure_score = n"
                      class="h-8 rounded-xl text-xs font-medium tabular-nums transition"
                      :class="tryForm.pleasure_score === n ? 'bg-brand-600 text-white' : 'bg-canvas text-ink-muted'"
                    >
                      {{ n }}
                    </button>
                  </div>
                </div>
                <div class="flex items-center justify-between gap-2">
                  <span class="text-xs text-ink-muted w-12">投入感</span>
                  <div class="flex-1 grid grid-cols-5 gap-1.5">
                    <button
                      v-for="n in 5"
                      :key="`te-${n}`"
                      type="button"
                      @click="tryForm.engagement_score = n"
                      class="h-8 rounded-xl text-xs font-medium tabular-nums transition"
                      :class="tryForm.engagement_score === n ? 'bg-brand-600 text-white' : 'bg-canvas text-ink-muted'"
                    >
                      {{ n }}
                    </button>
                  </div>
                </div>
              </div>

              <label class="flex items-center gap-2 text-xs text-ink-muted">
                <input v-model="tryForm.would_repeat" type="checkbox" class="accent-brand-600" />
                下次还愿意再尝试
              </label>

              <input
                v-model="tryForm.comment"
                type="text"
                placeholder="可选：记一句当下感受"
                maxlength="200"
                class="w-full rounded-xl border border-line bg-canvas/50 px-3 py-2 text-xs text-ink"
              />

              <button
                type="submit"
                :disabled="submittingTry"
                class="w-full rounded-xl bg-brand-600 text-white py-2.5 text-xs font-medium hover:bg-brand-700 transition disabled:opacity-50"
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

const recoveryOptions = [
  { value: 'recharged', label: '充电' },
  { value: 'neutral', label: '一般' },
  { value: 'drained', label: '消耗' }
]

const isLoggedIn = computed(() => Boolean(getAuthToken()))
const loading = ref(false)
const submitting = ref(false)
const submittingTry = ref(false)
const showAddForm = ref(false)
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
    favorite: 'bg-brand-50 text-brand-700',
    revisit: 'bg-warm-100 text-warm-700',
    new_idea: 'bg-surface border border-line text-ink-muted'
  }[kind] || 'bg-surface text-ink-muted'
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
    showAddForm.value = false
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
    notice.value = `已加入「${name}」，记录第一次体验即可校准亲和度`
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
