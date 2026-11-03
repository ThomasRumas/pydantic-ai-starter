<script setup lang="ts">
import DelegatedSpecialistPanel from './DelegatedSpecialistPanel.vue'
import type { DelegatedSpecialistPanel as DelegatedSpecialistPanelState } from './ChatPanel.utils'

defineProps<{
  panels: DelegatedSpecialistPanelState[]
}>()
</script>

<template>
  <aside
    class="flex min-w-0 flex-col gap-3 rounded-xl border bg-card p-4 text-card-foreground shadow-sm"
    aria-label="Delegated specialist work"
    data-layout-region="specialist-aside"
  >
    <div>
      <h2 class="text-sm font-semibold">Delegated work</h2>
      <p class="mt-1 text-xs text-muted-foreground">Specialists working alongside Signal.</p>
    </div>
    <p v-if="panels.length === 0" class="text-sm text-muted-foreground" data-empty-state>
      No specialist work yet.
    </p>
    <div v-else class="flex flex-col gap-2">
      <DelegatedSpecialistPanel v-for="panel in panels" :key="panel.invocation_id" :panel="panel" />
    </div>
  </aside>
</template>
