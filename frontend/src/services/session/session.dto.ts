import { toRaw } from 'vue'
import type { UIMessage } from 'ai'

export type Session = {
  id: string
  title: string
  messages: UIMessage[]
  model?: string
}

export type SessionDTO = Session

function cloneForStorage(value: unknown): unknown {
  const raw = toRaw(value)
  if (raw === null || typeof raw !== 'object') return raw
  if (raw instanceof Date) return new Date(raw)
  if (Array.isArray(raw)) return raw.map(cloneForStorage)

  const result: Record<string, unknown> = {}
  for (const [key, nested] of Object.entries(raw)) result[key] = cloneForStorage(nested)
  return result
}

export function serializeSession(value: SessionDTO): SessionDTO {
  return cloneForStorage(value) as SessionDTO
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

function isMessage(value: unknown): value is UIMessage {
  return (
    isRecord(value) &&
    typeof value.id === 'string' &&
    (value.role === 'user' || value.role === 'assistant' || value.role === 'system') &&
    Array.isArray(value.parts)
  )
}

export function fromDTO(value: unknown): SessionDTO | null {
  if (
    !isRecord(value) ||
    typeof value.id !== 'string' ||
    typeof value.title !== 'string' ||
    !Array.isArray(value.messages) ||
    !value.messages.every(isMessage)
  )
    return null
  return {
    id: value.id,
    title: value.title,
    messages: value.messages,
    ...(typeof value.model === 'string' && value.model ? { model: value.model } : {}),
  }
}
