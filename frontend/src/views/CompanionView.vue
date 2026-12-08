<template>
  <section class="space-y-5">
    <div
      v-if="!isLoggedIn"
      class="rounded-3xl bg-surface p-6 shadow-soft border border-line space-y-4"
    >
      <div class="space-y-1.5">
        <p class="text-xs font-medium text-brand-600">AI 陪伴</p>
        <h2 class="text-xl font-semibold tracking-tight text-ink">个性化状态观察与生活建议</h2>
        <p class="text-sm text-ink-muted leading-relaxed">
          登录后可结合穿戴记录与主观打卡生成可解释建议，支持随时接受、修改或拒绝。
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
      <!-- 顶部引导与生成卡 -->
      <div class="rounded-3xl bg-surface p-5 shadow-soft border border-line space-y-4">
        <div class="space-y-1">
          <h2 class="text-xl font-semibold tracking-tight text-ink">AI 陪伴</h2>
          <p class="text-xs text-ink-muted leading-relaxed">
            建议仅作生活参考，不构成医疗诊断。穿戴数据无法直接代表情绪，每条建议都支持接受、调整或拒绝。
          </p>
        </div>
        <button
          @click="generateRecommendation"
          :disabled="generating"
          class="w-full rounded-2xl bg-brand-600 text-white py-3 text-sm font-medium hover:bg-brand-700 transition disabled:opacity-60"
        >
          {{ generating ? '正在整理近期记录…' : '结合近期状态，生成一条建议' }}
        </button>
      </div>

      <!-- 空态提示 -->
      <div
        v-if="!recommendations.length && !generating"
        class="rounded-3xl bg-surface/70 p-6 border border-dashed border-line text-center space-y-1.5"
      >
        <p class="text-sm font-medium text-ink">还没有陪伴建议</p>
        <p class="text-xs text-ink-muted">点击上方按钮，系统会结合近 14 日趋势与你的偏好给出温和可执行的选项。</p>
      </div>

      <!-- 建议卡片流 -->
      <article
        v-for="item in recommendations"
        :key="item.id"
        class="rounded-3xl bg-surface p-5 shadow-soft border border-line space-y-4"
      >
        <div class="flex items-start justify-between gap-3">
          <div>
            <span class="text-[11px] font-medium text-ink-subtle">状态观察</span>
            <p class="mt-1 text-[15px] font-medium text-ink leading-relaxed">{{ item.observation }}</p>
          </div>
          <span
            class="shrink-0 rounded-full px-2.5 py-1 text-[11px] font-medium"
            :class="item.is_fallback ? 'bg-canvas text-ink-muted' : 'bg-brand-50 text-brand-700'"
          >
            {{ item.is_fallback ? '本地规则' : 'AI 辅助' }}
          </span>
        </div>

        <!-- 依据与不确定性 -->
        <div v-if="item.evidence?.length" class="rounded-2xl bg-canvas p-3.5 space-y-1.5">
          <div class="text-[11px] font-semibold text-ink-muted">观察依据</div>
          <ul class="space-y-1 text-xs text-ink-muted">
            <li v-for="(evidence, index) in item.evidence" :key="index" class="flex gap-2">
              <span class="text-brand-600">•</span>
              <span>{{ evidence }}</span>
            </li>
          </ul>
        </div>

        <p class="text-xs text-warm-700 bg-warm-50 border border-warm-100 rounded-2xl px-3.5 py-2.5 leading-relaxed">
          不确定性提示：{{ item.uncertainty }}
        </p>

        <!-- 可选行动方案 -->
        <div v-if="item.suggestions?.length" class="space-y-2.5">
          <h4 class="text-xs font-semibold text-ink-muted">你可以尝试的选项</h4>
          <div
            v-for="(suggestion, index) in item.suggestions"
            :key="index"
            class="rounded-2xl border border-line bg-canvas/40 p-3.5 space-y-2"
          >
            <div class="flex items-start justify-between gap-2">
              <div class="text-sm font-semibold text-ink">{{ suggestion.title }}</div>
              <span class="shrink-0 text-xs font-medium text-brand-700 tabular-nums">
                {{ suggestion.duration_minutes }} 分钟
              </span>
            </div>
            <p class="text-xs text-ink-muted leading-relaxed">{{ suggestion.rationale }}</p>

            <div v-if="item.status === 'pending'" class="flex gap-2 pt-1">
              <button
                @click="decide(item, 'accepted', index)"
                class="flex-1 rounded-xl bg-brand-600 text-white py-2 text-xs font-medium hover:bg-brand-700 transition"
              >
                接受尝试
              </button>
              <button
                @click="beginEdit(item, index)"
                class="flex-1 rounded-xl bg-surface border border-line text-ink py-2 text-xs font-medium hover:bg-canvas transition"
              >
                调整一下
              </button>
              <button
                @click="decide(item, 'rejected', index)"
                class="rounded-xl px-3 bg-canvas text-ink-subtle py-2 text-xs hover:text-ink transition"
              >
                暂不
              </button>
            </div>

            <div v-if="editing[item.id] === index" class="space-y-2.5 pt-2 border-t border-line/70">
              <input
                v-model="editForm.title"
                maxlength="120"
                class="w-full rounded-xl border border-line bg-surface px-3 py-2 text-xs text-ink"
                placeholder="修改成更适合你的行动"
              />
              <label class="flex items-center gap-2 text-xs text-ink-muted">
                <span>时长</span>
                <input
                  v-model.number="editForm.duration"
                  type="number"
                  min="5"
                  max="120"
                  class="w-20 rounded-xl border border-line bg-surface px-2.5 py-1.5 text-xs text-ink tabular-nums"
                />
                <span>分钟</span>
              </label>
              <div class="flex gap-2">
                <button
                  @click="decide(item, 'modified', index)"
                  class="flex-1 rounded-xl bg-brand-600 text-white py-2 text-xs font-medium"
                >
                  保存修改
                </button>
                <button
                  @click="editing[item.id] = null"
                  class="flex-1 rounded-xl border border-line bg-surface text-ink-muted py-2 text-xs"
                >
                  取消
                </button>
              </div>
            </div>
          </div>
        </div>
        <p v-else class="rounded-2xl bg-canvas p-3.5 text-xs text-ink-muted">
          当前没有可展示的建议，静默时段会自动暂停外部模型调用。
        </p>

        <!-- 决策后的体验反馈（点按刻度条，告别下拉框） -->
        <div v-if="item.status !== 'pending'" class="border-t border-line/80 pt-3.5 space-y-3">
          <div class="flex items-center justify-between text-xs">
            <span class="font-medium text-brand-700">
              {{ statusLabel(item.status) }}
              <span v-if="item.user_modified_data" class="text-ink-muted font-normal">
                · {{ item.user_modified_data.title }}（{{ item.user_modified_data.duration_minutes }} 分钟）
              </span>
              <span v-if="item.reject_reason" class="text-ink-muted font-normal">
                · {{ item.reject_reason }}
              </span>
            </span>
          </div>

          <div v-if="['accepted', 'modified'].includes(item.status)" class="rounded-2xl bg-canvas p-3.5 space-y-3">
            <div class="text-xs font-semibold text-ink">行动后感受如何？</div>

            <div class="space-y-2">
              <div class="flex items-center justify-between gap-2">
                <span class="text-xs text-ink-muted w-12">愉悦感</span>
                <div class="flex-1 grid grid-cols-5 gap-1.5">
                  <button
                    v-for="n in 5"
                    :key="`p-${n}`"
                    type="button"
                    @click="feedbackFor(item.id).pleasure_score = n"
                    class="h-8 rounded-xl text-xs font-medium tabular-nums transition"
                    :class="
                      feedbackFor(item.id).pleasure_score === n
                        ? 'bg-brand-600 text-white'
                        : 'bg-surface text-ink-muted border border-line'
                    "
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
                    :key="`e-${n}`"
                    type="button"
                    @click="feedbackFor(item.id).engagement_score = n"
                    class="h-8 rounded-xl text-xs font-medium tabular-nums transition"
                    :class="
                      feedbackFor(item.id).engagement_score === n
                        ? 'bg-brand-600 text-white'
                        : 'bg-surface text-ink-muted border border-line'
                    "
                  >
                    {{ n }}
                  </button>
                </div>
              </div>
            </div>

            <div class="grid grid-cols-3 gap-1.5">
              <button
                v-for="opt in recoveryOptions"
                :key="opt.value"
                type="button"
                @click="feedbackFor(item.id).recovery_effect = opt.value"
                class="py-1.5 rounded-xl text-xs font-medium transition"
                :class="
                  feedbackFor(item.id).recovery_effect === opt.value
                    ? 'bg-brand-700 text-white'
                    : 'bg-surface text-ink-muted border border-line'
                "
              >
                {{ opt.label }}
              </button>
            </div>

            <label class="flex items-center gap-2 text-xs text-ink-muted">
              <input v-model="feedbackFor(item.id).would_repeat" type="checkbox" class="accent-brand-600" />
              下次还愿意尝试这类建议
            </label>

            <input
              v-model="feedbackFor(item.id).comment"
              maxlength="1000"
              class="w-full rounded-xl border border-line bg-surface px-3 py-2 text-xs text-ink"
              placeholder="补充一句体验（可选）"
            />

            <button
              @click="submitFeedback(item)"
              :disabled="feedbackSent[item.id]"
              class="w-full rounded-xl bg-ink text-white py-2.5 text-xs font-medium disabled:opacity-50"
            >
              {{ feedbackSent[item.id] ? '反馈已保存' : '保存行动反馈' }}
            </button>
          </div>
        </div>

        <p class="text-[11px] text-ink-subtle leading-relaxed">{{ item.reason }}</p>
      </article>

      <p v-if="message" class="text-xs text-brand-700 text-center font-medium">{{ message }}</p>
      <p v-if="error" class="text-xs text-rose-700 text-center">{{ error }}</p>
    </template>
  </section>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { apiRequest, getAuthToken } from '../api/client'

const isLoggedIn = ref(Boolean(getAuthToken()))
const recommendations = ref([])
const generating = ref(false)
const error = ref('')
const message = ref('')
const editing = reactive({})
const editForm = reactive({ title: '', duration: 10 })
const feedbackForms = reactive({})
const feedbackSent = reactive({})

const recoveryOptions = [
  { value: 'helped', label: '感觉有帮助' },
  { value: 'neutral', label: '感觉一般' },
  { value: 'worse', label: '不太合适' }
]

function feedbackFor(id) {
  if (!feedbackForms[id]) {
    feedbackForms[id] = {
      pleasure_score: 3,
      engagement_score: 3,
      recovery_effect: 'neutral',
      would_repeat: true,
      comment: ''
    }
  }
  return feedbackForms[id]
}

function statusLabel(value) {
  return { accepted: '已接受', modified: '已修改', rejected: '已拒绝' }[value] || value
}

async function loadRecommendations() {
  if (!getAuthToken()) {
    isLoggedIn.value = false
    return
  }
  try {
    recommendations.value = await apiRequest('/recommendations')
  } catch (e) {
    error.value = e.message
  }
}

async function generateRecommendation() {
  error.value = ''
  message.value = ''
  generating.value = true
  try {
    const item = await apiRequest('/recommendations/generate', { method: 'POST' })
    recommendations.value.unshift(item)
    message.value = '已生成建议，你可以接受、调整或拒绝。'
  } catch (e) {
    error.value = e.message
  } finally {
    generating.value = false
  }
}

function beginEdit(item, index) {
  editing[item.id] = index
  editForm.title = item.suggestions[index].title
  editForm.duration = item.suggestions[index].duration_minutes
}

async function decide(item, decision, index) {
  error.value = ''
  const body = { decision, suggestion_index: index }
  if (decision === 'modified') {
    body.modified_title = editForm.title.trim()
    body.modified_duration_minutes = editForm.duration
  }
  if (decision === 'rejected') body.reject_reason = '用户选择暂不尝试'
  try {
    const updated = await apiRequest(`/recommendations/${item.id}/decision`, {
      method: 'POST',
      body: JSON.stringify(body)
    })
    Object.assign(item, updated)
    editing[item.id] = null
    message.value = decision === 'rejected' ? '已记录你的选择。' : '已保存你的选择。'
  } catch (e) {
    error.value = e.message
  }
}

async function submitFeedback(item) {
  error.value = ''
  try {
    await apiRequest('/feedback', {
      method: 'POST',
      body: JSON.stringify({ recommendation_id: item.id, ...feedbackFor(item.id) })
    })
    feedbackSent[item.id] = true
    message.value = '谢谢，反馈已保存。'
  } catch (e) {
    error.value = e.message
  }
}

onMounted(loadRecommendations)
</script>
