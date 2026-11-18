import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import fc from 'fast-check'
import {
  logSource,
  logStreamUrl,
  openLogStream,
  parseLogEntry,
  tokenizeMessage,
  type LogEntry,
  type LogStreamStatus,
} from './log-stream'

const entryFixture: LogEntry = {
  seq: 1,
  timestamp: '2026-11-18T10:00:00.000Z',
  level: 'info',
  logger: 'src.application.shopping',
  message: 'shopping.merchant_done merchant=LDLC offers=3',
  session_id: null,
  agent: 'shopping',
}

class FakeSocket {
  onopen: (() => void) | null = null
  onmessage: ((event: { data: string }) => void) | null = null
  onclose: (() => void) | null = null
  close = vi.fn<() => void>()
}

describe('parseLogEntry', () => {
  it('accepts a well-formed frame', () => {
    expect(parseLogEntry(entryFixture)).toEqual(entryFixture)
    expect(
      parseLogEntry({ ...entryFixture, session_id: undefined, agent: undefined }),
    ).toMatchObject({
      session_id: null,
      agent: null,
    })
  })

  it('rejects anything that is not a log entry', () => {
    expect(parseLogEntry({ ...entryFixture, level: 'verbose' })).toBeNull()
    expect(parseLogEntry({ ...entryFixture, timestamp: 'yesterday' })).toBeNull()
    expect(parseLogEntry({ ...entryFixture, seq: 1.5 })).toBeNull()
    expect(parseLogEntry({ ...entryFixture, agent: 3 })).toBeNull()
    fc.assert(
      fc.property(fc.anything(), (value) => {
        expect(parseLogEntry(value)).toBeNull()
      }),
    )
  })
})

describe('logStreamUrl', () => {
  it('turns the API origin into a WebSocket endpoint, falling back on the page origin', () => {
    expect(logStreamUrl('http://localhost:8000', 'http://localhost:5173')).toBe(
      'ws://localhost:8000/api/logs/ws',
    )
    expect(logStreamUrl('', 'https://app.example')).toBe('wss://app.example/api/logs/ws')
  })
})

describe('openLogStream', () => {
  const sockets: FakeSocket[] = []
  const createSocket = () => {
    const socket = new FakeSocket()
    sockets.push(socket)
    return socket as unknown as WebSocket
  }
  beforeEach(() => {
    sockets.length = 0
    vi.useFakeTimers()
  })
  afterEach(() => vi.useRealTimers())

  it('reports its status and delivers valid entries, skipping malformed frames', () => {
    const statuses: LogStreamStatus[] = []
    const entries: unknown[] = []
    openLogStream(
      'ws://x/api/logs/ws',
      { onEntry: (e) => entries.push(e), onStatus: (s) => statuses.push(s) },
      createSocket,
    )
    const socket = sockets[0]!
    socket.onopen?.()
    socket.onmessage?.({ data: JSON.stringify(entryFixture) })
    socket.onmessage?.({ data: 'not json' })
    socket.onmessage?.({ data: JSON.stringify({ nope: true }) })
    expect(statuses).toEqual(['connecting', 'open'])
    expect(entries).toEqual([entryFixture])
  })

  it('reconnects with a growing delay after the connection drops', () => {
    const statuses: LogStreamStatus[] = []
    openLogStream(
      'ws://x',
      { onEntry: () => undefined, onStatus: (s) => statuses.push(s) },
      createSocket,
    )
    sockets[0]!.onclose?.()
    expect(sockets).toHaveLength(1)
    vi.advanceTimersByTime(500)
    expect(sockets).toHaveLength(2)
    sockets[1]!.onclose?.()
    vi.advanceTimersByTime(500)
    expect(sockets).toHaveLength(2)
    vi.advanceTimersByTime(500)
    expect(sockets).toHaveLength(3)
    expect(statuses).toContain('reconnecting')
  })

  it('stops for good once closed', () => {
    const statuses: LogStreamStatus[] = []
    const handle = openLogStream(
      'ws://x',
      { onEntry: () => undefined, onStatus: (s) => statuses.push(s) },
      createSocket,
    )
    sockets[0]!.onclose?.()
    handle.close()
    vi.advanceTimersByTime(60_000)
    expect(sockets).toHaveLength(1)
    expect(statuses.at(-1)).toBe('closed')
  })
})

describe('tokenizeMessage', () => {
  it('separates the event name, the keys and the values of a structured message', () => {
    expect(tokenizeMessage('crawl.page_fetched url=https://a status=200')).toEqual([
      { text: 'crawl.page_fetched', kind: 'event' },
      { text: ' ', kind: 'plain' },
      { text: 'url=', kind: 'key' },
      { text: 'https://a', kind: 'value' },
      { text: ' ', kind: 'plain' },
      { text: 'status=', kind: 'key' },
      { text: '200', kind: 'value' },
    ])
  })

  it('leaves free text and tracebacks plain', () => {
    expect(tokenizeMessage('connection open').every((part) => part.kind === 'plain')).toBe(true)
    const parts = tokenizeMessage('agent.failed agent=shopping\nTraceback (most recent call last)')
    expect(parts.at(-1)).toEqual({
      text: '\nTraceback (most recent call last)',
      kind: 'plain',
    })
  })

  it('never loses or invents text', () => {
    fc.assert(
      fc.property(fc.string(), (message) => {
        expect(
          tokenizeMessage(message)
            .map((part) => part.text)
            .join(''),
        ).toBe(message)
      }),
    )
  })

  it('names the source of an entry', () => {
    expect(logSource({ ...entryFixture, agent: 'shopping' })).toBe('shopping')
    expect(logSource({ ...entryFixture, agent: null })).toBe('system')
  })
})
