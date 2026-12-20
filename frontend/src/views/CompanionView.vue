<template>
  <section class="space-y-5">
    <div
      v-if="!isLoggedIn"
      class="rounded-3xl bg-surface p-6 shadow-soft border border-line space-y-4"
    >
      <div class="space-y-1.5">
        <p class="text-xs font-medium text-brand-600">AI 陪伴</p>
        <h2 class="text-xl font-semibold tracking-tight text-ink">自然语言共情对话与生活建议</h2>
        <p class="text-sm text-ink-muted leading-relaxed">
          登录后可与 MindMate 聊一聊此刻感受，结合穿戴状态与兴趣亲和度获得温和可执行的行动选项。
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
      <!-- 顶部模式切换 -->
      <div class="rounded-3xl bg-surface p-4 shadow-soft border border-line space-y-3">
        <div class="flex items-center justify-between gap-2">
          <div>
            <h2 class="text-lg font-semibold tracking-tight text-ink">AI 陪伴</h2>
            <p class="text-[11px] text-ink-muted mt-0.5">生活参考，不做医学诊断，尊重你的自主选择</p>
          </div>
          <div class="flex items-center gap-1 bg-canvas p-1 rounded-full border border-line/80">
            <button
              @click="activeTab = 'chat'"
              class="px-3 py-1 rounded-full text-xs font-medium transition"
              :class="activeTab === 'chat' ? 'bg-surface text-brand-700 shadow-soft' : 'text-ink-muted hover:text-ink'"
            >
              对话陪伴
            </button>
            <button
              @click="activeTab = 'cards'"
              class="px-3 py-1 rounded-full text-xs font-medium transition"
              :class="activeTab === 'cards' ? 'bg-surface text-brand-700 shadow-soft' : 'text-ink-muted hover:text-ink'"
            >
              结构化建议
            </button>
          </div>
        </div>
      </div>

      <!-- TAB 1: 自然语言轻对话 -->
      <template v-if="activeTab === 'chat'">
        <div class="rounded-3xl bg-surface p-5 shadow-soft border border-line space-y-4">
          <!-- 耳机简短陪伴模式开关 + 清空对话 -->
          <div class="flex items-center justify-between gap-2 rounded-2xl bg-canvas px-3.5 py-2.5 border border-line/70">
            <div class="min-w-0">
              <div class="text-xs font-medium text-ink">耳机简短语音陪伴模式</div>
              <div class="text-[11px] text-ink-subtle">开启后回复更精炼（约 50 字），并支持自动语音朗读</div>
            </div>
            <div class="flex items-center gap-1.5 shrink-0">
              <button
                v-if="chatMessages.length"
                type="button"
                @click="clearChat"
                class="px-2.5 py-1 rounded-full text-[11px] bg-surface border border-line text-ink-subtle hover:text-rose-600 transition"
              >
                清空对话
              </button>
              <button
                type="button"
                @click="earphoneMode = !earphoneMode"
                class="px-3 py-1 rounded-full text-xs font-medium transition"
                :class="earphoneMode ? 'bg-brand-600 text-white' : 'bg-surface border border-line text-ink-muted'"
              >
                {{ earphoneMode ? '已开启' : '未开启' }}
              </button>
            </div>
          </div>

          <!-- 快捷开场话术 -->
          <div v-if="!chatMessages.length" class="space-y-2.5 py-2">
            <p class="text-xs text-ink-muted">可以直接说说此刻的状态，或点下面一句话开始：</p>
            <div class="flex flex-wrap gap-2">
              <button
                v-for="prompt in starterPrompts"
                :key="prompt"
                @click="sendChat(prompt)"
                class="text-left px-3.5 py-2 rounded-2xl bg-canvas border border-line text-xs text-ink hover:border-brand-500 hover:text-brand-700 transition"
              >
                {{ prompt }}
              </button>
            </div>
          </div>

          <!-- 对话流 -->
          <div v-else class="space-y-3.5 max-h-[420px] overflow-y-auto pr-1">
            <div
              v-for="(msg, idx) in chatMessages"
              :key="idx"
              class="space-y-2"
            >
              <!-- 用户消息 -->
              <div v-if="msg.role === 'user'" class="flex justify-end">
                <div class="max-w-[82%] rounded-2xl rounded-br-md bg-brand-600 text-white px-4 py-2.5 text-sm leading-relaxed">
                  {{ msg.content }}
                </div>
              </div>

              <!-- 助手回复 -->
              <div v-else class="space-y-2">
                <div class="rounded-2xl rounded-bl-md bg-canvas border border-line/80 p-4 space-y-2.5">
                  <div class="flex items-center justify-between gap-2">
                    <span class="text-[11px] font-medium text-brand-700">
                      {{ msg.device_mode === 'earphone_brief' ? 'MindMate · 耳机简短陪伴' : 'MindMate' }}
                    </span>
                    <div class="flex items-center gap-2">
                      <button
                        v-if="canSpeak"
                        @click="speakText(msg.content)"
                        class="text-[11px] text-ink-muted hover:text-brand-700 transition"
                      >
                        {{ speaking ? '停止朗读' : '朗读' }}
                      </button>
                      <span class="text-[10px] text-ink-subtle">
                        {{ msg.source === 'llm' ? 'AI 辅助' : '本地陪伴' }}
                      </span>
                    </div>
                  </div>

                  <p class="text-sm text-ink leading-relaxed">{{ msg.content }}</p>

                  <!-- 依据标签 -->
                  <div v-if="msg.evidence_used?.length" class="flex flex-wrap gap-1.5 pt-0.5">
                    <span
                      v-for="(ev, eIdx) in msg.evidence_used"
                      :key="eIdx"
                      class="px-2 py-0.5 rounded-full text-[10px] bg-surface border border-line text-ink-muted"
                    >
                      {{ ev }}
                    </span>
                  </div>

                  <!-- 反思追问 -->
                  <div
                    v-if="msg.follow_up_question"
                    class="pt-2 border-t border-line/70 flex items-start justify-between gap-2"
                  >
                    <p class="text-xs text-brand-700 leading-relaxed">{{ msg.follow_up_question }}</p>
                    <button
                      @click="chatInput = '关于这个问题，我觉得'"
                      class="shrink-0 text-[11px] text-ink-subtle hover:text-brand-700"
                    >
                      回应
                    </button>
                  </div>

                  <!-- 推荐微行动 -->
                  <div v-if="msg.suggested_actions?.length" class="space-y-1.5 pt-1">
                    <div
                      v-for="(act, aIdx) in msg.suggested_actions"
                      :key="aIdx"
                      class="rounded-xl bg-surface border border-line px-3 py-2 flex items-center justify-between gap-2"
                    >
                      <div class="min-w-0">
                        <div class="text-xs font-medium text-ink truncate">{{ act.title }}</div>
                        <div class="text-[11px] text-ink-subtle truncate">{{ act.rationale }}</div>
                      </div>
                      <button
                        @click="quickLogAction(act)"
                        class="shrink-0 px-2.5 py-1 rounded-lg bg-brand-50 text-brand-700 text-[11px] font-medium hover:bg-brand-100 transition"
                      >
                        记入今日
                      </button>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <!-- 输入栏 -->
          <form @submit.prevent="sendChat()" class="flex gap-2 pt-1">
            <input
              v-model="chatInput"
              type="text"
              maxlength="500"
              placeholder="说说你现在的感受，或想找件什么小事放松..."
              class="flex-1 rounded-2xl border border-line bg-canvas/60 px-3.5 py-2.5 text-sm text-ink placeholder:text-ink-subtle focus:outline-none focus:border-brand-500 focus:bg-surface transition"
            />
            <button
              type="submit"
              :disabled="sendingChat || !chatInput.trim()"
              class="shrink-0 rounded-2xl bg-brand-600 text-white px-4 py-2.5 text-sm font-medium hover:bg-brand-700 transition disabled:opacity-50"
            >
              {{ sendingChat ? '思考中' : '发送' }}
            </button>
          </form>
        </div>
      </template>

      <!-- TAB 2: 结构化行动建议卡片 -->
      <template v-else>
        <div class="rounded-3xl bg-surface p-5 shadow-soft border border-line space-y-3.5">
          <p class="text-xs text-ink-muted leading-relaxed">
            结合近 14 日穿戴数据、主观打卡、兴趣亲和度与历史反馈生成结构化行动选项，支持接受、修改或拒绝。
          </p>
          <div class="flex items-center justify-between gap-2">
            <span class="text-xs text-ink-muted shrink-0">当前可用时长</span>
            <div class="flex items-center gap-1.5">
              <button
                v-for="opt in availableTimeOptions"
                :key="String(opt.value)"
                type="button"
                @click="availableMinutes = opt.value"
                class="px-2.5 py-1 rounded-full text-xs font-medium transition tabular-nums"
                :class="
                  availableMinutes === opt.value
                    ? 'bg-brand-600 text-white'
                    : 'bg-canvas border border-line text-ink-muted hover:text-ink'
                "
              >
                {{ opt.label }}
              </button>
            </div>
          </div>
          <button
            @click="generateRecommendation"
            :disabled="generating"
            class="w-full rounded-2xl bg-brand-600 text-white py-3 text-sm font-medium hover:bg-brand-700 transition disabled:opacity-60"
          >
            {{ generating ? '正在整理近期记录…' : '生成一条结构化建议' }}
          </button>
        </div>

        <div
          v-if="!recommendations.length && !generating"
          class="rounded-3xl bg-surface/70 p-6 border border-dashed border-line text-center space-y-1.5"
        >
          <p class="text-sm font-medium text-ink">还没有结构化建议</p>
          <p class="text-xs text-ink-muted">点击上方按钮，系统会自动结合你的近期状态和兴趣亲和度生成建议。</p>
        </div>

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

          <div v-if="item.suggestions?.length" class="space-y-2.5">
            <h4 class="text-xs font-semibold text-ink-muted">你可以尝试的选项</h4>
            <div
              v-for="(suggestion, index) in item.suggestions"
              :key="index"
              class="rounded-2xl border border-line bg-canvas/40 p-3.5 space-y-2"
            >
              <div class="flex items-start justify-between gap-2">
                <div class="space-y-1 min-w-0">
                  <div class="flex items-center gap-1.5 flex-wrap">
                    <span
                      v-if="suggestion.style_tag === '中式轻养生'"
                      class="px-2 py-0.5 rounded-full text-[10px] font-medium bg-emerald-50 text-emerald-700 border border-emerald-200/70 shrink-0"
                    >
                      🌿 中式轻养生
                    </span>
                    <span class="text-sm font-semibold text-ink">{{ suggestion.title }}</span>
                  </div>
                </div>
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

          <div v-if="item.status !== 'pending'" class="border-t border-line/80 pt-3.5 space-y-3">
            <div class="text-xs font-medium text-brand-700">
              {{ statusLabel(item.status) }}
              <span v-if="item.user_modified_data" class="text-ink-muted font-normal">
                · {{ item.user_modified_data.title }}（{{ item.user_modified_data.duration_minutes }} 分钟）
              </span>
              <span v-if="item.reject_reason" class="text-ink-muted font-normal">
                · {{ item.reject_reason }}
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
                class="w-full rounded-xl bg-slate-900 text-white py-2.5 text-xs font-medium disabled:opacity-50"
              >
                {{ feedbackSent[item.id] ? '反馈已保存' : '保存行动反馈' }}
              </button>
            </div>
          </div>

          <div
            v-if="item.agent_trace?.perception"
            class="rounded-2xl bg-canvas/70 border border-line/70 px-3.5 py-2 text-[11px] text-ink-muted flex items-center justify-between gap-2"
          >
            <span class="truncate">
              3 步推理：{{ item.agent_trace.perception.headline }}
            </span>
            <span class="shrink-0 px-2 py-0.5 rounded-full bg-surface border border-line text-[10px]">
              {{ item.agent_trace.mode === 'llm' ? 'LLM 推理' : '本地规则' }}
            </span>
          </div>

          <p class="text-[11px] text-ink-subtle leading-relaxed">
            {{ item.reason }} · 仅作日常健康生活方式与自我调节参考，不构成医疗诊断或治疗建议。
          </p>
        </article>
      </template>

      <p v-if="message" class="text-xs text-brand-700 text-center font-medium">{{ message }}</p>
      <p v-if="error" class="text-xs text-rose-700 text-center">{{ error }}</p>
    </template>
  </section>
</template>

<script setup>
import { onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { apiFetchBlob, apiRequest, getAuthToken } from '../api/client'

const isLoggedIn = ref(Boolean(getAuthToken()))
const activeTab = ref('chat')
const recommendations = ref([])
const generating = ref(false)
const availableMinutes = ref(null)
const availableTimeOptions = [
  { label: '不限', value: null },
  { label: '10分钟', value: 10 },
  { label: '20分钟', value: 20 },
  { label: '30分钟', value: 30 }
]
const error = ref('')
const message = ref('')
const editing = reactive({})
const editForm = reactive({ title: '', duration: 10 })
const feedbackForms = reactive({})
const feedbackSent = reactive({})

// 自然语言陪伴状态（按当前登录用户隔离持久化，切页/刷新不丢失）
const chatInput = ref('')
const chatMessages = ref([])
const sendingChat = ref(false)
const earphoneMode = ref(false)
const chatStorageKey = ref('')
const speaking = ref(false)
const canSpeak = true
let activeAudio = null
let activeAudioUrl = ''

function persistChat() {
  if (!chatStorageKey.value) return
  try {
    localStorage.setItem(
      chatStorageKey.value,
      JSON.stringify({
        earphoneMode: earphoneMode.value,
        messages: chatMessages.value.slice(-40)
      })
    )
  } catch {
    // 忽略浏览器存储配额异常
  }
}

function restoreChat(key) {
  chatStorageKey.value = key
  try {
    const raw = localStorage.getItem(key)
    if (!raw) return
    const parsed = JSON.parse(raw)
    if (Array.isArray(parsed.messages)) {
      chatMessages.value = parsed.messages
    }
    if (typeof parsed.earphoneMode === 'boolean') {
      earphoneMode.value = parsed.earphoneMode
    }
  } catch {
    // 忽略损坏缓存
  }
}

function clearChat() {
  stopAudio()
  chatMessages.value = []
  if (chatStorageKey.value) {
    localStorage.removeItem(chatStorageKey.value)
  }
}

watch(earphoneMode, persistChat)

const starterPrompts = [
  '最近复习好累，有点没动力',
  '今天压力有点大，想缓 10 分钟',
  '帮我看看最近做什么最投入',
  '今天整体状态还不错'
]

const recoveryOptions = [
  { value: 'helped', label: '感觉有帮助' },
  { value: 'neutral', label: '感觉一般' },
  { value: 'worse', label: '不太合适' }
]

function stopAudio() {
  if (activeAudio) {
    activeAudio.pause()
    activeAudio = null
  }
  if (activeAudioUrl) {
    URL.revokeObjectURL(activeAudioUrl)
    activeAudioUrl = ''
  }
  if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
    window.speechSynthesis.cancel()
  }
  speaking.value = false
}

async function speakText(text) {
  if (speaking.value) {
    stopAudio()
    return
  }
  error.value = ''
  speaking.value = true
  try {
    const blob = await apiFetchBlob('/companion/tts', {
      method: 'POST',
      body: JSON.stringify({ text })
    })
    activeAudioUrl = URL.createObjectURL(blob)
    activeAudio = new Audio(activeAudioUrl)
    activeAudio.onended = () => stopAudio()
    activeAudio.onerror = () => stopAudio()
    await activeAudio.play()
  } catch (err) {
    stopAudio()
    error.value = err.message || '语音播放失败，请检查系统音量'
  }
}

async function sendChat(presetText) {
  const content = (presetText ?? chatInput.value).trim()
  if (!content || sendingChat.value) return
  error.value = ''
  message.value = ''
  const history = chatMessages.value.slice(-6).map((m) => ({
    role: m.role,
    content: m.content
  }))
  chatMessages.value.push({ role: 'user', content })
  persistChat()
  if (!presetText) chatInput.value = ''
  sendingChat.value = true
  try {
    const res = await apiRequest('/companion/chat', {
      method: 'POST',
      body: JSON.stringify({
        message: content,
        history,
        mode: earphoneMode.value ? 'earphone_brief' : 'text'
      })
    })
    chatMessages.value.push({
      role: 'assistant',
      content: res.reply,
      follow_up_question: res.follow_up_question,
      suggested_actions: res.suggested_actions,
      source: res.source,
      evidence_used: res.evidence_used,
      device_mode: res.device_mode
    })
    persistChat()
    if (earphoneMode.value) {
      speakText(res.reply)
    }
  } catch (e) {
    error.value = e.message
  } finally {
    sendingChat.value = false
  }
}

async function quickLogAction(act) {
  error.value = ''
  message.value = ''
  try {
    const idempotencyKey =
      typeof crypto !== 'undefined' && crypto.randomUUID
        ? crypto.randomUUID()
        : `chat-act-${Date.now()}`
    await apiRequest('/activities', {
      method: 'POST',
      body: JSON.stringify({
        idempotency_key: idempotencyKey,
        activity_type: act.category === 'movement' ? 'walking' : act.category === 'rest' ? 'rest' : 'creative',
        title: act.title,
        started_at: new Date().toISOString(),
        duration_minutes: act.duration_minutes || 15
      })
    })
    message.value = `已将「${act.title}」加入今日活动时间线`
  } catch (e) {
    error.value = e.message
  }
}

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
    const [me, recs] = await Promise.all([
      apiRequest('/me'),
      apiRequest('/recommendations')
    ])
    restoreChat(`mindmate_chat_${me.id}`)
    recommendations.value = recs
  } catch (e) {
    error.value = e.message
  }
}

async function generateRecommendation() {
  error.value = ''
  message.value = ''
  generating.value = true
  try {
    const reqInit =
      availableMinutes.value != null
        ? { method: 'POST', body: JSON.stringify({ available_minutes: availableMinutes.value }) }
        : { method: 'POST' }
    const item = await apiRequest('/recommendations/generate', reqInit)
    recommendations.value.unshift(item)
    message.value = '已结合历史反馈与偏好生成建议，你可以接受、调整或拒绝。'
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

onBeforeUnmount(() => {
  stopAudio()
})

onMounted(loadRecommendations)
</script>
