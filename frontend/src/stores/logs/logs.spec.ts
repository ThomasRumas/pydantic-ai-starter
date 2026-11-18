import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import type { LogEntry, LogStreamHandlers } from '../../services/log-stream/log-stream'
import { MAX_LOG_ENTRIES, useLogsStore } from './logs'

const feed = vi.hoisted(() => ({
  handlers: null as LogStreamHandlers | null,
  close: vi.fn<() => void>(),
}))
vi.mock('../../services/log-stream/log-stream', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../../services/log-stream/log-stream')>()),
  openLogStream: (_url: string, handlers: LogStreamHandlers) => {
    feed.handlers = handlers
    return { close: feed.close }
  },
}))

const entry = (seq: number, overrides: Partial<LogEntry> = {}): LogEntry => ({
  seq,
  timestamp: '2026-11-18T10:00:00.000Z',
  level: 'info',
  logger: 'src.test',
  message: `message ${seq}`,
  session_id: null,
  agent: null,
  ...overrides,
})

describe('logs store', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    feed.handlers = null
    feed.close.mockClear()
  })

  it('opens the feed on demand only, and only once', () => {
    const store = useLogsStore()
    expect(feed.handlers).toBeNull()
    store.connect('http://api', 'http://page')
    const first = feed.handlers
    store.connect('http://api', 'http://page')
    expect(feed.handlers).toBe(first)
    store.disconnect()
    expect(feed.close).toHaveBeenCalledOnce()
  })

  it('starts from a clean list on every (re)connection, since the server replays its history', () => {
    const store = useLogsStore()
    store.connect('', 'http://page')
    feed.handlers?.onStatus('open')
    feed.handlers?.onEntry(entry(1))
    feed.handlers?.onStatus('reconnecting')
    feed.handlers?.onStatus('open')
    expect(store.entries).toEqual([])
    expect(store.status).toBe('open')
  })

  it('keeps a bounded number of entries, newest last', () => {
    const store = useLogsStore()
    store.connect('', 'http://page')
    for (let seq = 1; seq <= MAX_LOG_ENTRIES + 5; seq += 1) feed.handlers?.onEntry(entry(seq))
    expect(store.entries).toHaveLength(MAX_LOG_ENTRIES)
    expect(store.entries.at(-1)?.seq).toBe(MAX_LOG_ENTRIES + 5)
    expect(store.entries[0]?.seq).toBe(6)
  })

  it('filters through unchecked facets and text, and counts what each facet holds', () => {
    const store = useLogsStore()
    store.connect('', 'http://page')
    feed.handlers?.onEntry(entry(1, { level: 'debug' }))
    feed.handlers?.onEntry(
      entry(2, { level: 'warning', agent: 'shopping', message: 'Amazon blocked' }),
    )
    feed.handlers?.onEntry(entry(3, { level: 'error', agent: 'web_research' }))
    expect(store.sourceCounts).toEqual([
      { value: 'system', count: 1 },
      { value: 'shopping', count: 1 },
      { value: 'web_research', count: 1 },
    ])
    expect(store.levelCounts.map(({ value }) => value)).toEqual(['debug', 'warning', 'error'])

    store.toggleLevel('debug')
    expect(store.visible.map((e) => e.seq)).toEqual([2, 3])
    store.toggleSource('web_research')
    expect(store.visible.map((e) => e.seq)).toEqual([2])
    store.toggleSource('web_research')
    store.toggleLevel('debug')
    expect(store.visible).toHaveLength(3)

    store.search = 'amazon'
    expect(store.visible.map((e) => e.seq)).toEqual([2])
    expect(store.sourceCounts).toEqual([{ value: 'shopping', count: 1 }])
  })

  it('freezes the visible list while paused, then catches up', () => {
    const store = useLogsStore()
    store.connect('', 'http://page')
    feed.handlers?.onEntry(entry(1))
    store.togglePause()
    feed.handlers?.onEntry(entry(2))
    expect(store.visible.map((e) => e.seq)).toEqual([1])
    store.togglePause()
    expect(store.visible.map((e) => e.seq)).toEqual([1, 2])
  })

  it('clears the list', () => {
    const store = useLogsStore()
    store.connect('', 'http://page')
    feed.handlers?.onEntry(entry(1))
    store.clear()
    expect(store.visible).toEqual([])
  })
})
