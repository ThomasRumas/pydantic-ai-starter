<script setup lang="ts">
import { DefaultChatTransport, type FileUIPart, type UIMessage } from 'ai'
import { Chat } from '@ai-sdk/vue'
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { createReusableTemplate } from '@vueuse/core'
import { Alert, AlertDescription } from '../ui/alert'
import {
  Attachment,
  AttachmentAction,
  AttachmentActions,
  AttachmentContent,
  AttachmentMedia,
  AttachmentTitle,
} from '../ui/attachment'
import { Badge } from '../ui/badge'
import { Bubble, BubbleContent } from '../ui/bubble'
import { Button } from '../ui/button'
import { CardContent, CardFooter } from '../ui/card'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuLabel,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuTrigger,
} from '../ui/dropdown-menu'
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from '../ui/empty'
import {
  InputGroup,
  InputGroupAddon,
  InputGroupButton,
  InputGroupTextarea,
} from '../ui/input-group'
import { Message, MessageContent } from '../ui/message'
import {
  MessageScroller,
  MessageScrollerButton,
  MessageScrollerContent,
  MessageScrollerItem,
  MessageScrollerProvider,
  MessageScrollerViewport,
} from '../ui/message-scroller'
import {
  ArrowUp,
  ChevronDown,
  CircleCheck,
  LoaderCircle,
  MessageCircleDashed,
  Paperclip,
  Plus,
  Square,
  X,
} from '@lucide/vue'
import {
  Trace,
  TraceCollapsible,
  TraceCollapsibleContent,
  TraceCollapsibleTrigger,
  TraceIcon,
  TraceLine,
  TraceTitle,
} from '../ui/trace'
import DelegatedSpecialistPanel from './DelegatedSpecialistPanel.vue'
import ToolResult from './ToolResult.vue'
import { cleanOutgoingChatHistory } from '../../services/chat-history/chat-history'
import {
  fetchModelCatalog,
  uploadableMediaKinds,
  type MediaKind,
  type ModelCatalog,
} from '../../services/model-catalog/model-catalog'
import { renderAssistantMarkdown } from '../../services/markdown/markdown'
import { useAgentPreferencesStore } from '../../stores/agent-preferences/agent-preferences'
import { useSessionStore } from '../../stores/session/session'
import type { SessionMetrics } from './dto/chat.dto'
import {
  applyDelegatedSpecialistEvent,
  chatErrorMessage,
  closeDelegatedSpecialists,
  completedExchange,
  parseDelegatedSpecialistEvent,
  parseSessionMetrics,
  textParts,
  type DelegatedSpecialistPanel as DelegatedSpecialistPanelState,
  type ToolPart,
} from './ChatPanel.utils'

const store = useSessionStore()
const agentPreferences = useAgentPreferencesStore()
const input = ref('')
const apiOrigin = import.meta.env.VITE_API_URL?.trim().replace(/\/+$/, '') ?? ''
const emit = defineEmits<{
  busy: [value: boolean]
}>()
const sessionMetrics = ref<SessionMetrics>({
  input_tokens: 0,
  output_tokens: 0,
  cache_read_tokens: 0,
  total_tokens: 0,
})
const contextOpen = ref(false)
const specialistPanels = ref<Record<string, DelegatedSpecialistPanelState>>({})
const specialistPanelList = computed(() => Object.values(specialistPanels.value))
// Open state of each reasoning row, set once the person toggles it; unset rows follow streaming.
const reasoningOpen = ref<Record<string, boolean | undefined>>({})
// Completed runs stay pinned to the assistant reply they belong to, for the current chat only.
const panelHistory = ref<Record<string, DelegatedSpecialistPanelState[]>>({})
const catalog = ref<ModelCatalog>({ models: [], activeModel: null, maxUploadBytes: null })
const pendingFiles = ref<File[]>([])
const uploadError = ref('')
const fileInput = ref<HTMLInputElement | null>(null)

const selectedModel = computed({
  get: () => store.activeSession?.model ?? '',
  set: (value: string) => {
    const session = store.activeSession
    if (session) void store.updateSession({ ...session, model: value || undefined })
  },
})
const modelChoiceLabel = computed(() => selectedModel.value || 'Server default')

const chat = new Chat({
  transport: new DefaultChatTransport({
    api: `${apiOrigin}/api/chat`,
    prepareSendMessagesRequest: ({ id, messages, trigger, messageId }) => ({
      headers: store.activeSessionId ? { 'x-session-id': store.activeSessionId } : undefined,
      body: {
        id,
        messages: cleanOutgoingChatHistory(messages),
        trigger,
        messageId,
        model: store.activeSession?.model,
        // Saved administration selections; the session-level model still wins on the backend.
        ...(Object.keys(agentPreferences.effectiveAgentModels).length
          ? { agent_models: agentPreferences.effectiveAgentModels }
          : {}),
      },
    }),
  }),
  onData: (data) => {
    if (data.type === 'data-session-metrics') {
      const metrics = parseSessionMetrics(data.data)
      if (metrics) sessionMetrics.value = metrics
      return
    }
    if (data.type !== 'data-delegated-specialist') return
    const event = parseDelegatedSpecialistEvent(data.data)
    if (event) specialistPanels.value = applyDelegatedSpecialistEvent(specialistPanels.value, event)
  },
})
type PendingExchange = { sessionId: string; prompt: string }
let pendingExchange: PendingExchange | null = null
let exchangeInFlight = false

async function hydrate() {
  await store.getSessions()
  if (!store.activeSession) store.createSession()
  if (store.activeSession?.messages.length) chat.messages = store.activeSession.messages
  else if (chat.messages.length) store.updateMessages(chat.messages)
}
void hydrate()

onMounted(() => {
  void fetchModelCatalog(apiOrigin)
    .then((loaded) => {
      catalog.value = loaded
    })
    .catch(() => undefined)
})

const uploadableKinds = computed<MediaKind[]>(() => {
  const modelId = selectedModel.value || catalog.value.activeModel
  const entry = catalog.value.models.find(({ id }) => id === modelId)
  return uploadableMediaKinds(entry?.inputModalities ?? [])
})
const uploadAccept = computed(() => uploadableKinds.value.map((kind) => `${kind}/*`).join(','))
const uploadsAvailable = computed(() => uploadableKinds.value.length > 0)

const contextSize = computed(
  () =>
    catalog.value.models.find(({ id }) => id === (selectedModel.value || catalog.value.activeModel))
      ?.contextSize ?? null,
)
const contextRate = computed(() =>
  contextSize.value ? Math.min(sessionMetrics.value.total_tokens / contextSize.value, 1) : 0,
)
const contextLabel = computed(() =>
  contextSize.value === null
    ? 'Unavailable'
    : `${(contextRate.value * 100).toFixed(1).replace(/\.0$/, '')}%`,
)
// traffic-light tone: calm brand teal, then warning, then destructive as the window fills up
const usageTone = computed(() =>
  contextSize.value === null
    ? 'text-muted-foreground'
    : contextRate.value >= 0.85
      ? 'text-destructive'
      : contextRate.value >= 0.5
        ? 'text-warning'
        : 'text-primary',
)

const previewUrls = ref<Record<string, string>>({})
function revokePreviews() {
  if (typeof URL.revokeObjectURL !== 'function') return
  for (const url of Object.values(previewUrls.value)) URL.revokeObjectURL(url)
}

function clearPendingFiles() {
  revokePreviews()
  previewUrls.value = {}
  pendingFiles.value = []
  if (fileInput.value) fileInput.value.value = ''
}

function removePendingFile(file: File) {
  const url = previewUrls.value[file.name]
  if (url !== undefined) {
    if (typeof URL.revokeObjectURL === 'function') URL.revokeObjectURL(url)
    delete previewUrls.value[file.name]
  }
  pendingFiles.value = pendingFiles.value.filter((pending) => pending !== file)
}

function mediaKindOf(file: File): MediaKind | null {
  const prefix = file.type.split('/', 1)[0]
  return prefix === 'image' || prefix === 'audio' || prefix === 'video' ? prefix : null
}

function onFilesPicked(event: Event) {
  uploadError.value = ''
  const files = Array.from((event.target as HTMLInputElement).files ?? [])
  if (!files.length) {
    pendingFiles.value = []
    return
  }
  const kinds = uploadsAvailable.value ? uploadableKinds.value : []
  const modelLabel = selectedModel.value || catalog.value.activeModel || 'this model'
  const cap = catalog.value.maxUploadBytes
  for (const file of files) {
    const kind = mediaKindOf(file)
    if (!kind || !kinds.includes(kind)) {
      uploadError.value = `"${file.name}" (${file.type || 'unknown type'}) is not supported by ${modelLabel}; allowed: ${kinds.map((allowed) => `${allowed}/*`).join(', ') || 'no file uploads'}.`
      clearPendingFiles()
      return
    }
    if (cap !== null && file.size > cap) {
      uploadError.value = `"${file.name}" exceeds the ${cap}-byte upload limit.`
      clearPendingFiles()
      return
    }
  }
  revokePreviews()
  const previews: Record<string, string> = {}
  for (const file of files)
    if (file.type.startsWith('image/') && typeof URL.createObjectURL === 'function')
      previews[file.name] = URL.createObjectURL(file)
  previewUrls.value = previews
  pendingFiles.value = files
}

function fileToPart(file: File): Promise<FileUIPart> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () =>
      resolve({
        type: 'file',
        url: String(reader.result),
        mediaType: file.type,
        filename: file.name,
      })
    reader.onerror = () => reject(reader.error ?? new Error('Attachment read failed'))
    reader.readAsDataURL(file)
  })
}

const messages = computed({
  get: () => chat.messages,
  set: (value) => {
    chat.messages = value
    store.updateMessages(value)
  },
})
const status = computed(() => chat.status)
const error = computed(() => chat.error)
const isBusy = computed(() => status.value === 'submitted' || status.value === 'streaming')
// The Thinking trace row replaces the generic busy line while it is on screen.
const thinkingRowVisible = computed(() => {
  const last = chat.messages[chat.messages.length - 1]
  return isBusy.value && (last?.parts ?? []).some((part) => part.type === 'reasoning' && part.state === 'streaming')
})

function lastAssistantMessageId(): string | null {
  for (let i = chat.messages.length - 1; i >= 0; i -= 1) {
    const message = chat.messages[i]
    if (message?.role === 'assistant') return message.id
  }
  return null
}

function closeSpecialistRun(replyMessageId?: string) {
  const id = replyMessageId ?? lastAssistantMessageId()
  const panels = Object.values(specialistPanels.value)
  if (id && panels.length) panelHistory.value = { ...panelHistory.value, [id]: panels }
  specialistPanels.value = {}
}

const currentRunAssistantId = computed(() =>
  specialistPanelList.value.length ? lastAssistantMessageId() : null,
)

// A reply shows its pinned run; while the run streams, the live list renders in the same reply.
function panelsToShowFor(messageId: string): DelegatedSpecialistPanelState[] {
  const historical = panelHistory.value[messageId]
  if (historical?.length) return historical
  return messageId === currentRunAssistantId.value ? specialistPanelList.value : []
}

// One definition for both branches of the thread: parts render identically, only the wrapper differs.
const [DefineMessageParts, MessageParts] = createReusableTemplate<{ message: UIMessage }>()

watch(
  () => store.activeSessionId,
  (id, previousId) => {
    if (id === previousId) return
    chat.stop()
    chat.clearError()
    chat.messages = store.activeSession?.messages ?? []
    input.value = ''
    pendingExchange = null
    exchangeInFlight = false
    sessionMetrics.value = {
      input_tokens: 0,
      output_tokens: 0,
      cache_read_tokens: 0,
      total_tokens: 0,
    }
    contextOpen.value = false
    specialistPanels.value = {}
    panelHistory.value = {}
    reasoningOpen.value = {}
    clearPendingFiles()
    uploadError.value = ''
  },
)
watch(selectedModel, () => {
  clearPendingFiles()
  uploadError.value = ''
})
watch(
  () => chat.messages,
  (value) => store.updateMessages(value),
  { deep: true },
)
watch(isBusy, (value) => emit('busy', value), { immediate: true })

watch(status, async (value, previous) => {
  const pending = pendingExchange
  if (
    value !== 'ready' ||
    previous === 'ready' ||
    !exchangeInFlight ||
    !pending ||
    pending.sessionId !== store.activeSessionId
  )
    return

  const exchange = completedExchange(chat.messages, pending.prompt)
  pendingExchange = null
  exchangeInFlight = false
  closeSpecialistRun(exchange?.[1]?.id)
  if (exchange) {
    const sessionId = pending.sessionId
    store.appendCompletedExchange(exchange)
    const completed = store.activeSession
    if (completed && completed.id === sessionId)
      await store.updateSession({ ...completed, messages: [...completed.messages] })
  }
})

function stopGenerating() {
  chat.stop()
  specialistPanels.value = closeDelegatedSpecialists(specialistPanels.value)
  closeSpecialistRun()
  pendingExchange = null
  exchangeInFlight = false
  emit('busy', false)
}

async function submitMessage() {
  const prompt = input.value.trim()
  if (!prompt || isBusy.value) return
  const attachments = [...pendingFiles.value]
  input.value = ''
  clearPendingFiles()
  await sendPrompt(prompt, attachments)
}

/** The questions form answers as a normal user message: the chat history stays valid for any model. */
async function submitAnswers(text: string) {
  if (!isBusy.value) await sendPrompt(text, [])
}

/** The user message right after `messageId`, which is what answers a batch of questions. */
function answerTo(messageId: string): string | undefined {
  const index = chat.messages.findIndex(({ id }) => id === messageId)
  const next = index < 0 ? undefined : chat.messages[index + 1]
  return next?.role === 'user'
    ? textParts(next)
        .map((part) => part.text)
        .join('\n')
    : undefined
}

async function sendPrompt(prompt: string, attachments: File[]) {
  closeSpecialistRun()
  pendingExchange = store.activeSessionId ? { sessionId: store.activeSessionId, prompt } : null
  exchangeInFlight = true
  const files = attachments.length
    ? await Promise.all(attachments.map((file) => fileToPart(file)))
    : undefined
  await chat.sendMessage(files ? { text: prompt, files } : { text: prompt })
}
async function retryMessage() {
  chat.clearError()
  await chat.regenerate()
}
onUnmounted(() => {
  specialistPanels.value = {}
  pendingExchange = null
  exchangeInFlight = false
})
</script>

<template>
  <DefineMessageParts v-slot="{ message }">
    <template v-for="(part, partIndex) in message.parts" :key="`${message.id}-${partIndex}`">
      <p v-if="part.type === 'text' && message.role === 'user'" class="whitespace-pre-line">
        {{ part.text }}
      </p>
      <div
        v-else-if="part.type === 'text' && message.role === 'assistant'"
        class="markdown"
        v-html="renderAssistantMarkdown(part.text)"
      />
      <img
        v-else-if="part.type === 'file' && part.mediaType.startsWith('image/')"
        :src="part.url"
        :alt="part.filename || 'Attached image'"
        class="max-h-64 max-w-xs rounded-md"
      />
      <audio
        v-else-if="part.type === 'file' && part.mediaType.startsWith('audio/')"
        controls
        :src="part.url"
        class="w-full max-w-xs"
      />
      <video
        v-else-if="part.type === 'file' && part.mediaType.startsWith('video/')"
        controls
        :src="part.url"
        class="max-h-64 max-w-xs rounded-md"
      />
      <Badge v-else-if="part.type === 'file'" variant="outline" class="w-fit gap-1.5 font-normal">
        <Paperclip class="size-3.5 shrink-0" />{{ part.filename || 'Attachment' }}
      </Badge>
      <Trace
        v-else-if="part.type === 'reasoning' && message.role === 'assistant'"
        data-testid="reasoning-row"
        class="w-full"
      >
        <TraceCollapsible
          :open="reasoningOpen[`${message.id}-${partIndex}`] ?? part.state === 'streaming'"
          @update:open="reasoningOpen[`${message.id}-${partIndex}`] = $event"
        >
          <TraceCollapsibleTrigger>
            <TraceLine :status="part.state === 'streaming' ? 'running' : undefined">
              <TraceIcon>
                <LoaderCircle v-if="part.state === 'streaming'" class="animate-spin" />
                <CircleCheck v-else />
              </TraceIcon>
              <TraceTitle>{{ part.state === 'streaming' ? 'Thinking' : 'Thought' }}</TraceTitle>
            </TraceLine>
          </TraceCollapsibleTrigger>
          <TraceCollapsibleContent class="whitespace-pre-wrap">{{ part.text }}</TraceCollapsibleContent>
        </TraceCollapsible>
      </Trace>
      <!-- the SDK mutates parts in place: a fresh copy per render makes the result show up as soon as it arrives -->
      <ToolResult
        v-else-if="part.type.startsWith('tool-')"
        :part="{ ...(part as ToolPart) }"
        :answer="answerTo(message.id)"
        :disabled="isBusy"
        @submit="submitAnswers"
      />
    </template>
  </DefineMessageParts>
  <CardContent class="flex min-h-0 flex-1 flex-col p-0">
    <Empty v-if="messages.length === 0">
      <p class="text-xs font-medium uppercase tracking-widest text-primary">Ready when you are</p>
      <EmptyHeader>
        <EmptyMedia variant="icon"><MessageCircleDashed /></EmptyMedia>
        <EmptyTitle>
          Ask anything.<br /><em class="text-muted-foreground">Make it useful.</em>
        </EmptyTitle>
        <EmptyDescription>
          A focused workspace for exploring ideas, solving problems, and getting things done.
        </EmptyDescription>
      </EmptyHeader>
    </Empty>
    <MessageScrollerProvider v-else :key="store.activeSessionId ?? 'no-session'" auto-scroll>
      <MessageScroller class="h-auto min-h-0 flex-1">
        <MessageScrollerViewport aria-label="Conversation">
          <MessageScrollerContent :aria-busy="isBusy" class="gap-6 p-5 sm:p-8">
            <MessageScrollerItem
              v-for="message in messages"
              :key="message.id"
              :message-id="message.id"
              :scroll-anchor="message.role === 'user'"
              class="animate-in flex flex-col gap-4 fade-in slide-in-from-bottom-1 duration-(--duration-fluid)"
            >
              <Message v-if="message.role === 'user'" align="end" :data-role="message.role">
                <MessageContent>
                  <Bubble align="end" variant="muted">
                    <BubbleContent class="flex flex-col gap-3 text-sm leading-6">
                      <MessageParts :message="message" />
                    </BubbleContent>
                  </Bubble>
                </MessageContent>
              </Message>
              <Message v-else :data-role="message.role">
                <MessageContent class="gap-3 text-sm leading-6">
                  <!-- 009: delegated runs are rows of this reply, ahead of its reasoning/tool rows -->
                  <DelegatedSpecialistPanel
                    v-for="panel in panelsToShowFor(message.id)"
                    :key="panel.invocation_id"
                    :panel="panel"
                  />
                  <MessageParts :message="message" />
                </MessageContent>
              </Message>
            </MessageScrollerItem>
            <div
              v-if="isBusy && !thinkingRowVisible"
              class="flex items-center gap-2 text-sm text-muted-foreground"
              role="status"
            >
              Signal is thinking<span class="flex gap-1" aria-hidden="true"
                ><span class="thinking-dot size-1.5 rounded-full bg-current" /><span
                  class="thinking-dot size-1.5 rounded-full bg-current" /><span
                  class="thinking-dot size-1.5 rounded-full bg-current"
              /></span>
            </div>
          </MessageScrollerContent>
        </MessageScrollerViewport>
        <MessageScrollerButton />
      </MessageScroller>
    </MessageScrollerProvider>
    <Alert v-if="error" variant="destructive" class="mx-5 mb-5 w-auto sm:mx-8"
      ><AlertDescription class="flex min-w-0 flex-wrap items-center justify-between gap-3"
        ><span class="min-w-0 flex-1 break-words">{{ chatErrorMessage(error) }}</span
        ><Button variant="outline" size="sm" type="button" class="shrink-0" @click="retryMessage"
          >Retry</Button
        ></AlertDescription
      ></Alert
    >
  </CardContent>
  <CardFooter class="block border-t border-white/5 p-4 sm:p-6"
    ><form class="flex flex-col gap-2" @submit.prevent="submitMessage">
      <label class="sr-only" for="chat-input">Message Signal</label>
      <input
        id="chat-attachments"
        ref="fileInput"
        type="file"
        multiple
        aria-label="Attach files"
        :accept="uploadAccept"
        :disabled="!uploadsAvailable || isBusy"
        :title="uploadsAvailable ? 'Attach files' : 'The selected model accepts text only'"
        class="sr-only"
        @change="onFilesPicked"
      />
      <InputGroup>
        <InputGroupAddon v-if="pendingFiles.length" align="block-start" class="flex-wrap">
          <Attachment v-for="file in pendingFiles" :key="file.name" size="sm">
            <AttachmentMedia :variant="previewUrls[file.name] ? 'image' : 'icon'">
              <img v-if="previewUrls[file.name]" :src="previewUrls[file.name]" :alt="file.name" />
              <Paperclip v-else />
            </AttachmentMedia>
            <AttachmentContent>
              <AttachmentTitle>{{ file.name }}</AttachmentTitle>
            </AttachmentContent>
            <AttachmentActions>
              <AttachmentAction
                type="button"
                :aria-label="`Remove ${file.name}`"
                @click="removePendingFile(file)"
                ><X
              /></AttachmentAction>
            </AttachmentActions>
          </Attachment>
        </InputGroupAddon>
        <InputGroupTextarea
          id="chat-input"
          v-model="input"
          rows="1"
          class="max-h-40 min-h-9 py-2"
          placeholder="Message Signal..."
          @keydown.enter.exact.prevent="submitMessage"
        />
        <InputGroupAddon align="block-end">
          <InputGroupButton
            size="icon-sm"
            variant="outline"
            class="rounded-full"
            type="button"
            aria-label="Attach files"
            :disabled="!uploadsAvailable || isBusy"
            :title="uploadsAvailable ? 'Attach files' : 'The selected model accepts text only'"
            @click="fileInput?.click()"
            ><Plus
          /></InputGroupButton>
          <DropdownMenu>
            <DropdownMenuTrigger as-child>
              <InputGroupButton
                id="chat-model"
                type="button"
                size="sm"
                variant="outline"
                class="ml-auto min-w-0 max-w-36"
                :disabled="isBusy"
                :aria-label="`Model: ${modelChoiceLabel}`"
              >
                <span class="truncate">{{ modelChoiceLabel }}</span>
                <ChevronDown />
              </InputGroupButton>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="start" side="top" class="w-48">
              <DropdownMenuGroup>
                <DropdownMenuLabel>Model</DropdownMenuLabel>
                <DropdownMenuRadioGroup v-model="selectedModel">
                  <DropdownMenuRadioItem value="">Server default</DropdownMenuRadioItem>
                  <DropdownMenuRadioItem
                    v-for="entry in catalog.models"
                    :key="entry.id"
                    :value="entry.id"
                  >
                    <span class="max-w-36 truncate">{{ entry.id }}</span>
                  </DropdownMenuRadioItem>
                </DropdownMenuRadioGroup>
              </DropdownMenuGroup>
            </DropdownMenuContent>
          </DropdownMenu>
          <span class="relative shrink-0">
            <button
              type="button"
              class="grid size-9 place-items-center rounded-full text-muted-foreground transition-[color,background-color,transform] duration-100 hover:bg-accent hover:text-accent-foreground active:scale-[0.94]"
              :aria-label="`Context usage ${contextLabel}`"
              :aria-expanded="contextOpen"
              aria-controls="context-usage-popover"
              @click="contextOpen = !contextOpen"
            >
              <svg viewBox="0 0 24 24" class="size-5 -rotate-90" aria-hidden="true">
                <circle
                  cx="12"
                  cy="12"
                  r="9"
                  fill="none"
                  stroke="currentColor"
                  stroke-opacity="0.3"
                  stroke-width="3"
                />
                <circle
                  v-if="contextSize !== null"
                  cx="12"
                  cy="12"
                  r="9"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="3"
                  stroke-linecap="round"
                  :class="usageTone"
                  :stroke-dasharray="`${(contextRate * 56.5).toFixed(1)} 56.5`"
                />
              </svg>
            </button>
            <div
              id="context-usage-popover"
              v-show="contextOpen"
              class="absolute right-0 bottom-full z-20 mb-2 w-56 rounded-xl border bg-popover px-3 py-2 text-xs text-popover-foreground shadow-[var(--shadow-material)]"
              aria-label="Chat metadata"
            >
              <div class="flex items-center justify-between gap-3 py-1">
                <span class="text-muted-foreground">Context usage</span
                ><span class="font-medium tabular-nums" :class="usageTone">{{ contextLabel }}</span>
              </div>
              <div class="flex items-center justify-between gap-3 py-1">
                <span class="text-muted-foreground">Prompt tokens</span
                ><span class="tabular-nums">{{ sessionMetrics.input_tokens }}</span>
              </div>
              <div class="flex items-center justify-between gap-3 py-1">
                <span class="text-muted-foreground">Completion</span
                ><span class="tabular-nums">{{ sessionMetrics.output_tokens }}</span>
              </div>
              <div class="flex items-center justify-between gap-3 py-1">
                <span class="text-muted-foreground">Cache read</span
                ><span class="tabular-nums">{{ sessionMetrics.cache_read_tokens }}</span>
              </div>
              <div class="flex items-center justify-between gap-3 border-t py-1">
                <span class="text-muted-foreground">Total</span
                ><span class="tabular-nums"
                  >{{ sessionMetrics.total_tokens }} / {{ contextSize ?? 'Unavailable' }}</span
                >
              </div>
            </div>
          </span>
          <Transition name="send-stop" mode="out-in">
            <InputGroupButton
              v-if="isBusy"
              key="stop"
              size="icon-sm"
              variant="destructive"
              type="button"
              aria-label="Stop generating"
              class="rounded-xl"
              @click="stopGenerating"
              ><Square class="size-3.5 fill-current"
            /></InputGroupButton>
            <InputGroupButton
              v-else
              key="send"
              size="icon-sm"
              type="submit"
              aria-label="Send message"
              :disabled="!input.trim()"
              class="rounded-full"
              ><ArrowUp
            /></InputGroupButton>
          </Transition>
        </InputGroupAddon>
      </InputGroup>
      <p v-if="uploadError" role="alert" class="px-1 text-xs text-destructive">{{ uploadError }}</p>
    </form>
    <p class="mt-3 text-center text-xs text-muted-foreground">
      Signal can make mistakes. Check important information.
    </p></CardFooter
  >
</template>
