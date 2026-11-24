import type { UIMessage } from 'ai'
import { isContextToolPart } from '../../services/chat-history/chat-history'
import type { SessionMetrics } from './dto/chat.dto'

export type TextPart = Extract<UIMessage['parts'][number], { type: 'text' }>
export type ToolPart = {
  type: string
  state?: string
  toolName?: string
  errorText?: string
}

export type DelegatedSpecialistEvent = {
  specialist: 'web_research' | 'shopping' | 'travel'
  invocation_id: string
  event: 'start' | 'text' | 'tool' | 'complete' | 'failed' | 'cancelled'
  text?: string
  tool_name?: string
  tool_call_id?: string
  tool_state?: 'input-streaming' | 'input-available' | 'output-available' | 'output-error'
  detail?: string
  model?: string
  context_size?: number
  input_tokens?: number
  output_tokens?: number
  cache_read_tokens?: number
  total_tokens?: number
}

export type SpecialistActivity = Pick<
  DelegatedSpecialistEvent,
  'tool_name' | 'tool_state' | 'detail'
> & {
  id: string
}

export type DelegatedSpecialistPanel = {
  specialist: DelegatedSpecialistEvent['specialist']
  invocation_id: string
  status: 'active' | 'complete' | 'failed' | 'cancelled'
  text: string
  activities: SpecialistActivity[]
  model: string | null
  context_size: number | null
  input_tokens: number | null
  output_tokens: number | null
  cache_read_tokens: number | null
  total_tokens: number | null
}

const specialistNames = new Set<DelegatedSpecialistEvent['specialist']>([
  'web_research',
  'shopping',
  'travel',
])
const specialistEvents = new Set<DelegatedSpecialistEvent['event']>([
  'start',
  'text',
  'tool',
  'complete',
  'failed',
  'cancelled',
])
const toolStates = new Set<NonNullable<DelegatedSpecialistEvent['tool_state']>>([
  'input-streaming',
  'input-available',
  'output-available',
  'output-error',
])
const delegatedEventFields = new Set([
  'specialist',
  'invocation_id',
  'event',
  'text',
  'tool_name',
  'tool_call_id',
  'tool_state',
  'detail',
  'model',
  'context_size',
  'input_tokens',
  'output_tokens',
  'cache_read_tokens',
  'total_tokens',
])
const usageFields = ['input_tokens', 'output_tokens', 'cache_read_tokens', 'total_tokens'] as const
const toolFields = ['tool_name', 'tool_call_id', 'tool_state'] as const
const terminalEvents = new Set<DelegatedSpecialistEvent['event']>([
  'complete',
  'failed',
  'cancelled',
])

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

export function parseDelegatedSpecialistEvent(value: unknown): DelegatedSpecialistEvent | null {
  const event = parseEventEnvelope(value)
  if (!event) return null
  const validators = [isValidMetadata, isValidUsage, isValidText, isValidTool, isValidDetail]
  return validators.every((validate) => validate(event)) ? event : null
}

function parseEventEnvelope(value: unknown): EventEnvelope | null {
  if (!isRecord(value)) return null
  if (Object.keys(value).some((key) => !delegatedEventFields.has(key))) return null
  if (!isEventEnvelope(value)) return null
  return value
}

type EventEnvelope = Record<string, unknown> & {
  specialist: DelegatedSpecialistEvent['specialist']
  invocation_id: string
  event: DelegatedSpecialistEvent['event']
}

function isEventEnvelope(value: Record<string, unknown>): value is EventEnvelope {
  return (
    isSetMember(value.specialist, specialistNames) &&
    isNonEmptyString(value.invocation_id) &&
    isSetMember(value.event, specialistEvents)
  )
}

function isSetMember<T extends string>(value: unknown, values: ReadonlySet<T>): value is T {
  return typeof value === 'string' && values.has(value as T)
}

function isNonEmptyString(value: unknown): value is string {
  return typeof value === 'string' && value.length > 0
}

function fieldsAreAbsent(value: EventEnvelope, fields: readonly string[]): boolean {
  return fields.every((field) => value[field] === undefined)
}

function isValidMetadata(value: EventEnvelope): boolean {
  if (value.event !== 'start') return fieldsAreAbsent(value, ['model', 'context_size'])
  return isNonEmptyString(value.model) && isPositiveInteger(value.context_size)
}

function isValidUsage(value: EventEnvelope): boolean {
  if (!terminalEvents.has(value.event)) return fieldsAreAbsent(value, usageFields)
  if (!usageFields.every((field) => isNonNegativeInteger(value[field]))) return false
  return value.total_tokens === Number(value.input_tokens) + Number(value.output_tokens)
}

function isValidText(value: EventEnvelope): boolean {
  if (value.event === 'text') return isNonEmptyString(value.text)
  return value.text === undefined
}

function isValidTool(value: EventEnvelope): boolean {
  if (value.event !== 'tool') return fieldsAreAbsent(value, toolFields)
  return (
    isNonEmptyString(value.tool_name) &&
    isNonEmptyString(value.tool_call_id) &&
    isSetMember(value.tool_state, toolStates)
  )
}

function isValidDetail(value: EventEnvelope): boolean {
  if (value.detail === undefined) return true
  if (typeof value.detail !== 'string') return false
  return value.event === 'tool' || value.event === 'failed'
}

function isNonNegativeInteger(value: unknown): value is number {
  return typeof value === 'number' && Number.isSafeInteger(value) && value >= 0
}

function isPositiveInteger(value: unknown): value is number {
  return isNonNegativeInteger(value) && value > 0
}

export function applyDelegatedSpecialistEvent(
  panels: Readonly<Record<string, DelegatedSpecialistPanel>>,
  event: DelegatedSpecialistEvent,
): Record<string, DelegatedSpecialistPanel> {
  const current = panels[event.invocation_id]
  if (!current && event.event !== 'start') return { ...panels }
  const initial: DelegatedSpecialistPanel = {
    specialist: event.specialist,
    invocation_id: event.invocation_id,
    status: 'active' as const,
    text: '',
    activities: [],
    model: event.model ?? null,
    context_size: event.context_size ?? null,
    input_tokens: null,
    output_tokens: null,
    cache_read_tokens: null,
    total_tokens: null,
  }
  const panel = current ?? initial
  const next = { ...panel, activities: [...panel.activities] }
  panelEventHandlers[event.event](next, event)
  return { ...panels, [event.invocation_id]: next }
}

type PanelEventHandler = (panel: DelegatedSpecialistPanel, event: DelegatedSpecialistEvent) => void

const panelEventHandlers: Record<DelegatedSpecialistEvent['event'], PanelEventHandler> = {
  start: (panel) => {
    panel.status = 'active'
  },
  text: (panel, event) => {
    panel.text += event.text ?? ''
  },
  tool: (panel, event) => {
    panel.activities.push({
      id: `${event.tool_call_id}-${panel.activities.length}`,
      tool_name: event.tool_name,
      tool_state: event.tool_state,
      detail: event.detail,
    })
  },
  complete: applyTerminalEvent,
  failed: applyTerminalEvent,
  cancelled: applyTerminalEvent,
}

function applyTerminalEvent(
  panel: DelegatedSpecialistPanel,
  event: DelegatedSpecialistEvent,
): void {
  panel.status = event.event as DelegatedSpecialistPanel['status']
  panel.input_tokens = event.input_tokens ?? null
  panel.output_tokens = event.output_tokens ?? null
  panel.cache_read_tokens = event.cache_read_tokens ?? null
  panel.total_tokens = event.total_tokens ?? null
}

export function closeDelegatedSpecialists(
  panels: Readonly<Record<string, DelegatedSpecialistPanel>>,
): Record<string, DelegatedSpecialistPanel> {
  return Object.fromEntries(
    Object.entries(panels).map(([name, panel]) => [
      name,
      panel.status === 'active' ? { ...panel, status: 'cancelled' as const } : panel,
    ]),
  )
}

export function parseSessionMetrics(value: unknown): SessionMetrics | null {
  if (typeof value !== 'object' || value === null) return null
  const metrics = value as Record<string, unknown>
  const fields = ['input_tokens', 'output_tokens', 'cache_read_tokens', 'total_tokens']
  if (
    !fields.every((field) => typeof metrics[field] === 'number' && Number.isFinite(metrics[field]))
  )
    return null
  return {
    input_tokens: metrics.input_tokens as number,
    output_tokens: metrics.output_tokens as number,
    cache_read_tokens: metrics.cache_read_tokens as number,
    total_tokens: metrics.total_tokens as number,
  }
}

export function textParts(message: UIMessage | undefined): TextPart[] {
  return (
    message?.parts.filter(
      (part): part is TextPart =>
        part.type === 'text' && typeof part.text === 'string' && part.text.trim().length > 0,
    ) ?? []
  )
}

/** The chat transport throws server response bodies verbatim; ProblemDetails payloads collapse to their human `detail` line. */
export function chatErrorMessage(error: Error | undefined): string {
  const message = error?.message ?? ''
  if (message) {
    try {
      const problem = JSON.parse(message) as { detail?: unknown }
      if (typeof problem.detail === 'string' && problem.detail.trim()) return problem.detail
    } catch {
      // Not a JSON payload; show the original message.
    }
  }
  return message || 'Something went wrong. Try again.'
}

type FilePart = Extract<UIMessage['parts'][number], { type: 'file' }>

function isFilePart(part: UIMessage['parts'][number]): part is FilePart {
  return part.type === 'file' && typeof part.url === 'string' && part.url.length > 0
}

/** Prompt text plus attachment parts of a user message; tool/reasoning noise stays out of storage. */
export function persistableUserParts(message: UIMessage): UIMessage['parts'] {
  return message.parts.filter(
    (part) =>
      (part.type === 'text' && typeof part.text === 'string' && part.text.trim().length > 0) ||
      isFilePart(part),
  )
}

function findUserIndex(messages: UIMessage[], prompt: string): number {
  for (let index = messages.length - 1; index >= 0; index -= 1) {
    if (
      messages[index]?.role === 'user' &&
      textParts(messages[index]).some((part) => part.text.trim() === prompt)
    )
      return index
  }
  return -1
}

function findAssistant(messages: UIMessage[], userIndex: number): UIMessage | undefined {
  if (userIndex < 0) return undefined
  return [...messages]
    .reverse()
    .find(
      (message, index) => messages.length - 1 - index > userIndex && message.role === 'assistant',
    )
}

/** Answer text plus the finished tool results that carry context; reasoning and progress stay out. */
export function persistableAssistantParts(message: UIMessage): UIMessage['parts'] {
  return message.parts.filter(
    (part) =>
      isContextToolPart(part) ||
      (part.type === 'text' && typeof part.text === 'string' && part.text.trim().length > 0),
  )
}

export function completedExchange(
  messages: UIMessage[],
  prompt: string,
): [UIMessage, UIMessage] | null {
  const userIndex = findUserIndex(messages, prompt)
  if (userIndex < 0) return null
  const user = messages[userIndex]
  if (!user || user.role !== 'user') return null
  const assistant = findAssistant(messages, userIndex)
  if (!assistant || assistant.role !== 'assistant') return null
  const userParts = persistableUserParts(user)
  const assistantParts = persistableAssistantParts(assistant)
  if (!userParts.length || !assistantParts.length) return null
  return [
    { ...user, id: user.id, role: 'user', parts: userParts },
    { ...assistant, id: assistant.id, role: 'assistant', parts: assistantParts },
  ]
}

const toolStateLabels: Record<string, string> = {
  'output-available': 'result available',
  'input-streaming': 'receiving input',
  'input-available': 'ready',
  'approval-requested': 'awaiting approval',
}

export function toolLabel(part: ToolPart): string {
  const name = part.toolName ?? part.type.replace(/^tool-/, '')
  if (part.state === 'output-error')
    return `${name}: failed${part.errorText ? ` — ${part.errorText}` : ''}`
  return `${name}: ${toolStateLabels[part.state ?? ''] ?? 'tool activity'}`
}

// Sentence titles for the chat thread's Trace rows, per the AI Elements Tool state table.
const toolTitlePrefixes: Record<string, string> = {
  'partial-streaming': 'Running',
  'input-streaming': 'Running',
  'input-available': 'Running',
  'approval-responded': 'Running',
  'output-available': 'Ran',
  'output-error': 'Failed to run',
  'output-denied': 'Denied',
}

export function toolTitle(part: ToolPart): string {
  const name = part.toolName ?? part.type.replace(/^tool-/, '')
  return `${toolTitlePrefixes[part.state ?? ''] ?? 'Tool activity'} ${name}`
}

export function formatToolOutput(output: unknown): string {
  if (typeof output === 'string') return output
  if (output === undefined || output === null) return ''
  return JSON.stringify(output, null, 2) ?? String(output)
}

const specialistLabels = {
  web_research: 'Web research',
  shopping: 'Shopping',
  travel: 'Travel',
} as const

export function specialistLabel(name: DelegatedSpecialistPanel['specialist']): string {
  return specialistLabels[name]
}

export type ScrollViewport = {
  scrollTop: number
  scrollHeight: number
  clientHeight: number
}

/** Pinned-to-bottom: follow the stream only while the viewport was within `threshold` of the end. */
export function shouldStayPinned(viewport: ScrollViewport, threshold: number): boolean {
  return viewport.scrollHeight - viewport.scrollTop - viewport.clientHeight <= threshold
}
