<script setup lang="ts">
import { ref, watch } from 'vue'
import { Badge } from '../ui/badge'
import { renderAssistantMarkdown } from '../../services/markdown/markdown'
import { toolLabel, type DelegatedSpecialistPanel, type ToolPart } from './ChatPanel.utils'

const props = defineProps<{ panel: DelegatedSpecialistPanel }>()
const isOpen = ref(props.panel.status === 'active')

watch(
  () => props.panel.status,
  (status) => {
    isOpen.value = status === 'active'
  },
)

function specialistLabel(name: DelegatedSpecialistPanel['specialist']): string {
  return name === 'web_search' ? 'Web search specialist' : 'Custom tools specialist'
}

function onToggle(event: Event) {
  isOpen.value = (event.currentTarget as HTMLDetailsElement).open
}
</script>

<template>
  <details
    :open="isOpen"
    class="rounded-lg border bg-muted/20 px-3 py-2 text-sm"
    :data-specialist="panel.specialist"
    @toggle="onToggle"
  >
    <summary class="flex cursor-pointer list-none items-center justify-between gap-3 font-medium">
      <span>{{ specialistLabel(panel.specialist) }}</span>
      <Badge variant="outline" :data-status="panel.status">{{ panel.status }}</Badge>
    </summary>
    <div class="mt-3 flex flex-col gap-2 border-t pt-3" data-specialist-content>
      <div
        class="flex flex-wrap gap-2 text-xs text-muted-foreground"
        aria-label="Specialist metadata"
      >
        <Badge variant="outline">Model: {{ panel.model ?? 'Unavailable' }}</Badge>
        <Badge variant="outline">Context: {{ panel.context_size ?? 'Unavailable' }}</Badge>
        <Badge variant="outline">Input: {{ panel.input_tokens ?? 'Unavailable' }}</Badge>
        <Badge variant="outline">Output: {{ panel.output_tokens ?? 'Unavailable' }}</Badge>
        <Badge variant="outline">Cache read: {{ panel.cache_read_tokens ?? 'Unavailable' }}</Badge>
        <Badge variant="outline">Total: {{ panel.total_tokens ?? 'Unavailable' }}</Badge>
      </div>
      <div v-if="panel.text" v-html="renderAssistantMarkdown(panel.text)" />
      <Badge
        v-for="activity in panel.activities"
        :key="activity.id"
        variant="outline"
        class="w-fit max-w-full whitespace-normal break-all font-normal"
      >
        {{
          toolLabel({
            type: `tool-${activity.tool_name}`,
            state: activity.tool_state,
            toolName: activity.tool_name,
            errorText: activity.detail,
          } as ToolPart)
        }}
      </Badge>
      <p v-if="panel.status === 'failed'" class="text-destructive">{{ panel.status }}</p>
      <p v-else-if="panel.status === 'cancelled'" class="text-muted-foreground">cancelled</p>
    </div>
  </details>
</template>
