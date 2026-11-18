import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { isContextToolPart } from '../../services/chat-history/chat-history'
import { SessionDatabase } from '../../services/session/session.database'
import type { UIMessage } from 'ai'
import type { Session } from '../../services/session/session.dto'

export type { Session } from '../../services/session/session.dto'

function reportPersistenceError(operation: string, error: unknown) {
  if (import.meta.env.DEV) console.warn(`[session persistence] ${operation} failed`, error)
}

export const useSessionStore = defineStore('sessions', () => {
  const database = new SessionDatabase()
  const sessions = ref<Session[]>([])
  const activeSessionId = ref<string | null>(null)
  const activeSession = computed(
    () => sessions.value.find(({ id }) => id === activeSessionId.value) ?? null,
  )
  const isLoading = ref(true)
  const isReady = ref(false)
  const persistedMessages = new Map<string, UIMessage[]>()
  let hydrationFailed = false
  const hydration = database
    .list()
    .then((stored) => {
      const known = new Set(sessions.value.map(({ id }) => id))
      sessions.value.push(...stored.filter(({ id }) => !known.has(id)))
      stored.forEach((session) => persistedMessages.set(session.id, session.messages))
      const first = stored[0]
      if (!activeSessionId.value && first) activeSessionId.value = first.id
    })
    .catch((error) => {
      hydrationFailed = true
      reportPersistenceError('hydrate', error)
    })
    .finally(() => {
      isLoading.value = false
      isReady.value = true
    })

  const dto = (session: Session) => ({
    id: session.id,
    title: session.title,
    messages: session.messages,
    ...(session.model ? { model: session.model } : {}),
  })

  function createSession(): Session {
    const session: Session = { id: crypto.randomUUID(), title: 'New chat', messages: [] }
    sessions.value.push(session)
    persistedMessages.set(session.id, [])
    activeSessionId.value = session.id
    void hydration
      .then(() => (hydrationFailed ? undefined : database.create(dto(session))))
      .catch((error) => {
        reportPersistenceError('create', error)
      })
    return session
  }

  async function getSessions() {
    await hydration
    return sessions.value
  }
  async function getSessionById(id: string) {
    await hydration
    return sessions.value.find((session) => session.id === id) ?? (await database.read(id))
  }
  async function updateSession(session: Session) {
    const current = sessions.value.find(({ id }) => id === session.id)
    if (!current) return null
    Object.assign(current, session)
    try {
      await database.update(dto(current))
    } catch (error) {
      reportPersistenceError('update', error)
    }
    return current
  }

  function selectSession(id: string) {
    if (sessions.value.some((session) => session.id === id)) activeSessionId.value = id
  }

  function updateMessages(messages: UIMessage[]) {
    if (!activeSession.value) return
    activeSession.value.messages = messages
    const text = messages
      .filter((message) => message.role === 'user')
      .flatMap((message) => message.parts)
      .find(
        (part) =>
          part.type === 'text' &&
          'text' in part &&
          typeof part.text === 'string' &&
          part.text.trim(),
      )
    const title = text?.type === 'text' ? text.text : undefined
    if (typeof title === 'string' && title.trim()) activeSession.value.title = title.trim()
  }

  function appendCompletedExchange(messages: UIMessage[]) {
    if (
      !activeSession.value ||
      messages.length !== 2 ||
      messages[0]?.role !== 'user' ||
      messages[1]?.role !== 'assistant'
    )
      return
    if (
      messages.some(
        (message, index) =>
          message.parts.length === 0 ||
          message.parts.some(
            (part) =>
              (part.type !== 'file' || index !== 0 || typeof part.url !== 'string' || !part.url) &&
              (part.type !== 'text' ||
                !('text' in part) ||
                typeof part.text !== 'string' ||
                !part.text.trim()) &&
              (index !== 1 || !isContextToolPart(part)),
          ),
      )
    )
      return
    const completed = [...(persistedMessages.get(activeSession.value.id) ?? []), ...messages]
    persistedMessages.set(activeSession.value.id, completed)
    activeSession.value.messages = completed
  }

  /** Resolves to whether the session is gone from storage too, so callers only announce real deletions. */
  async function deleteSessionById(id: string): Promise<boolean> {
    const index = sessions.value.findIndex((session) => session.id === id)
    if (index < 0) return false
    sessions.value.splice(index, 1)
    persistedMessages.delete(id)
    if (activeSessionId.value === id)
      activeSessionId.value = sessions.value[index]?.id ?? sessions.value[index - 1]?.id ?? null
    try {
      await database.delete(id)
      return true
    } catch (error) {
      reportPersistenceError('delete', error)
      return false
    }
  }

  async function reset() {
    sessions.value = []
    activeSessionId.value = null
    persistedMessages.clear()
    try {
      await database.clear()
    } catch (error) {
      reportPersistenceError('reset', error)
    }
  }

  return {
    sessions,
    activeSessionId,
    activeSession,
    isLoading,
    isReady,
    getSessions,
    getSession: getSessionById,
    createSession,
    updateSession,
    selectSession,
    updateMessages,
    appendCompletedExchange,
    deleteSession: deleteSessionById,
    reset,
  }
})
