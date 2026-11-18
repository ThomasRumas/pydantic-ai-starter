import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { enableAutoUnmount, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { nextTick } from 'vue'
import type { LogEntry, LogStreamHandlers } from '../../services/log-stream/log-stream'
import LogsView from './LogsView.vue'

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
  logger: 'src.application.shopping',
  message: `shopping.merchant_done merchant=LDLC offers=${seq}`,
  session_id: null,
  agent: 'shopping',
  ...overrides,
})

describe('LogsView', () => {
  enableAutoUnmount(afterEach)
  beforeEach(() => {
    setActivePinia(createPinia())
    feed.handlers = null
    feed.close.mockClear()
  })

  it('connects when shown, streams entries, and disconnects when left', async () => {
    const wrapper = mount(LogsView)
    expect(feed.handlers).not.toBeNull()
    expect(wrapper.text()).toContain('No log entries yet.')

    feed.handlers?.onStatus('open')
    feed.handlers?.onEntry(entry(1))
    feed.handlers?.onEntry(entry(2, { level: 'error', message: 'agent.failed agent=shopping' }))
    await nextTick()

    expect(wrapper.get('[role="status"]').text()).toBe('Live')
    const rows = wrapper.findAll('[data-level]')
    expect(rows.map((row) => row.attributes('data-level'))).toEqual(['info', 'error'])
    expect(rows[0]?.text()).toContain('application.shopping')
    expect(rows[0]?.text()).toContain('merchant=LDLC offers=1')

    wrapper.unmount()
    expect(feed.close).toHaveBeenCalledOnce()
  })

  it('filters with the facets, and can be paused and cleared', async () => {
    const wrapper = mount(LogsView)
    feed.handlers?.onEntry(entry(1))
    feed.handlers?.onEntry(entry(2, { level: 'warning', message: 'amazon blocked' }))
    await nextTick()

    await wrapper.get('[aria-label="Filter logs"]').setValue('amazon')
    expect(wrapper.findAll('[data-level]')).toHaveLength(1)
    await wrapper.get('[aria-label="Filter logs"]').setValue('')

    expect(wrapper.get('[data-testid="log-count"]').text()).toBe('2 logs found')
    await wrapper.get('[aria-label="Show warning logs"]').setValue(false)
    expect(wrapper.findAll('[data-level]').map((row) => row.attributes('data-level'))).toEqual([
      'info',
    ])
    await wrapper.get('[aria-label="Show warning logs"]').setValue(true)
    expect(wrapper.findAll('[data-level]')).toHaveLength(2)

    const button = (label: string) =>
      wrapper.findAll('button').find((candidate) => candidate.text().includes(label))
    const pause = button('Pause')
    await pause?.trigger('click')
    feed.handlers?.onEntry(entry(3))
    await nextTick()
    expect(wrapper.findAll('[data-level]')).toHaveLength(2)
    expect(button('Resume')).toBeDefined()

    await button('Clear')?.trigger('click')
    expect(wrapper.text()).toContain('No log entries yet.')
  })
})
