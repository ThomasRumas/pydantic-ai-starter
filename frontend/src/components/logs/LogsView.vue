<script setup lang="ts">
import { Eraser, PanelLeftClose, PanelLeftOpen, Pause, Play, Search } from '@lucide/vue'
import { storeToRefs } from 'pinia'
import { nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import {
  tokenizeMessage,
  type LogLevel,
  type MessagePart,
} from '../../services/log-stream/log-stream'
import { useLogsStore } from '../../stores/logs/logs'
import { Badge } from '../ui/badge'
import { Button } from '../ui/button'
import { Card } from '../ui/card'
import { Input } from '../ui/input'
import { shouldStayPinned } from '../chat/ChatPanel.utils'

const apiOrigin = import.meta.env.VITE_API_URL?.trim().replace(/\/+$/, '') ?? ''
const store = useLogsStore()
const {
  status,
  paused,
  search,
  visible,
  levelCounts,
  sourceCounts,
  excludedLevels,
  excludedSources,
} = storeToRefs(store)
const viewport = ref<HTMLElement | null>(null)
const showFacets = ref(true)

const levelBars: Record<LogLevel, string> = {
  debug: 'bg-muted-foreground/40',
  info: 'bg-sky-400/70',
  warning: 'bg-warning',
  error: 'bg-destructive',
  critical: 'bg-destructive',
}
const levelText: Record<LogLevel, string> = {
  debug: 'text-muted-foreground',
  info: 'text-sky-300',
  warning: 'text-warning',
  error: 'text-destructive',
  critical: 'text-destructive font-semibold',
}
const partClasses: Record<MessagePart['kind'], string> = {
  event: 'font-semibold text-primary',
  key: 'text-muted-foreground',
  value: 'text-foreground',
  plain: 'text-foreground/90',
}
const statusLabels = {
  connecting: 'Connecting…',
  open: 'Live',
  reconnecting: 'Reconnecting…',
  closed: 'Disconnected',
} as const

function pad(value: number, size = 2): string {
  return String(value).padStart(size, '0')
}

function date(timestamp: string): string {
  const d = new Date(timestamp)
  const day = d.toLocaleDateString(undefined, { month: 'short', day: '2-digit' })
  return `${day} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}.${pad(d.getMilliseconds(), 3)}`
}

onMounted(() => store.connect(apiOrigin, window.location.origin))
onUnmounted(() => store.disconnect())

watch(
  () => visible.value.length,
  () => {
    const el = viewport.value
    // measured before the DOM updates: follow the feed only while the user is at the bottom
    if (el && shouldStayPinned(el, 80)) void nextTick(() => (el.scrollTop = el.scrollHeight))
  },
)
</script>

<template>
  <Card class="flex h-full min-h-0 flex-col gap-0 overflow-hidden py-0" aria-label="Backend logs">
    <div class="flex flex-wrap items-center gap-3 border-b px-3 py-2">
      <Button
        variant="ghost"
        size="sm"
        type="button"
        :aria-pressed="showFacets"
        @click="showFacets = !showFacets"
      >
        <component :is="showFacets ? PanelLeftClose : PanelLeftOpen" class="size-4" />{{
          showFacets ? 'Hide controls' : 'Show controls'
        }}
      </Button>
      <span class="h-5 w-px bg-border" aria-hidden="true" />
      <span class="text-sm font-medium tabular-nums" data-testid="log-count"
        >{{ visible.length.toLocaleString() }} logs found</span
      >
      <Badge variant="outline" :data-status="status" role="status">{{
        statusLabels[status]
      }}</Badge>
      <div class="relative ml-auto">
        <Search
          class="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground"
        />
        <Input
          v-model="search"
          placeholder="Search logs…"
          aria-label="Filter logs"
          class="h-8 w-64 pl-8!"
        />
      </div>
      <Button variant="outline" size="sm" type="button" @click="store.togglePause()">
        <component :is="paused ? Play : Pause" class="size-4" />{{ paused ? 'Resume' : 'Pause' }}
      </Button>
      <Button variant="outline" size="sm" type="button" @click="store.clear()"
        ><Eraser class="size-4" />Clear</Button
      >
    </div>

    <div class="flex min-h-0 flex-1">
      <aside
        v-show="showFacets"
        class="w-56 shrink-0 overflow-y-auto border-r bg-[var(--card-sunken)] p-3 text-sm"
        aria-label="Log facets"
      >
        <section aria-labelledby="facet-status">
          <h3
            id="facet-status"
            class="mb-1 text-xs font-semibold tracking-wider text-muted-foreground uppercase"
          >
            Status
          </h3>
          <label
            v-for="facet in levelCounts"
            :key="facet.value"
            class="flex cursor-pointer items-center gap-2 rounded px-1 py-1 hover:bg-accent/50"
          >
            <input
              type="checkbox"
              class="accent-(--brand)"
              :checked="!excludedLevels.includes(facet.value)"
              :aria-label="`Show ${facet.value} logs`"
              @change="store.toggleLevel(facet.value)"
            />
            <span class="h-4 w-1 rounded-full" :class="levelBars[facet.value]" aria-hidden="true" />
            <span class="flex-1 capitalize">{{ facet.value }}</span>
            <span class="text-xs text-muted-foreground tabular-nums">{{ facet.count }}</span>
          </label>
        </section>
        <section class="mt-5" aria-labelledby="facet-agent">
          <h3
            id="facet-agent"
            class="mb-1 text-xs font-semibold tracking-wider text-muted-foreground uppercase"
          >
            Agent
          </h3>
          <label
            v-for="facet in sourceCounts"
            :key="facet.value"
            class="flex cursor-pointer items-center gap-2 rounded px-1 py-1 hover:bg-accent/50"
          >
            <input
              type="checkbox"
              class="accent-(--brand)"
              :checked="!excludedSources.includes(facet.value)"
              :aria-label="`Show ${facet.value} logs`"
              @change="store.toggleSource(facet.value)"
            />
            <span class="flex-1 truncate">{{ facet.value }}</span>
            <span class="text-xs text-muted-foreground tabular-nums">{{ facet.count }}</span>
          </label>
        </section>
      </aside>

      <div ref="viewport" class="min-h-0 min-w-0 flex-1 overflow-auto" role="log">
        <table class="w-full table-fixed border-collapse font-mono text-xs">
          <thead class="sticky top-0 z-10 bg-card">
            <tr
              class="border-b text-left text-[11px] tracking-wider text-muted-foreground uppercase"
            >
              <th class="w-1 p-0" aria-hidden="true" />
              <th class="w-44 px-3 py-2 font-semibold whitespace-nowrap">Date</th>
              <th class="w-28 px-3 py-2 font-semibold">Agent</th>
              <th class="w-48 px-3 py-2 font-semibold">Logger</th>
              <th class="px-3 py-2 font-semibold">Content</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="visible.length === 0" data-empty-state>
              <td colspan="5" class="px-3 py-6 text-center text-muted-foreground">
                No log entries yet.
              </td>
            </tr>
            <tr
              v-for="entry in visible"
              :key="entry.seq"
              class="border-b border-border/40 align-top hover:bg-accent/30"
              :data-level="entry.level"
            >
              <td class="relative w-1 p-0">
                <span
                  class="absolute inset-y-0 left-0 w-1"
                  :class="levelBars[entry.level]"
                  aria-hidden="true"
                />
              </td>
              <td class="px-3 py-1 whitespace-nowrap" :class="levelText[entry.level]">
                {{ date(entry.timestamp) }}
              </td>
              <td class="px-3 py-1">
                <Badge
                  v-if="entry.agent"
                  variant="secondary"
                  class="h-4 px-1.5 text-[10px] font-normal"
                  >{{ entry.agent }}</Badge
                ><span v-else class="text-muted-foreground">system</span>
              </td>
              <td class="max-w-48 truncate px-3 py-1 text-muted-foreground" :title="entry.logger">
                {{ entry.logger.replace(/^src\./, '') }}
              </td>
              <td class="px-3 py-1 whitespace-pre-wrap [overflow-wrap:anywhere]">
                <span
                  v-for="(part, index) in tokenizeMessage(entry.message)"
                  :key="index"
                  :class="partClasses[part.kind]"
                  >{{ part.text }}</span
                >
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </Card>
</template>
