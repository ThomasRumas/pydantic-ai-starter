import { computed, ref, shallowRef } from 'vue'
import { defineStore } from 'pinia'
import {
  LOG_LEVELS,
  logSource,
  logStreamUrl,
  openLogStream,
  type LogEntry,
  type LogLevel,
  type LogStreamHandle,
  type LogStreamStatus,
} from '../../services/log-stream/log-stream'

export const MAX_LOG_ENTRIES = 2000

export const useLogsStore = defineStore('logs', () => {
  const entries = ref<LogEntry[]>([])
  const status = ref<LogStreamStatus>('closed')
  const paused = ref(false)
  // Facets: everything is shown until a value is unchecked, so new agents appear on their own.
  const excludedLevels = ref<LogLevel[]>([])
  const excludedSources = ref<string[]>([])
  const search = ref('')
  // The list as it was when the user paused: new entries keep arriving behind it.
  const frozen = shallowRef<LogEntry[] | null>(null)
  let handle: LogStreamHandle | null = null

  const shown = computed(() => (paused.value && frozen.value ? frozen.value : entries.value))
  const searched = computed(() => {
    const needle = search.value.trim().toLowerCase()
    return needle
      ? shown.value.filter((entry) =>
          `${entry.logger} ${entry.message}`.toLowerCase().includes(needle),
        )
      : shown.value
  })
  const visible = computed(() =>
    searched.value.filter(
      (entry) =>
        !excludedLevels.value.includes(entry.level) &&
        !excludedSources.value.includes(logSource(entry)),
    ),
  )

  /** Facet values with their counts over the searched entries, in a stable order. */
  const levelCounts = computed(() =>
    LOG_LEVELS.map((level) => ({
      value: level,
      count: searched.value.filter((entry) => entry.level === level).length,
    })).filter(({ count, value }) => count > 0 || excludedLevels.value.includes(value)),
  )
  const sourceCounts = computed(() => {
    const counts = new Map<string, number>()
    for (const entry of searched.value)
      counts.set(logSource(entry), (counts.get(logSource(entry)) ?? 0) + 1)
    for (const value of excludedSources.value) if (!counts.has(value)) counts.set(value, 0)
    return [...counts].map(([value, count]) => ({ value, count })).sort((a, b) => b.count - a.count)
  })

  function toggle<T>(list: { value: T[] }, value: T) {
    list.value = list.value.includes(value)
      ? list.value.filter((item) => item !== value)
      : [...list.value, value]
  }
  const toggleLevel = (level: LogLevel) => toggle(excludedLevels, level)
  const toggleSource = (source: string) => toggle(excludedSources, source)

  function append(entry: LogEntry) {
    const next = [...entries.value, entry]
    entries.value = next.length > MAX_LOG_ENTRIES ? next.slice(-MAX_LOG_ENTRIES) : next
  }

  /** Idempotent: the feed is opened when the logs screen needs it, never on store creation. */
  function connect(apiOrigin: string, pageOrigin: string) {
    if (handle) return
    handle = openLogStream(logStreamUrl(apiOrigin, pageOrigin), {
      onEntry: append,
      onStatus: (next) => {
        status.value = next
        // The server replays its history on every connection: start from a clean list.
        if (next === 'open') entries.value = []
      },
    })
  }

  function disconnect() {
    handle?.close()
    handle = null
  }

  function togglePause() {
    paused.value = !paused.value
    frozen.value = paused.value ? entries.value : null
  }

  function clear() {
    entries.value = []
    frozen.value = paused.value ? [] : null
  }

  return {
    entries,
    status,
    paused,
    excludedLevels,
    excludedSources,
    search,
    visible,
    levelCounts,
    sourceCounts,
    toggleLevel,
    toggleSource,
    connect,
    disconnect,
    togglePause,
    clear,
  }
})
