/** Browser side of the backend logs feed: WebSocket client with reconnection and payload parsing. */

export const LOG_LEVELS = ['debug', 'info', 'warning', 'error', 'critical'] as const
export type LogLevel = (typeof LOG_LEVELS)[number]

export type LogEntry = {
  seq: number
  timestamp: string
  level: LogLevel
  logger: string
  message: string
  session_id: string | null
  agent: string | null
}

export type LogStreamStatus = 'connecting' | 'open' | 'reconnecting' | 'closed'

const RECONNECT_DELAYS_MS = [500, 1000, 2000, 5000, 10000]

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

function nullableString(value: unknown): string | null | undefined {
  return value === null || value === undefined
    ? null
    : typeof value === 'string'
      ? value
      : undefined
}

/** One untrusted frame of the feed, or null when it is not a well-formed log entry. */
export function parseLogEntry(value: unknown): LogEntry | null {
  if (!isRecord(value)) return null
  const { seq, timestamp, level, logger, message } = value
  const sessionId = nullableString(value.session_id)
  const agent = nullableString(value.agent)
  if (
    typeof seq !== 'number' ||
    !Number.isSafeInteger(seq) ||
    typeof timestamp !== 'string' ||
    Number.isNaN(Date.parse(timestamp)) ||
    !LOG_LEVELS.includes(level as LogLevel) ||
    typeof logger !== 'string' ||
    typeof message !== 'string' ||
    sessionId === undefined ||
    agent === undefined
  )
    return null
  return {
    seq,
    timestamp,
    level: level as LogLevel,
    logger,
    message,
    session_id: sessionId,
    agent,
  }
}

/** The feed endpoint for an API origin; an empty origin means the page's own. */
export function logStreamUrl(apiOrigin: string, pageOrigin: string): string {
  return `${(apiOrigin || pageOrigin).replace(/^http/, 'ws')}/api/logs/ws`
}

export type LogStreamHandlers = {
  onEntry: (entry: LogEntry) => void
  /** `open` fires on every (re)connection: the server then replays its recent history. */
  onStatus: (status: LogStreamStatus) => void
}

export type LogStreamHandle = { close: () => void }

export function openLogStream(
  url: string,
  { onEntry, onStatus }: LogStreamHandlers,
  createSocket: (url: string) => WebSocket = (target) => new WebSocket(target),
): LogStreamHandle {
  let socket: WebSocket | null = null
  let timer: ReturnType<typeof setTimeout> | undefined
  let attempts = 0
  let closed = false

  function connect() {
    onStatus(attempts === 0 ? 'connecting' : 'reconnecting')
    const current = createSocket(url)
    socket = current
    current.onopen = () => {
      attempts = 0
      onStatus('open')
    }
    current.onmessage = (event: MessageEvent) => {
      try {
        const entry = parseLogEntry(JSON.parse(String(event.data)))
        if (entry) onEntry(entry)
      } catch {
        // A malformed frame is skipped: the feed keeps going.
      }
    }
    current.onclose = () => {
      if (closed) return
      const delay = RECONNECT_DELAYS_MS[Math.min(attempts, RECONNECT_DELAYS_MS.length - 1)]
      attempts += 1
      onStatus('reconnecting')
      timer = setTimeout(connect, delay)
    }
  }

  connect()
  return {
    close() {
      closed = true
      clearTimeout(timer)
      socket?.close()
      onStatus('closed')
    },
  }
}

/** What produced an entry: the agent that was running, or "system" for the app and the server. */
export function logSource(entry: LogEntry): string {
  return entry.agent ?? 'system'
}

export type MessagePart = { text: string; kind: 'event' | 'key' | 'value' | 'plain' }

/**
 * Splits a `event.name key=value key=value` message so the viewer can highlight it. Only the first
 * line is structured; anything after it (a traceback) stays plain.
 */
export function tokenizeMessage(message: string): MessagePart[] {
  const [first = '', ...rest] = message.split('\n')
  const parts: MessagePart[] = []
  const pattern = /(\S+?)=(\S+)|(\S+)/g
  let index = 0
  for (const match of first.matchAll(pattern)) {
    const [text, key, value, word] = match
    if (match.index > index) parts.push({ text: first.slice(index, match.index), kind: 'plain' })
    index = match.index + text.length
    if (key !== undefined && value !== undefined) {
      parts.push({ text: `${key}=`, kind: 'key' }, { text: value, kind: 'value' })
    } else if (parts.length === 0 && word && /^[a-z_]+(\.[a-z_]+)+$/.test(word)) {
      parts.push({ text: word, kind: 'event' })
    } else {
      parts.push({ text: word ?? text, kind: 'plain' })
    }
  }
  if (index < first.length) parts.push({ text: first.slice(index), kind: 'plain' })
  if (rest.length) parts.push({ text: `\n${rest.join('\n')}`, kind: 'plain' })
  return parts
}
