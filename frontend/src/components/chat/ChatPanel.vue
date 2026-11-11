<script setup lang="ts">
import { DefaultChatTransport } from 'ai'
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
import { ArrowUp, CircleStop } from '@lucide/vue'
import { cleanOutgoingChatHistory } from '../../services/chat-history/chat-history'
import { renderAssistantMarkdown } from '../../services/markdown/markdown'
import { useSessionStore } from '../../stores/session/session'
import type { ModelInfoDTO, ModelsInfoDTO, SessionMetrics } from './dto/chat.dto'
import {
  applyDelegatedSpecialistEvent,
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
const modelCatalog = ref<string[]>([])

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
  void fetch(`${apiOrigin}/api/models-info`)
    .then((response) => {
      if (!response.ok) throw new Error('Model metadata unavailable')
      return response.json() as Promise<ModelsInfoDTO>
    })
    .then((payload) => {
      const models = Array.isArray(payload.models) ? payload.models : []
      modelCatalog.value = models
        .map((entry) => (entry as ModelInfoDTO).id)
        .filter((id): id is string => typeof id === 'string' && Boolean(id))
    })
    .catch(() => undefined)
})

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
  },
)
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
  input.value = ''
  specialistPanels.value = {}
  pendingExchange = store.activeSessionId ? { sessionId: store.activeSessionId, prompt } : null
  exchangeInFlight = true
  await chat.sendMessage({ text: prompt })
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
        ><span class="min-w-0 flex-1 break-words">{{
          error.message || 'Something went wrong. Try again.'
        }}</span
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
          <option v-for="modelId in modelCatalog" :key="modelId" :value="modelId">
            {{ modelId }}
          </option>
        </select>
      </div>
    </form>
    <p class="mt-3 text-center text-xs text-muted-foreground">
      Signal can make mistakes. Check important information.
    </p></CardFooter
  >
</template>
