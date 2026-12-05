<template>
  <section class="space-y-4">
    <div v-if="!isLoggedIn" class="rounded-2xl bg-white p-5 shadow-sm border border-slate-100 space-y-3">
      <h2 class="text-base font-semibold">AI 陪伴与个性化建议</h2>
      <p class="text-sm text-slate-600">登录后可以查看基于自我打卡与近期数据的建议。</p>
      <RouterLink to="/settings" class="inline-block rounded-xl bg-brand-600 text-white px-4 py-2 text-sm font-medium">
        前往登录
      </RouterLink>
    </div>

    <template v-else>
      <div class="rounded-2xl bg-white p-4 shadow-sm border border-slate-100 space-y-3">
        <div>
          <h2 class="text-base font-semibold">AI 陪伴</h2>
          <p class="mt-1 text-xs text-slate-500 leading-relaxed">
            建议只是可选择的生活参考。穿戴数据不能直接说明情绪，也不用于医学诊断；你可以接受、修改或拒绝。
          </p>
        </div>
        <button
          @click="generateRecommendation"
          :disabled="generating"
          class="w-full rounded-xl bg-brand-600 text-white py-2.5 text-sm font-medium disabled:opacity-60"
        >
          {{ generating ? '整理近期记录…' : '生成一条个性化建议' }}
        </button>
      </div>

      <article
        v-for="item in recommendations"
        :key="item.id"
        class="rounded-2xl bg-white p-4 shadow-sm border border-slate-100 space-y-3"
      >
        <div class="flex items-start justify-between gap-2">
          <h3 class="text-sm font-semibold">状态观察</h3>
          <span class="rounded-full px-2 py-0.5 text-[11px]"
            :class="item.is_fallback ? 'bg-slate-100 text-slate-600' : 'bg-violet-100 text-violet-700'">
            {{ item.is_fallback ? '本地规则' : 'AI 辅助' }}
          </span>
        </div>
        <p class="text-sm text-slate-700 leading-relaxed">{{ item.observation }}</p>

        <div v-if="item.evidence?.length" class="rounded-xl bg-slate-50 p-3 space-y-1">
          <div class="text-xs font-medium text-slate-600">依据</div>
          <ul class="list-disc pl-4 text-xs text-slate-600 space-y-1">
            <li v-for="(evidence, index) in item.evidence" :key="index">{{ evidence }}</li>
          </ul>
        </div>
        <p class="text-xs text-amber-800 bg-amber-50 rounded-xl p-3">不确定性：{{ item.uncertainty }}</p>

        <div v-if="item.suggestions?.length" class="space-y-2">
          <h4 class="text-xs font-semibold text-slate-700">你可以考虑</h4>
          <div
            v-for="(suggestion, index) in item.suggestions"
            :key="index"
            class="rounded-xl border border-slate-100 p-3 space-y-1"
          >
            <div class="flex items-start justify-between gap-2">
              <div class="text-sm font-medium text-slate-800">{{ suggestion.title }}</div>
              <span class="shrink-0 text-[11px] text-slate-500">{{ suggestion.duration_minutes }} 分钟</span>
            </div>
            <p class="text-xs text-slate-500">{{ suggestion.rationale }}</p>
            <div v-if="item.status === 'pending'" class="flex gap-2 pt-1">
              <button @click="decide(item, 'accepted', index)" class="flex-1 rounded-lg bg-brand-50 text-brand-700 py-1.5 text-xs">接受</button>
              <button @click="beginEdit(item, index)" class="flex-1 rounded-lg bg-slate-100 text-slate-700 py-1.5 text-xs">修改</button>
              <button @click="decide(item, 'rejected', index)" class="flex-1 rounded-lg bg-slate-50 text-slate-500 py-1.5 text-xs">拒绝</button>
            </div>
            <div v-if="editing[item.id] === index" class="space-y-2 pt-2">
              <input v-model="editForm.title" maxlength="120" class="w-full rounded-lg border border-slate-200 px-3 py-2 text-xs" placeholder="修改建议标题" />
              <label class="flex items-center gap-2 text-xs text-slate-600">
                时长
                <input v-model.number="editForm.duration" type="number" min="5" max="120" class="w-24 rounded-lg border border-slate-200 px-2 py-1.5" />
                分钟
              </label>
              <div class="flex gap-2">
                <button @click="decide(item, 'modified', index)" class="flex-1 rounded-lg bg-brand-600 text-white py-2 text-xs">保存修改</button>
                <button @click="editing[item.id] = null" class="flex-1 rounded-lg border border-slate-200 py-2 text-xs">取消</button>
              </div>
            </div>
          </div>
        </div>
        <p v-else class="rounded-xl bg-slate-50 p-3 text-xs text-slate-600">当前没有可展示的建议，静默时段会暂停模型调用。</p>

        <div v-if="item.status !== 'pending'" class="border-t border-slate-100 pt-3 space-y-2">
          <div class="text-xs text-slate-500">
            {{ statusLabel(item.status) }}
            <span v-if="item.user_modified_data">：{{ item.user_modified_data.title }}（{{ item.user_modified_data.duration_minutes }} 分钟）</span>
            <span v-if="item.reject_reason">：{{ item.reject_reason }}</span>
          </div>
          <div v-if="['accepted', 'modified'].includes(item.status)" class="space-y-2">
            <div class="text-xs font-medium text-slate-700">这条建议对你有帮助吗？</div>
            <div class="grid grid-cols-2 gap-2">
              <label class="text-xs text-slate-500">愉悦感 (1–5)
                <select v-model.number="feedbackFor(item.id).pleasure_score" class="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2 py-2">
                  <option v-for="n in 5" :key="n" :value="n">{{ n }}</option>
                </select>
              </label>
              <label class="text-xs text-slate-500">投入感 (1–5)
                <select v-model.number="feedbackFor(item.id).engagement_score" class="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2 py-2">
                  <option v-for="n in 5" :key="n" :value="n">{{ n }}</option>
                </select>
              </label>
            </div>
            <select v-model="feedbackFor(item.id).recovery_effect" class="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs">
              <option value="helped">感觉有帮助</option>
              <option value="neutral">感觉一般</option>
              <option value="worse">感觉不太合适</option>
            </select>
            <label class="flex items-center gap-2 text-xs text-slate-600">
              <input v-model="feedbackFor(item.id).would_repeat" type="checkbox" class="accent-brand-600" /> 下次愿意再尝试
            </label>
            <input v-model="feedbackFor(item.id).comment" maxlength="1000" class="w-full rounded-lg border border-slate-200 px-3 py-2 text-xs" placeholder="补充反馈（可选）" />
            <button @click="submitFeedback(item)" :disabled="feedbackSent[item.id]" class="w-full rounded-lg bg-slate-900 text-white py-2 text-xs disabled:opacity-60">
              {{ feedbackSent[item.id] ? '反馈已保存' : '保存反馈' }}
            </button>
          </div>
        </div>
        <p class="text-[11px] text-slate-400">{{ item.reason }}</p>
      </article>

      <p v-if="message" class="text-xs text-brand-700 text-center">{{ message }}</p>
      <p v-if="error" class="text-xs text-rose-600 text-center">{{ error }}</p>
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
    message.value = '已生成建议，你可以接受、修改或拒绝。'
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
