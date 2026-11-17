<script setup lang="ts">
import { ChevronDown } from '@lucide/vue'
import { computed, ref } from 'vue'
import DelegatedSpecialistPanel from './DelegatedSpecialistPanel.vue'
import { specialistLabel } from './ChatPanel.utils'
import type { DelegatedSpecialistPanel as DelegatedSpecialistPanelState } from './ChatPanel.utils'

const props = defineProps<{
  panels: DelegatedSpecialistPanelState[]
}>()

const names = computed(() =>
  [...new Set(props.panels.map((panel) => specialistLabel(panel.specialist)))].join(', '),
)
const open = ref(false)
</script>

<template>
  <aside
    class="shrink-0 rounded-lg border bg-[var(--card-sunken)] p-4 text-card-foreground"
    aria-label="Delegated specialist work"
    data-layout-region="specialist-aside"
  >
    <button
      type="button"
      class="flex w-full items-center justify-between gap-2 text-left transition-transform duration-100 active:scale-[0.99]"
      :aria-expanded="open"
      aria-controls="delegated-work-panels"
      @click="open = !open"
    >
      <span class="text-sm font-semibold">{{ names }}</span>
      <ChevronDown
        class="size-4 shrink-0 text-muted-foreground transition-transform duration-100"
        :class="open ? 'rotate-180' : ''"
      />
    </button>
    <div id="delegated-work-panels" v-show="open" class="mt-3 flex flex-col gap-2">
      <p v-if="panels.length === 0" class="text-sm text-muted-foreground" data-empty-state>
        No specialist work yet.
      </p>
      <TransitionGroup v-else name="panel" tag="div" class="flex flex-col gap-2">
        <DelegatedSpecialistPanel
          v-for="panel in panels"
          :key="panel.invocation_id"
          :panel="panel"
        />
      </TransitionGroup>
    </div>
  </aside>
</template>
