<script setup lang="ts">
import { DefaultChatTransport, type FileUIPart } from 'ai'
import { Chat } from '@ai-sdk/vue'
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { Alert, AlertDescription } from '../ui/alert'
import { Avatar, AvatarFallback } from '../ui/avatar'
import { Badge } from '../ui/badge'
import { Button } from '../ui/button'
import { CardContent, CardFooter } from '../ui/card'
import { ScrollArea } from '../ui/scroll-area'
import { Separator } from '../ui/separator'
import { Textarea } from '../ui/textarea'
import { ArrowUp, CircleStop, Paperclip, X } from '@lucide/vue'
import { cleanOutgoingChatHistory } from '../../services/chat-history/chat-history'
import {
  fetchModelCatalog,
  uploadableMediaKinds,
  type MediaKind,
  type ModelCatalog,
} from '../../services/model-catalog/model-catalog'
import { renderAssistantMarkdown } from '../../services/markdown/markdown'
import { useSessionStore } from '../../stores/session/session'
import type { SessionMetrics } from './dto/chat.dto'
import {
  applyDelegatedSpecialistEvent,
  chatErrorMessage,
  closeDelegatedSpecialists,
  completedExchange,
  parseDelegatedSpecialistEvent,
  parseSessionMetrics,
  toolLabel,
  type DelegatedSpecialistPanel as DelegatedSpecialistPanelState,
  type ToolPart,
} from './ChatPanel.utils'

const store = useSessionStore()
const input = ref('')
const apiOrigin = import.meta.env.VITE_API_URL?.trim().replace(/\/+$/, '') ?? ''
const emit = defineEmits<{
  busy: [value: boolean]
  metrics: [value: SessionMetrics]
  'specialist-panels': [value: DelegatedSpecialistPanelState[]]
}>()
const specialistPanels = ref<Record<string, DelegatedSpecialistPanelState>>({})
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
      },
    }),
  }),
  onData: (data) => {
    if (data.type === 'data-session-metrics') {
      const metrics = parseSessionMetrics(data.data)
      if (metrics) emit('metrics', metrics)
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

function clearPendingFiles() {
  pendingFiles.value = []
  if (fileInput.value) fileInput.value.value = ''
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

watch(specialistPanels, (panels) => emit('specialist-panels', Object.values(panels)), {
  deep: true,
  immediate: true,
})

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
    specialistPanels.value = {}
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
  specialistPanels.value = {}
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
  emit('specialist-panels', [])
  pendingExchange = null
  exchangeInFlight = false
})
</script>

<template>
  <CardContent class="flex min-h-0 flex-1 flex-col p-0">
    <div
      v-if="messages.length === 0"
      class="flex flex-1 flex-col items-center justify-center gap-4 px-5 py-16 text-center sm:px-8"
    >
      <p class="text-xs font-medium uppercase tracking-widest text-primary">Ready when you are</p>
      <h1 class="text-3xl font-semibold tracking-tight sm:text-4xl">
        Ask anything.<br /><em class="text-muted-foreground">Make it useful.</em>
      </h1>
      <p class="max-w-md text-sm text-muted-foreground">
        A focused workspace for exploring ideas, solving problems, and getting things done.
      </p>
      <div class="flex w-full max-w-lg flex-col gap-2 sm:flex-row" aria-label="Example prompts">
        <Button
          variant="outline"
          class="flex-1 justify-between"
          type="button"
          @click="input = 'Help me think through a complex problem'"
          >Think through a problem <ArrowUp
        /></Button>
        <Button
          variant="outline"
          class="flex-1 justify-between"
          type="button"
          @click="input = 'Help me find the latest information'"
          >Find latest information <ArrowUp
        /></Button>
      </div>
    </div>
    <ScrollArea v-else class="min-h-0 flex-1" aria-label="Conversation"
      ><div class="flex flex-col gap-6 p-5 sm:p-8">
        <article
          v-for="message in messages"
          :key="message.id"
          class="flex gap-3"
          :data-role="message.role"
        >
          <Avatar class="mt-0.5"
            ><AvatarFallback>{{ message.role === 'user' ? 'Y' : 'S' }}</AvatarFallback></Avatar
          >
          <div class="min-w-0 flex-1">
            <p class="mb-1 text-xs font-medium text-muted-foreground">
              {{ message.role === 'user' ? 'You' : 'Signal' }}
            </p>
            <div class="flex flex-col gap-2 text-sm leading-6">
              <template
                v-for="(part, partIndex) in message.parts"
                :key="`${message.id}-${partIndex}`"
                ><p v-if="part.type === 'text' && message.role === 'user'">{{ part.text }}</p>
                <div
                  v-else-if="part.type === 'text' && message.role === 'assistant'"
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
                <Badge
                  v-else-if="part.type === 'file'"
                  variant="outline"
                  class="w-fit gap-1.5 font-normal"
                  ><Paperclip class="size-3.5 shrink-0" />{{ part.filename || 'Attachment' }}</Badge
                >
                <Badge
                  v-else-if="part.type.startsWith('tool-')"
                  variant="outline"
                  class="w-fit font-normal"
                  :data-state="(part as ToolPart).state"
                  >{{ toolLabel(part as ToolPart) }}</Badge
                ></template
              >
            </div>
          </div>
        </article>
        <div v-if="isBusy" class="text-sm text-muted-foreground" role="status">
          Signal is thinking…
        </div>
      </div></ScrollArea
    >
    <Alert v-if="error" variant="destructive" class="mx-5 mb-5 w-auto sm:mx-8"
      ><AlertDescription class="flex min-w-0 flex-wrap items-center justify-between gap-3"
        ><span class="min-w-0 flex-1 break-words">{{ chatErrorMessage(error) }}</span
        ><Button variant="outline" size="sm" type="button" class="shrink-0" @click="retryMessage"
          >Retry</Button
        ></AlertDescription
      ></Alert
    >
  </CardContent>
  <Separator />
  <CardFooter class="block p-4 sm:p-6"
    ><form class="flex flex-col gap-3" @submit.prevent="submitMessage">
      <label class="sr-only" for="chat-input">Message Signal</label
      ><Textarea
        id="chat-input"
        v-model="input"
        rows="2"
        placeholder="Message Signal..."
        :disabled="isBusy"
        @keydown.enter.exact.prevent="submitMessage"
      />
      <div class="flex items-center justify-between gap-3">
        <span class="hidden text-xs text-muted-foreground sm:inline"
          >Enter to send <kbd>↵</kbd></span
        ><Button
          v-if="isBusy"
          variant="destructive"
          type="button"
          aria-label="Stop generating"
          @click="stopGenerating"
          ><CircleStop data-icon="inline-start" /> Stop</Button
        ><Button v-else type="submit" aria-label="Send message" :disabled="!input.trim()"
          >Send <ArrowUp data-icon="inline-end"
        /></Button>
      </div>
      <div class="flex items-center gap-2">
        <label for="chat-model" class="text-xs text-muted-foreground">Model</label>
        <select
          id="chat-model"
          v-model="selectedModel"
          :disabled="isBusy"
          class="h-8 max-w-64 rounded-md border border-input bg-transparent px-2 text-xs shadow-xs outline-none transition-[color,box-shadow] focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 disabled:cursor-not-allowed disabled:opacity-50"
        >
          <option value="">Server default</option>
          <option v-for="entry in catalog.models" :key="entry.id" :value="entry.id">
            {{ entry.id }}
          </option>
        </select>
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
        <label
          for="chat-attachments"
          class="inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-md border border-input px-2 text-xs font-medium shadow-xs transition-[color,box-shadow] hover:bg-accent hover:text-accent-foreground"
          :class="uploadsAvailable ? '' : 'pointer-events-none opacity-50'"
          :aria-disabled="!uploadsAvailable"
          tabindex="-1"
          ><Paperclip class="size-3.5 shrink-0" />Attach</label
        >
      </div>
      <div v-if="pendingFiles.length" class="flex flex-wrap items-center gap-2">
        <Badge v-for="file in pendingFiles" :key="file.name" variant="secondary" class="gap-1.5">
          {{ file.name }}
          <button
            type="button"
            :aria-label="`Remove ${file.name}`"
            class="contents"
            @click="clearPendingFiles()"
          >
            <X class="size-3" />
          </button>
        </Badge>
      </div>
      <p v-if="uploadError" role="alert" class="text-xs text-destructive">{{ uploadError }}</p>
    </form>
    <p class="mt-3 text-center text-xs text-muted-foreground">
      Signal can make mistakes. Check important information.
    </p></CardFooter
  >
</template>
