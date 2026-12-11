<template>
  <div
    v-if="open && mobile"
    class="assistant-backdrop"
    @click="$emit('close')"
  />
  <section
    v-show="open"
    id="portal-assistant"
    ref="panel"
    class="assistant-panel"
    :class="`assistant-panel-${layout}`"
    role="dialog"
    :aria-modal="mobile ? 'true' : 'false'"
    aria-labelledby="assistant-title"
    @keydown="onKeydown"
  >
    <header class="assistant-header">
      <AssistantMascot class="assistant-brand-icon" />
      <div class="assistant-heading">
        <h2 id="assistant-title">
          포털 도우미
        </h2>
      </div>
      <button
        type="button"
        class="assistant-icon-button"
        aria-label="현재 대화 새로 시작"
        :disabled="busy"
        @click="newConversation"
      >
        <span
          class="mdi mdi-comment-plus-outline"
          aria-hidden="true"
        />
      </button>
      <button
        ref="closeButton"
        type="button"
        class="assistant-icon-button"
        aria-label="도우미 닫기"
        @click="$emit('close')"
      >
        <span
          class="mdi mdi-close"
          aria-hidden="true"
        />
      </button>
    </header>

    <div class="assistant-toolbar">
      <div
        class="assistant-mode"
        role="group"
        aria-label="AI 질문 범위"
      >
        <button
          type="button"
          :aria-pressed="engine === 'remote' && scopeMode === 'screen'"
          :class="{ active: engine === 'remote' && scopeMode === 'screen' }"
          :disabled="service === 'portal'"
          @click="selectScreen"
        >
          화면 안내
        </button>
        <button
          type="button"
          :aria-pressed="engine === 'remote' && scopeMode === 'portal'"
          :class="{ active: engine === 'remote' && scopeMode === 'portal' }"
          @click="selectPortal"
        >
          AI 데이터 질의
        </button>
      </div>
      <span class="assistant-engine-note">{{ engine === 'local' ? '기본 안내 · AI 연결 없음' : sessionResetting ? '이전 대화 정리 중…' : connecting ? 'AI 연결 확인 중…' : remoteReady ? 'AI 연결됨' : 'AI 연결 필요' }}</span>
    </div>
    <div class="assistant-scope">
      <strong class="assistant-scope-title">{{ engine === 'local' ? '기본 안내' : scopeMode === 'screen' ? '현재 화면 안내' : `${areaProfile.shortName} 데이터 질의` }}</strong>
      <p v-if="scopeMode === 'screen'">
        <span
          class="mdi mdi-map-marker-outline"
          aria-hidden="true"
        />{{ currentContext?.contextLabel || '화면 데이터를 준비하고 있습니다' }}
      </p>
      <p v-else>
        {{ areaProfile.shortName }}의 지역별 데이터와 지표를 물어보세요.
      </p>
      <small v-if="engine === 'local'">화면 이용방법을 안내합니다.</small>
    </div>

    <div
      v-if="connectionError"
      class="assistant-banner"
      role="status"
    >
      {{ connectionError }}<div class="assistant-connection-actions">
        <button
          type="button"
          :disabled="connecting || sessionResetting"
          @click="connectRemote"
        >
          AI 다시 연결
        </button>
        <button
          type="button"
          @click="selectLocal()"
        >
          기본 안내 사용
        </button>
      </div><button
        type="button"
        class="assistant-banner-close"
        aria-label="연결 안내 닫기"
        @click="connectionError = ''"
      >
        ×
      </button>
    </div>
    <div
      ref="scrollArea"
      class="assistant-messages"
      @scroll="onScroll"
    >
      <div
        v-if="!session.messages.length"
        class="assistant-welcome"
      >
        <div class="assistant-welcome-character">
          <AssistantMascot
            variant="portrait"
            class="assistant-welcome-mascot"
          />
        </div>
        <h3>{{ scopeMode === 'screen' ? '현재 화면에 대해 물어보세요' : '궁금한 내용을 물어보세요' }}</h3>
        <p v-if="engine === 'local'">
          화면 이용방법을 안내합니다.
        </p>
        <div class="assistant-suggestion-heading">
          <span
            role="status"
            aria-live="polite"
          >{{ suggestionSource === 'fixed' ? '대표 질문' : suggestionStatus === 'loading' ? '추천 질문 준비 중' : suggestionSource === 'ai' ? 'AI 추천 질문' : '기본 추천 질문' }}</span>
          <button
            v-if="suggestionKey"
            type="button"
            :disabled="suggestionStatus === 'loading'"
            aria-label="AI 추천 질문 다시 불러오기"
            @click="refreshSuggestions"
          >
            <span
              class="mdi mdi-refresh"
              aria-hidden="true"
            /> 다시 추천
          </button>
        </div>
        <div
          class="assistant-suggestions"
          :aria-busy="suggestionStatus === 'loading'"
        >
          <button
            v-for="question in suggestions"
            :key="question"
            type="button"
            @click="draftQuestion(question)"
          >
            {{ question }}<span
              class="mdi mdi-arrow-top-right"
              aria-hidden="true"
            />
          </button>
        </div>
      </div>

      <article
        v-for="message in session.messages"
        :id="message.id"
        :key="message.id"
        class="assistant-message"
        :class="message.role"
      >
        <div class="assistant-message-label">
          <AssistantMascot
            v-if="message.role === 'assistant'"
            class="assistant-reply-mascot"
          />
          {{ message.role === 'user' ? '나' : message.engine === 'remote' ? 'AI 도우미' : '기본 안내' }}<span
            v-if="message.context"
            class="assistant-message-context"
          >{{ message.context.contextLabel }}</span>
        </div>
        <AssistantMarkdown
          v-if="message.content && message.role === 'assistant'"
          class="assistant-message-text"
          :content="message.content"
          :sources="message.status === 'complete' ? message.sources : []"
        />
        <div
          v-else-if="message.content"
          class="assistant-message-text"
        >
          {{ message.content }}
        </div>
        <div
          v-if="message.status === 'pending' && !message.content"
          class="assistant-typing"
          aria-hidden="true"
        >
          <i /><i /><i />
        </div>
        <p
          v-if="message.status === 'pending' && message.progress && !message.content"
          class="assistant-progress"
        >
          {{ message.progress }}
        </p>
        <div
          v-for="(block, index) in message.richBlocks"
          :key="index"
          class="assistant-data-card"
        >
          <h4>
            <AssistantMarkdown
              :content="block.text"
              inline
            />
          </h4>
          <AssistantMarkdown
            v-if="block.description"
            :content="block.description"
            class="assistant-card-description"
          />
          <dl v-if="block.items.length">
            <template
              v-for="(item, i) in block.items"
              :key="i"
            >
              <dt>{{ item.label }}</dt><dd>{{ item.value }}</dd>
            </template>
          </dl>
          <button
            v-for="action in block.actions"
            :key="action"
            type="button"
            class="assistant-text-action"
            @click="draftQuestion(action)"
          >
            {{ action }}
          </button>
        </div>
        <div
          v-for="section in message.sections"
          :key="section.id"
          class="assistant-data-card"
        >
          <h4>{{ section.label }}</h4><div class="assistant-data-meta">
            {{ [section.scope, section.period].filter(Boolean).join(' · ') }}
          </div>
          <dl>
            <template
              v-for="(item, i) in section.items"
              :key="i"
            >
              <dt>{{ item.label }}</dt><dd>{{ displayValue(item, section) }}{{ item.unit ? ` ${item.unit}` : '' }}</dd>
            </template>
          </dl>
          <p
            v-if="section.note"
            class="assistant-card-note"
          >
            {{ section.note }}
          </p>
        </div>
        <div
          v-if="message.links?.length"
          class="assistant-links"
        >
          <router-link
            v-for="link in message.links"
            :key="link.path"
            :to="link.path"
            @click="onNavigate"
          >
            {{ link.label }}<span
              class="mdi mdi-arrow-right"
              aria-hidden="true"
            />
          </router-link>
        </div>
        <details
          v-if="message.context && message.role === 'assistant'"
          class="assistant-context-details"
        >
          <summary>답변 기준 · {{ formatTime(message.context.capturedAt) }}</summary><p>{{ message.context.dataNote }}</p><p>질문 당시의 화면 스냅샷입니다. 이후 조건 변경은 반영되지 않습니다.</p>
        </details>
        <details
          v-if="message.sources?.length"
          class="assistant-sources"
        >
          <summary>답변 출처 {{ message.sources.length }}건</summary><div
            v-for="(source, index) in message.sources"
            :key="index"
            class="assistant-source"
          >
            <a
              v-if="sourceDocumentUrl(source)"
              :href="sourceDocumentUrl(source)"
              target="_blank"
              rel="noopener noreferrer"
            >{{ index + 1 }}. {{ source.document_title || '출처 문서' }}<span class="assistant-source-open">원문 보기</span><span
              class="mdi mdi-open-in-new"
              aria-hidden="true"
            /></a><strong v-else>{{ index + 1 }}. {{ source.document_title || '출처 문서' }}</strong>
            <span v-if="source.page_number != null"> · {{ source.page_number }}쪽</span>
            <details v-if="source.chunk_content" class="assistant-source-excerpt">
              <summary>참고 내용 보기</summary>
              <p>{{ String(source.chunk_content) }}</p>
            </details>
          </div>
        </details>
        <div
          v-if="message.status === 'error' || message.status === 'cancelled'"
          class="assistant-message-error"
          role="status"
        >
          {{ message.error }}<button
            v-if="message.status === 'error'"
            type="button"
            @click="draftQuestion(message.question)"
          >
            질문 다시 입력
          </button>
          <button
            v-if="message.status === 'error' && message.engine === 'remote'"
            type="button"
            @click="selectLocal(message.question)"
          >
            기본 안내로 질문하기
          </button>
        </div>
        <div
          v-if="message.role === 'assistant' && message.status === 'complete'"
          class="assistant-message-actions"
        >
          <button
            type="button"
            :aria-pressed="message.vote === 'like'"
            :disabled="message.feedbackBusy"
            @click="vote(message, 'like')"
          >
            <span
              class="mdi mdi-thumb-up-outline"
              aria-hidden="true"
            /> 도움 됨
          </button>
          <button
            type="button"
            :aria-pressed="message.vote === 'dislike'"
            :disabled="message.feedbackBusy"
            @click="vote(message, 'dislike')"
          >
            <span
              class="mdi mdi-thumb-down-outline"
              aria-hidden="true"
            /> 아쉬워요
          </button>
          <small v-if="message.vote">{{ message.feedbackRemote ? '의견을 전달했습니다' : '이 대화에서 표시됩니다' }}</small>
          <small
            v-if="message.feedbackError"
            role="status"
          >{{ message.feedbackError }}</small>
        </div>
        <form
          v-if="message.dislikeOpen"
          class="assistant-feedback-form"
          @submit.prevent="vote(message, 'dislike', message.dislikeReason)"
        >
          <label :for="`${message.id}-reason`">어떤 점이 아쉬웠나요?</label>
          <select
            :id="`${message.id}-reason`"
            v-model="message.dislikeReason"
            required
          >
            <option value="">
              사유를 선택해 주세요
            </option><option value="incorrect_or_incomplete">
              답변이 정확하지 않아요
            </option><option value="irrelevant_sources">
              출처가 관련 없어요
            </option><option value="missing_information">
              필요한 정보가 부족해요
            </option><option value="style_or_tone">
              표현이 이해하기 어려워요
            </option><option value="other">
              기타
            </option>
          </select>
          <label
            v-if="message.dislikeReason === 'other'"
            :for="`${message.id}-comment`"
          >의견</label>
          <textarea
            v-if="message.dislikeReason === 'other'"
            :id="`${message.id}-comment`"
            v-model="message.feedbackComment"
            maxlength="2000"
            required
            rows="2"
          />
          <button
            type="submit"
            :disabled="message.feedbackBusy || !message.dislikeReason || (message.dislikeReason === 'other' && !message.feedbackComment?.trim())"
          >
            의견 전달
          </button><button
            type="button"
            @click="message.dislikeOpen = false"
          >
            취소
          </button>
        </form>
        <div
          v-if="message.role === 'assistant' && message.status === 'complete' && message === session.messages[session.messages.length - 1]"
          class="assistant-followups"
        >
          <button
            v-for="q in screenGuideQuestions(message.context?.service, message.followUps).slice(0, 3)"
            :key="q"
            type="button"
            @click="draftQuestion(q)"
          >
            {{ q }}
          </button>
        </div>
      </article>
    </div>
    <div
      class="assistant-announcement sr-only"
      role="status"
      aria-live="polite"
    >
      {{ announcement }}
    </div>
    <footer class="assistant-composer">
      <p
        v-if="busy && pendingKey !== sessionKey"
        class="assistant-busy-note"
      >
        이전 대화의 답변을 작성 중입니다.
      </p>
      <form @submit.prevent="send">
        <label
          class="sr-only"
          for="assistant-question"
        >질문 입력</label>
        <textarea
          id="assistant-question"
          ref="input"
          v-model="session.draft"
          rows="2"
          maxlength="2000"
          :placeholder="scopeMode === 'screen' ? '현재 화면에서 궁금한 점을 물어보세요' : '어떤 정보를 찾고 계신가요?'"
          @keydown="onInputKeydown"
        />
        <button
          v-if="busy"
          type="button"
          class="assistant-send"
          aria-label="답변 생성 중지"
          @click="cancel"
        >
          <span
            class="mdi mdi-stop"
            aria-hidden="true"
          />
        </button>
        <button
          v-else
          type="submit"
          class="assistant-send"
          aria-label="질문 보내기"
          :disabled="!session.draft.trim() || (scopeMode === 'screen' && !currentContext) || (engine === 'remote' && (connecting || !remoteReady || (scopeMode === 'screen' && !allowDemoContext)))"
        >
          <span
            class="mdi mdi-arrow-up"
            aria-hidden="true"
          />
        </button>
      </form>
      <div class="assistant-composer-note">
        <span>Enter 전송 · Shift+Enter 줄바꿈</span><span>{{ session.draft.length }}/2,000</span>
      </div>
      <small class="assistant-session-note">새로고침하면 대화가 초기화됩니다.</small>
    </footer>
  </section>
</template>

<script setup>
import { region as areaProfile } from '@/utils/region.mjs'
import { ref, shallowRef, reactive, computed, watch, nextTick, onMounted, onBeforeUnmount } from 'vue'
import { useRoute } from 'vue-router'
import { assistantContext, captureAssistantContext, serviceForRoute } from '@/assistant/context'
import { PORTAL_QUESTIONS, DATA_QUERY_QUESTIONS, screenGuideQuestions, answerLocally, sourceDocumentUrl, normalizeRichResponse } from '@/assistant/knowledge.mjs'
import { getAssistantHealth, getAssistantSuggestions, createConversation, streamAssistantMessage, sendAssistantFeedback, clearAssistantSession } from '@/assistant/transport'
import AssistantMascot from './AssistantMascot.vue'
import AssistantMarkdown from './AssistantMarkdown.vue'
import { formatMetricNumber } from '@/utils/displayNumber.mjs'

const props = defineProps({ open: Boolean, request: { type: Object, required: true }, layout: { type: String, default: 'modal' } })
const emit = defineEmits(['close'])
const route = useRoute()
const engine = ref('remote')
const scopeMode = ref(serviceForRoute(route.path) === 'portal' ? 'portal' : 'screen')
const preferredScope = ref('screen')
const service = computed(() => serviceForRoute(route.path))
const sessionKey = computed(() => `${engine.value}:${scopeMode.value === 'screen' ? service.value : 'portal'}`)
const sessions = reactive(Object.fromEntries(['local', 'remote'].flatMap(mode => ['portal', 'settlement', 'population', 'commerce', 'land'].map(s => [`${mode}:${s}`, { messages: [], draft: '', conversationId: null, conversationContextKey: null }]))))
const session = computed(() => sessions[sessionKey.value])
const currentContext = computed(() => {
  const data = assistantContext.value
  return data?.service === service.value && data?.route === route.path.replace(/\/$/, '') ? data : null
})
const basicSuggestions = computed(() => {
  if (engine.value === 'remote' && scopeMode.value === 'portal') return DATA_QUERY_QUESTIONS[service.value]
  return scopeMode.value === 'screen' && currentContext.value?.suggestedQuestions?.length ? currentContext.value.suggestedQuestions : PORTAL_QUESTIONS
})
const connectionError = ref('')
const connecting = ref(false)
const remoteReady = ref(false)
const allowDemoContext = ref(false)
const controller = shallowRef(null)
const busy = computed(() => !!controller.value)
const pendingKey = ref('')
const announcement = ref('')
const panel = ref(null)
const input = ref(null)
const closeButton = ref(null)
const scrollArea = ref(null)
const nearBottom = ref(true)
const mobile = computed(() => props.layout === 'modal')
// A lazy-mounted panel may have missed an authentication event before its first open.
// Clear a surviving remote cookie before any new remote work, including after reload.
const sessionResetRequired = ref(true)
const sessionResetting = ref(false)
let sessionResetPromise = null
let sessionResetController = null
let identityEpoch = 0
let disposed = false
const feedbackControllers = new Set()
let healthController = null
let healthGeneration = 0
let healthTimeout = null
let originalOverflow = null
let inertSiblings = []
let messageCounter = 0
const suggestionResult = shallowRef({ key: '', status: 'idle', questions: [] })
const suggestionCache = new Map()
let suggestionController = null
let suggestionGeneration = 0
let suggestionDelay = null
let suggestionTimeout = null
const suggestionKey = computed(() => {
  // Data-query starters are the approved questions for this page. Only screen
  // guidance generates new recommendations from its selected data.
  if (scopeMode.value === 'portal') return ''
  if (!props.open || engine.value !== 'remote' || sessionResetRequired.value || !remoteReady.value || connecting.value || busy.value || session.value.messages.length) return ''
  if (!allowDemoContext.value || !currentContext.value) return ''
  return `screen:${contextKey(currentContext.value)}`
})
const suggestionStatus = computed(() => suggestionKey.value && suggestionResult.value.key === suggestionKey.value ? suggestionResult.value.status : 'idle')
const suggestionSource = computed(() => engine.value === 'remote' && scopeMode.value === 'portal' ? 'fixed' : suggestionStatus.value === 'ready' ? 'ai' : 'basic')
const suggestions = computed(() => {
  const questions = suggestionSource.value === 'ai' ? suggestionResult.value.questions : basicSuggestions.value
  return scopeMode.value === 'screen' ? screenGuideQuestions(service.value, questions, true) : questions
})

const displayValue = (item, section = {}) => {
  if (typeof item.value !== 'number') return item.value
  const unit = item.unit || section.label?.match(/\(([^()]*)\)$/)?.[1] || ''
  return formatMetricNumber(item.value, unit, { average: /평균/.test(`${item.label || ''} ${section.label || ''}`) })
}
const formatTime = value => new Date(value).toLocaleTimeString('ko-KR', { hour: '2-digit', minute: '2-digit' })
const newId = () => `assistant-${Date.now()}-${++messageCounter}`
const screenUnsupported = 'AI 서버가 현재 화면 전달을 지원하지 않습니다. 화면 문맥을 빼고 전송하지 않습니다. AI 데이터 질의를 선택하거나 기본 안내를 이용해 주세요.'
const sessionResetError = '이전 대화 세션을 정리하지 못했습니다. AI 다시 연결을 눌러 다시 시도해 주세요. 기본 안내는 이용할 수 있습니다.'

function resetRemoteSession() {
  if (!sessionResetRequired.value) return Promise.resolve(true)
  if (sessionResetPromise) return sessionResetPromise
  const requestController = new AbortController()
  sessionResetController = requestController
  sessionResetting.value = true
  const timeout = setTimeout(() => requestController.abort(), 20000)
  const pending = Promise.resolve().then(async () => {
    try {
      await clearAssistantSession({ signal: requestController.signal })
      if (disposed || requestController.signal.aborted) return false
      sessionResetRequired.value = false
      connectionError.value = ''
      return true
    } catch {
      if (!disposed) { connectionError.value = sessionResetError; announcement.value = sessionResetError }
      return false
    } finally {
      clearTimeout(timeout)
      if (sessionResetController === requestController) { sessionResetController = null; sessionResetting.value = false }
      if (sessionResetPromise === pending) sessionResetPromise = null
    }
  })
  sessionResetPromise = pending
  return pending
}

function onAuthChanged() {
  const epoch = ++identityEpoch
  sessionResetRequired.value = true
  remoteReady.value = false
  allowDemoContext.value = false
  controller.value?.abort()
  controller.value = null
  pendingKey.value = ''
  stopHealthCheck()
  stopSuggestions()
  for (const request of feedbackControllers) request.abort()
  feedbackControllers.clear()
  suggestionCache.clear()
  suggestionResult.value = { key: '', status: 'idle', questions: [] }
  for (const key of Object.keys(sessions)) sessions[key] = { messages: [], draft: '', conversationId: null, conversationContextKey: null }
  connectionError.value = ''
  nearBottom.value = true
  announcement.value = '로그인 상태가 변경되어 이전 대화와 작성 중인 질문을 지웠습니다.'
  resetRemoteSession().then(cleared => {
    if (cleared && epoch === identityEpoch && !disposed) connectRemote(false)
  })
}

function contextKey(context) {
  // Capture times and UI-only metadata do not change the reference document.
  // Keep arrays in screen order, but ignore object property insertion order.
  const transient = new Set(['capturedAt', 'contextVersion', 'route', 'suggestedQuestions'])
  const stable = value => Array.isArray(value) ? value.map(stable)
    : value && typeof value === 'object' ? Object.fromEntries(Object.keys(value).sort().map(key => [key, stable(value[key])]))
      : typeof value === 'string' ? value.trim() : value
  return JSON.stringify(stable(Object.fromEntries(Object.entries(context).filter(([key]) => !transient.has(key)))))
}

function stopSuggestions() {
  ++suggestionGeneration
  suggestionController?.abort()
  suggestionController = null
  if (suggestionDelay !== null) clearTimeout(suggestionDelay)
  if (suggestionTimeout !== null) clearTimeout(suggestionTimeout)
  suggestionDelay = null
  suggestionTimeout = null
}

function scheduleSuggestions(key, force = false) {
  stopSuggestions()
  suggestionResult.value = { key, status: 'idle', questions: [] }
  if (!key) return
  const cached = suggestionCache.get(key)
  if (!force && cached && Date.now() - cached.createdAt < 10 * 60 * 1000) {
    suggestionCache.delete(key)
    suggestionCache.set(key, cached)
    suggestionResult.value = { key, status: 'ready', questions: cached.questions }
    return
  }
  suggestionCache.delete(key)
  suggestionResult.value = { key, status: 'loading', questions: [] }
  const generation = suggestionGeneration
  suggestionDelay = setTimeout(async () => {
    suggestionDelay = null
    if (key !== suggestionKey.value || generation !== suggestionGeneration) return
    const context = scopeMode.value === 'screen' ? captureAssistantContext(route.path) : undefined
    const requestScope = { mode: scopeMode.value }
    if (scopeMode.value === 'screen' && (!context || context.service !== service.value || `screen:${contextKey(context)}` !== key)) {
      suggestionResult.value = { key, status: 'error', questions: [] }
      return
    }
    const requestController = new AbortController()
    suggestionController = requestController
    const timeout = setTimeout(() => {
      if (generation !== suggestionGeneration) return
      ++suggestionGeneration
      requestController.abort()
      suggestionController = null
      suggestionTimeout = null
      suggestionResult.value = { key, status: 'error', questions: [] }
    }, 65000)
    suggestionTimeout = timeout
    try {
      const result = await getAssistantSuggestions({ ...requestScope, ...(context ? { context } : {}), signal: requestController.signal })
      if (generation !== suggestionGeneration || requestController.signal.aborted || key !== suggestionKey.value) return
      suggestionCache.set(key, { questions: result.questions, createdAt: Date.now() })
      while (suggestionCache.size > 20) suggestionCache.delete(suggestionCache.keys().next().value)
      suggestionResult.value = { key, status: 'ready', questions: result.questions }
    } catch {
      if (generation === suggestionGeneration && key === suggestionKey.value) suggestionResult.value = { key, status: 'error', questions: [] }
    } finally {
      clearTimeout(timeout)
      if (generation === suggestionGeneration) { suggestionController = null; suggestionTimeout = null }
    }
  }, 800)
}

function refreshSuggestions() {
  if (suggestionKey.value && suggestionStatus.value !== 'loading') scheduleSuggestions(suggestionKey.value, true)
}

watch(suggestionKey, key => scheduleSuggestions(key), { immediate: true, flush: 'sync' })

watch(() => props.request.id, async () => {
  if (props.request.question) {
    if (service.value !== 'portal') selectScreen()
    else selectPortal()
    session.value.draft = String(props.request.question).slice(0, 2000)
  }
  await nextTick()
  if (props.open) input.value?.focus()
}, { immediate: true })
watch(service, value => {
  scopeMode.value = value === 'portal' ? 'portal' : preferredScope.value
  if (props.open && engine.value === 'remote') connectRemote(false)
})
watch(() => props.open, async value => {
  if (value) {
    if (engine.value === 'remote') connectRemote()
    await nextTick()
    if (props.open) input.value?.focus()
  } else stopHealthCheck()
}, { immediate: true })
watch([() => props.open, mobile], updateModal)
watch(() => route.fullPath, () => nextTick(updateModal))
watch(() => session.value.messages.map(m => `${m.content?.length}:${m.status}:${m.sections?.length}`).join('|'), async () => {
  if (nearBottom.value) { await nextTick(); if (scrollArea.value) scrollArea.value.scrollTop = scrollArea.value.scrollHeight }
})
watch(sessionKey, async () => { nearBottom.value = true; await nextTick(); if (scrollArea.value) scrollArea.value.scrollTop = scrollArea.value.scrollHeight })

async function connectRemote(force = true) {
  if (disposed || !props.open || engine.value !== 'remote' || connecting.value) return
  const epoch = identityEpoch
  if (sessionResetRequired.value && !await resetRemoteSession()) return
  if (disposed || epoch !== identityEpoch || !props.open || engine.value !== 'remote' || connecting.value) return
  if (remoteReady.value && !force) {
    connectionError.value = scopeMode.value === 'screen' && !allowDemoContext.value ? screenUnsupported : ''
    return
  }
  connecting.value = true
  remoteReady.value = false
  connectionError.value = ''
  healthController = new AbortController()
  const generation = ++healthGeneration
  const requestController = healthController
  const timeout = setTimeout(() => requestController.abort(), 20000)
  healthTimeout = timeout
  try {
    const health = await getAssistantHealth({ signal: requestController.signal })
    if (generation !== healthGeneration) return
    if (health.status !== 'ready') throw new Error('not_ready')
    allowDemoContext.value = health.allowDemoContext === true
    remoteReady.value = true
    connectionError.value = scopeMode.value === 'screen' && !allowDemoContext.value ? screenUnsupported : ''
    announcement.value = connectionError.value || 'AI에 연결되었습니다. 질문을 보내 주세요.'
  } catch (error) {
    if (generation === healthGeneration) {
      connectionError.value = 'AI에 연결할 수 없습니다. 다시 연결하거나 기본 안내를 직접 선택해 주세요. 작성 중인 질문은 유지됩니다.'
      announcement.value = connectionError.value
    }
  } finally {
    clearTimeout(timeout)
    if (generation === healthGeneration) { connecting.value = false; healthController = null; healthTimeout = null }
  }
}

function stopHealthCheck() {
  ++healthGeneration
  healthController?.abort()
  if (healthTimeout !== null) clearTimeout(healthTimeout)
  healthTimeout = null
  healthController = null
  connecting.value = false
}
function selectAiScope(scope) {
  const carryDraft = engine.value === 'local' && scopeMode.value === scope ? session.value.draft : null
  engine.value = 'remote'
  preferredScope.value = scope
  scopeMode.value = scope
  if (carryDraft !== null) session.value.draft = carryDraft
  return connectRemote()
}
function selectScreen() { return selectAiScope(service.value === 'portal' ? 'portal' : 'screen') }
function selectPortal() { return selectAiScope('portal') }
function selectLocal(question) {
  const draft = typeof question === 'string' ? question : session.value.draft
  stopHealthCheck()
  engine.value = 'local'
  connectionError.value = ''
  if (draft) session.value.draft = draft.slice(0, 2000)
  announcement.value = '기본 안내를 선택했습니다. AI가 아닌 준비된 정보로 답변합니다.'
  nextTick(() => { if (props.open) input.value?.focus() })
}

function draftQuestion(question) { session.value.draft = question.slice(0, 2000); nextTick(() => input.value?.focus()) }
function onInputKeydown(event) {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing && event.keyCode !== 229) { event.preventDefault(); send() }
}
function onScroll() {
  const el = scrollArea.value
  nearBottom.value = el.scrollHeight - el.scrollTop - el.clientHeight < 90
}
function newConversation() { if (!busy.value) { session.value.messages = []; session.value.conversationId = null; session.value.conversationContextKey = null; session.value.draft = ''; input.value?.focus() } }
function cancel() { controller.value?.abort() }
function onNavigate() { if (mobile.value) emit('close') }

async function send() {
  const question = session.value.draft.trim()
  if (busy.value || !question) return
  if (engine.value === 'remote') {
    if (sessionResetRequired.value) { announcement.value = sessionResetting.value ? '이전 대화 세션을 정리하고 있습니다.' : sessionResetError; return }
    if (connecting.value) { announcement.value = 'AI 연결을 확인하고 있습니다. 질문은 그대로 유지됩니다.'; return }
    if (!remoteReady.value) {
      connectionError.value = 'AI 연결을 먼저 확인해 주세요. 다시 연결하거나 기본 안내를 직접 선택할 수 있습니다.'
      return
    }
    if (scopeMode.value === 'screen' && !allowDemoContext.value) { connectionError.value = screenUnsupported; return }
  }
  const context = scopeMode.value === 'screen' ? captureAssistantContext(route.path) : null
  if (scopeMode.value === 'screen' && (!context || context.service !== service.value)) {
    announcement.value = '현재 화면 데이터를 준비하고 있습니다. 화면이 표시된 뒤 다시 보내 주세요. 질문은 그대로 유지됩니다.'
    return
  }
  const target = session.value
  const epoch = identityEpoch
  const requestEngine = engine.value
  const requestScope = { mode: scopeMode.value }
  const requestContextKey = context ? contextKey(context) : 'portal'
  const requestController = new AbortController()
  controller.value = requestController
  pendingKey.value = sessionKey.value
  target.draft = ''
  // Keep memory bounded while preserving complete question/answer pairs.
  if (target.messages.length >= 60) target.messages.splice(0, 2)
  target.messages.push({ id: newId(), role: 'user', content: question, context, status: 'complete' })
  const reply = reactive({ id: newId(), role: 'assistant', engine: requestEngine, content: '', context, question, status: 'pending', sections: [], links: [], sources: [], followUps: [], richBlocks: [], remoteId: null, vote: null })
  target.messages.push(reply)
  nearBottom.value = true
  announcement.value = '답변을 준비하고 있습니다.'
  try {
    if (requestEngine === 'local') {
      nearBottom.value = false
      Object.assign(reply, answerLocally(question, context))
      await nextTick()
      if (epoch !== identityEpoch) return
      const article = document.getElementById(reply.id)
      if (article && scrollArea.value && pendingKey.value === sessionKey.value) {
        scrollArea.value.scrollTop += article.getBoundingClientRect().top - scrollArea.value.getBoundingClientRect().top - 8
      }
    } else {
      if (!target.conversationId || target.conversationContextKey !== requestContextKey) {
        if (context) {
          reply.progress = '화면 자료를 준비하고 있습니다. 잠시만 기다려 주세요.'
          announcement.value = reply.progress
        }
        const created = await createConversation({ ...requestScope, context: context || undefined, signal: requestController.signal })
        if (epoch !== identityEpoch) return
        if (requestController.signal.aborted) throw new DOMException('요청을 취소했습니다.', 'AbortError')
        target.conversationId = created.id
        target.conversationContextKey = requestContextKey
      }
      reply.progress = 'AI가 답변을 작성하고 있습니다.'
      announcement.value = reply.progress
      await streamAssistantMessage({
        ...requestScope, conversationId: target.conversationId, question, context: context || undefined,
        signal: requestController.signal,
        onEvent: event => {
          if (epoch !== identityEpoch || requestController.signal.aborted) return
          const envelope = event.data
          if (!envelope || typeof envelope !== 'object') return
          if (envelope.type === 'token' && typeof envelope.data === 'string') reply.content += envelope.data
          if (envelope.type === 'sources' && Array.isArray(envelope.data)) reply.sources = envelope.data.filter(s => s && typeof s === 'object').slice(0, 20)
          if (['follow_up', 'follow_up_questions'].includes(envelope.type) && Array.isArray(envelope.data)) reply.followUps = envelope.data.filter(s => typeof s === 'string').slice(0, 3)
          if (envelope.type === 'metadata') { reply.remoteId = envelope.data?.message_id || reply.remoteId; reply.traceId = envelope.data?.langfuse_trace_id }
          if (envelope.type === 'rich_response') {
            const rich = normalizeRichResponse(envelope.data)
            reply.richBlocks = rich.blocks
            if (!reply.content && rich.text) reply.content = rich.text
          }
        },
      })
      if (epoch !== identityEpoch) return
      if (requestController.signal.aborted) throw new DOMException('요청을 취소했습니다.', 'AbortError')
      if (!reply.content.trim() && !reply.richBlocks.length) throw new Error('empty_response')
    }
    reply.status = 'complete'
    announcement.value = '답변이 완료되었습니다.'
  } catch (error) {
    if (epoch !== identityEpoch) return
    const cancelled = requestController.signal.aborted || error.name === 'AbortError'
    reply.status = cancelled ? 'cancelled' : 'error'
    reply.error = cancelled ? '답변 생성을 중지했습니다. 표시된 내용은 일부일 수 있습니다.'
      : error.code === 'login_required' ? '관리자 세션이 만료되었습니다. 관리자 페이지에서 다시 로그인해 주세요.'
      : error.status === 401 ? '상담 세션이 만료되었습니다. 새 대화로 다시 질문해 주세요.'
        : error.code === 'context_not_supported' ? 'AI 서버가 현재 화면 전달을 지원하지 않습니다. 화면 문맥을 빼고 다시 보내지 않았습니다. 기본 안내를 선택하거나 AI 연결 설정을 확인해 주세요.'
          : error.code === 'context_changed' ? '현재 화면과 준비된 자료가 일치하지 않습니다. 질문을 다시 보내면 현재 화면 자료를 새로 준비합니다.'
            : error.code === 'screen_document_not_ready' ? '화면 자료 준비를 마치지 못했습니다. 질문을 다시 보내면 화면 자료를 새로 준비합니다.'
              : error.code === 'screen_document_timeout' ? '화면 자료 준비 시간이 초과되었습니다. 잠시 후 질문을 다시 보내 주세요.'
                : '답변을 완료하지 못했습니다. 표시된 내용은 일부일 수 있습니다. 연결을 확인한 뒤 질문을 다시 입력해 주세요.'
    if (!target.draft) target.draft = question
    if (error.status === 401) {
      Object.entries(sessions).filter(([key]) => key.startsWith('remote:')).forEach(([, value]) => { value.conversationId = null; value.conversationContextKey = null })
    }
    if (['context_changed', 'screen_document_not_ready', 'screen_document_timeout'].includes(error.code)) { target.conversationId = null; target.conversationContextKey = null }
    if (error.code === 'context_not_supported') allowDemoContext.value = false
    announcement.value = reply.error
  } finally {
    if (controller.value === requestController) { controller.value = null; pendingKey.value = '' }
  }
}

async function vote(message, rating, reason) {
  const epoch = identityEpoch
  message.feedbackError = ''
  if (!message.remoteId) { message.vote = rating; return }
  if (rating === 'dislike' && !reason) { message.dislikeReason = ''; message.feedbackComment = ''; message.dislikeOpen = true; return }
  message.feedbackBusy = true
  const requestController = new AbortController()
  feedbackControllers.add(requestController)
  try {
    const body = { message_id: message.remoteId, rating, dislike_reasons: rating === 'dislike' ? [reason] : null }
    if (rating === 'dislike' && message.feedbackComment?.trim()) body.comment = message.feedbackComment.trim()
    if (message.traceId) body.langfuse_trace_id = message.traceId
    await sendAssistantFeedback(body, { signal: requestController.signal })
    if (epoch !== identityEpoch || requestController.signal.aborted) return
    message.vote = rating
    message.feedbackRemote = true
    message.dislikeOpen = false
  } catch { if (epoch === identityEpoch && !requestController.signal.aborted) message.feedbackError = '의견을 전달하지 못했습니다.' }
  finally { feedbackControllers.delete(requestController); message.feedbackBusy = false }
}

function updateModal() {
  if (props.open && mobile.value) {
    if (originalOverflow === null) {
      originalOverflow = document.body.style.overflow
      document.body.style.overflow = 'hidden'
    }
    document.querySelectorAll('#app-wrap > :not(.assistant-root)').forEach(el => {
      if (!inertSiblings.some(([sibling]) => sibling === el)) inertSiblings.push([el, el.inert])
      el.inert = true
    })
    if (!panel.value?.contains(document.activeElement)) nextTick(() => input.value?.focus())
  } else {
    if (originalOverflow !== null) document.body.style.overflow = originalOverflow
    originalOverflow = null
    inertSiblings.forEach(([el, wasInert]) => { el.inert = wasInert })
    inertSiblings = []
  }
}
function onKeydown(event) {
  if (event.key === 'Escape') { event.preventDefault(); emit('close'); return }
  if (event.key !== 'Tab' || !mobile.value) return
  const items = [...panel.value.querySelectorAll('button:not(:disabled), a[href], textarea, summary, select, input')].filter(el => el.getClientRects().length)
  const first = items[0], last = items[items.length - 1]
  if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last?.focus() }
  if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first?.focus() }
}
onMounted(() => {
  window.addEventListener('portal:auth-changed', onAuthChanged)
  updateModal()
})
onBeforeUnmount(() => {
  disposed = true
  ++identityEpoch
  window.removeEventListener('portal:auth-changed', onAuthChanged)
  sessionResetController?.abort()
  for (const request of feedbackControllers) request.abort()
  feedbackControllers.clear()
  cancel(); stopHealthCheck(); stopSuggestions()
  if (originalOverflow !== null) document.body.style.overflow = originalOverflow
  inertSiblings.forEach(([el, wasInert]) => { el.inert = wasInert })
})
</script>

<style lang="scss">
.assistant-backdrop { position: fixed; inset: 0; background: #00111c70; z-index: 1090; }
.assistant-panel { position: fixed; z-index: 1100; right: 24px; bottom: 24px; width: 448px; max-width: calc(100vw - 32px); height: min(790px, calc(100dvh - 48px)); display: flex; flex-direction: column; background: var(--as-bg); color: var(--as-text); border: 1px solid var(--as-line); border-radius: 12px; box-shadow: 0 8px 32px #00122130; overflow: hidden; text-align: left; font-size: 14px; font-weight: 400; line-height: 1.6;
  h2, h3, h4, p { margin: 0; } a { color: var(--as-accent); } .sr-only { position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px; overflow: hidden; clip: rect(0,0,0,0); white-space: nowrap; border: 0; }
}
.assistant-panel-docked { inset: 0 0 0 auto; width: var(--assistant-rail-width); max-width: none; height: 100dvh; margin: 0; border: 0; border-left: 1px solid var(--as-line); border-radius: 0; box-shadow: -8px 0 28px #001a3029; }
.assistant-panel-stacked { position: relative; inset: auto; width: 100%; max-width: 960px; height: min(760px, 85dvh); margin: 0 auto; border-top: 1px solid var(--as-line); box-shadow: 0 10px 30px #001a3020; }
.assistant-panel-docked .assistant-header { background: #e8f2fc; }
.assistant-panel-docked .assistant-messages { padding-right: 16px; padding-left: 16px; }
.assistant-panel-docked .assistant-welcome h3 { font-size: 20px; }
.assistant-panel-docked .assistant-composer-note { font-size: 13px; }
.assistant-header { display: flex; align-items: center; gap: 11px; padding: 19px 20px 16px; flex-shrink: 0; border-bottom: 1px solid var(--as-line); }
.assistant-brand-icon { --assistant-mascot-size: 40px; border: 1px solid #d9e5ef; }
.assistant-heading { flex: 1; h2 { font-size: 18px; line-height: 1.4; font-weight: 600; } }
.assistant-icon-button { background: transparent; color: var(--as-muted); border: 0; padding: 5px; font-size: 23px !important; border-radius: 8px; }
.assistant-toolbar { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px; padding: 12px 18px; flex-shrink: 0; }
.assistant-mode { display: flex; padding: 3px; gap: 3px; background: var(--as-panel); border-radius: 10px; button { border: 0; background: transparent; color: var(--as-muted); padding: 5px 11px; border-radius: 7px; font-size: 14px; &.active { background: var(--as-bg); color: var(--as-accent); box-shadow: 0 1px 5px #001a2820; font-weight: 600; } .mdi { margin-left: 4px; } } }
.assistant-engine-note { color: var(--as-muted); font-size: 13px; }
.assistant-scope { position: relative; margin: 0 18px 12px; padding: 11px 12px; border: 1px solid var(--as-line); border-radius: 12px; background: var(--as-panel); flex-shrink: 0; p { font-size: 13px; color: var(--as-muted); margin-top: 7px; padding-right: 0; overflow-wrap: anywhere; } small { display: block; color: var(--as-muted); font-size: 13px; margin-top: 6px; } }
.assistant-scope-title { font-size: 14px; color: var(--as-accent); }
.assistant-data-badge { position: absolute; right: 10px; bottom: 10px; font-size: 13px; color: var(--as-accent); background: var(--as-soft); padding: 2px 5px; border-radius: 4px; }
.assistant-banner { background: var(--as-soft); margin: 0 18px 10px; padding: 10px 30px 10px 12px; border-radius: 9px; font-size: 13px; position: relative; flex-shrink: 0; .assistant-banner-close { position: absolute; right: 6px; top: 3px; background: transparent; border: 0; color: var(--as-text); font-size: 20px; } }
.assistant-connection-actions { display: flex; flex-wrap: wrap; gap: 7px; margin-top: 8px; button { border: 1px solid var(--as-line); border-radius: 6px; background: var(--as-bg); color: var(--as-accent); padding: 5px 8px; font-size: 13px; } }
.assistant-messages { flex: 1; min-height: 0; overflow-y: auto; overscroll-behavior: contain; padding: 8px 20px 22px; scrollbar-width: thin; }
.assistant-welcome { padding-top: 16px; h3 { font-size: 20px; line-height: 1.5; font-weight: 600; white-space: pre-line; margin: 12px 0 10px; letter-spacing: -.025em; } > p { font-size: 13px; color: var(--as-muted); line-height: 1.85; } }
.assistant-welcome-character { display: flex; align-items: center; gap: 12px; }
.assistant-welcome-mascot { --assistant-mascot-size: 72px; --assistant-mascot-radius: 18px; border: 1px solid #e3e9f2; box-shadow: 0 5px 16px #6a41a10a; }
.assistant-suggestion-heading { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-top: 22px; color: var(--as-muted); font-size: 13px; line-height: 1.6; button { display: flex; align-items: center; gap: 3px; flex-shrink: 0; border: 0; padding: 3px 0 3px 6px; color: var(--as-accent); background: transparent; font-size: 13px; } }
.assistant-suggestions { display: flex; flex-direction: column; gap: 8px; margin: 8px 0 20px; button { background: var(--as-panel); color: var(--as-text); border: 1px solid var(--as-line); border-radius: 11px; text-align: left; line-height: 1.6; font-weight: 400; padding: 11px 13px; font-size: 14px; display: flex; justify-content: space-between; gap: 12px; .mdi { color: var(--as-accent); } &:hover { border-color: var(--as-accent); } } }
.assistant-welcome-note { display: flex; gap: 8px; font-size: 13px; color: var(--as-muted); }
.assistant-message { margin: 14px 0 24px; overflow-wrap: anywhere; &.user { margin-left: 30px; .assistant-message-text { background: var(--as-user); border: 1px solid var(--as-line); padding: 11px 13px; border-radius: 13px 13px 3px 13px; } } }
.assistant-message-label { flex-wrap: wrap; font-size: 13px; color: var(--as-muted); margin-bottom: 7px; display: flex; gap: 8px; align-items: center; }
.assistant-reply-mascot { --assistant-mascot-size: 24px; border: 1px solid #d9e5ef; }
.assistant-message-context { font-size: 13px; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.assistant-message-text { font-size: 14px; line-height: 1.75; white-space: pre-wrap; }
.assistant-data-card { padding: 13px; margin-top: 12px; background: var(--as-panel); border: 1px solid var(--as-line); border-radius: 11px; h4 { font-size: 16px; font-weight: 600; } > p { font-size: 13px; color: var(--as-muted); margin-top: 8px; } dl { display: grid; grid-template-columns: minmax(0, 1fr) minmax(65px, auto); gap: 6px 12px; margin: 10px 0 0; font-size: 14px; } dt { font-weight: 400; color: var(--as-muted); } dd { text-align: right; margin: 0; color: var(--as-text); font-variant-numeric: tabular-nums; max-width: 190px; } }
.assistant-data-meta { font-size: 13px; color: var(--as-accent); margin-top: 3px; }
.assistant-text-action { display: inline-block; margin: 7px 5px 0 0; border-radius: 6px; padding: 5px 8px; border: 1px solid var(--as-line); background: var(--as-bg); color: var(--as-accent); font-size: 13px !important; }
.assistant-links { display: grid; gap: 8px; margin-top: 14px; a { padding: 10px 12px; background: var(--as-soft); border-radius: 9px; font-size: 13px; display: flex; justify-content: space-between; } }
.assistant-context-details, .assistant-sources { margin-top: 13px; font-size: 13px; color: var(--as-muted); summary { cursor: pointer; } p { margin-top: 7px; } }
.assistant-source { padding: 10px 0; border-bottom: 1px solid var(--as-line); strong { font-weight: 500; } }
.assistant-source > a { color: var(--as-accent); text-decoration: underline; text-underline-offset: 3px; overflow-wrap: anywhere; }
.assistant-source-open { display: inline-block; margin-left: 8px; font-size: 12px; white-space: nowrap; }
.assistant-source-excerpt { margin-top: 8px; summary { color: var(--as-muted); } p { white-space: pre-wrap; max-height: 240px; overflow-y: auto; overflow-wrap: anywhere; } }
.assistant-message-actions { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin-top: 12px; button { border: 0; background: transparent; color: var(--as-muted); padding: 2px; font-size: 13px; &[aria-pressed=true] { color: var(--as-accent); } } small { color: var(--as-muted); font-size: 13px; } }
.assistant-feedback-form { margin-top: 10px; padding: 12px; border: 1px solid var(--as-line); border-radius: 10px; background: var(--as-panel); font-size: 13px; label { display: block; margin-bottom: 6px; } select, textarea { width: 100%; background: var(--as-bg); color: var(--as-text); border: 1px solid var(--as-line); border-radius: 6px; padding: 8px; margin-bottom: 8px; } button { padding: 5px 10px; margin-right: 6px; background: var(--as-soft); color: var(--as-accent); border: 1px solid var(--as-line); border-radius: 6px; } }
.assistant-followups { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 14px; button { border: 1px solid var(--as-line); color: var(--as-accent); background: transparent; padding: 7px 10px; border-radius: 9px; font-size: 14px; text-align: left; line-height: 1.6; font-weight: 400; } }
.assistant-message-error { margin-top: 10px; color: var(--as-muted); background: var(--as-panel); padding: 10px; border-radius: 9px; font-size: 13px; button { display: block; background: transparent; color: var(--as-accent); border: 0; padding: 6px 0 0; font-size: 13px; } }
.assistant-typing { display: flex; gap: 5px; padding: 10px 0; i { width: 5px; height: 5px; background: var(--as-muted); border-radius: 50%; animation: assistant-pulse 1.2s infinite; &:nth-child(2) { animation-delay: .15s; } &:nth-child(3) { animation-delay: .3s; } } }
.assistant-progress { color: var(--as-muted); font-size: 13px; line-height: 1.6; }
.assistant-composer { padding: 12px 18px 14px; border-top: 1px solid var(--as-line); flex-shrink: 0; background: var(--as-bg); form { position: relative; } textarea { display: block; width: 100%; min-height: 70px; max-height: 150px; resize: vertical; border: 1px solid var(--as-line); border-radius: 13px; background: var(--as-panel); color: var(--as-text); padding: 12px 52px 12px 12px; font-size: 14px; line-height: 1.6; &::placeholder { color: var(--as-muted); } } }
.assistant-send { position: absolute; right: 10px; bottom: 10px; width: 32px; height: 32px; border-radius: 10px; border: 0; display: grid; place-items: center; background: var(--as-accent); color: var(--as-bg); font-size: 20px !important; }
.assistant-composer-note { display: flex; justify-content: space-between; gap: 8px; margin-top: 8px; color: var(--as-muted); font-size: 13px; }
.assistant-session-note { display: block; color: var(--as-muted); font-size: 13px; margin-top: 4px; }
.assistant-busy-note { font-size: 13px; margin-bottom: 8px !important; color: var(--as-muted); }
@keyframes assistant-pulse { 0%,80%,100% { opacity: .3; } 40% { opacity: 1; } }
@media(prefers-reduced-motion: reduce) { .assistant-typing i { animation: none; } }
@media(max-width: 600px) { .assistant-panel { inset: 0; width: 100%; max-width: 100%; height: 100dvh; border: 0; border-radius: 0; padding-top: env(safe-area-inset-top); } .assistant-composer { padding-bottom: max(14px, env(safe-area-inset-bottom)); } .assistant-welcome h3 { font-size: 20px; } .assistant-welcome-mascot { --assistant-mascot-size: 64px; --assistant-mascot-radius: 16px; } }
</style>
