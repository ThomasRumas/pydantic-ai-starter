<script setup lang="ts">
import { CircleAlert, CircleCheck, LoaderCircle } from '@lucide/vue'
import { computed, ref, watch } from 'vue'
import { Badge } from '../ui/badge'
import {
  Trace,
  TraceCollapsible,
  TraceCollapsibleContent,
  TraceCollapsibleTrigger,
  TraceIcon,
  TraceLine,
  TraceTitle,
} from '../ui/trace'
import { renderAssistantMarkdown } from '../../services/markdown/markdown'
import {
  specialistLabel,
  toolLabel,
  toolTitle,
  type DelegatedSpecialistPanel,
  type SpecialistActivity,
  type ToolPart,
} from './ChatPanel.utils'

const props = defineProps<{ panel: DelegatedSpecialistPanel }>()
const isOpen = ref(props.panel.status === 'active')

watch(
  () => props.panel.status,
  (status) => {
    isOpen.value = status === 'active'
  },
)

type LineStatus = 'running' | 'error' | 'pending' | undefined

const runStatus = computed<LineStatus>(() => {
  switch (props.panel.status) {
    case 'active':
      return 'running'
    case 'failed':
      return 'error'
    case 'cancelled':
      return 'pending'
    default:
      return undefined
  }
})

// 004 Trace vocabulary: toolTitle for successes/in-flight, toolLabel keeps the failure detail inline.
function activityView(activity: SpecialistActivity): {
  id: string
  status: LineStatus
  title: string
} {
  const part = {
    type: `tool-${activity.tool_name}`,
    state: activity.tool_state,
    toolName: activity.tool_name,
    errorText: activity.detail,
  } as ToolPart
  const title = activity.tool_state === 'output-error' ? toolLabel(part) : toolTitle(part)
  if (activity.tool_state === 'output-error') return { id: activity.id, status: 'error', title }
  if (activity.tool_state === 'output-available')
    return { id: activity.id, status: undefined, title }
  return {
    id: activity.id,
    status: props.panel.status === 'active' ? 'running' : 'pending',
    title,
  }
}

const activityViews = computed(() => props.panel.activities.map(activityView))
</script>

<template>
  <Trace :data-specialist="panel.specialist">
    <TraceCollapsible
      :open="isOpen"
      :unmount-on-hide="false"
      @update:open="isOpen = $event"
    >
      <TraceCollapsibleTrigger>
        <TraceLine :status="runStatus">
          <TraceIcon>
            <LoaderCircle v-if="runStatus === 'running'" class="animate-spin" />
            <CircleAlert v-else-if="runStatus === 'error' || runStatus === 'pending'" />
            <CircleCheck v-else />
          </TraceIcon>
          <TraceTitle>{{ specialistLabel(panel.specialist) }}</TraceTitle>
          <span class="flex flex-wrap gap-1.5" aria-label="Specialist metadata"
            ><Badge variant="outline">Input: {{ panel.input_tokens ?? 'Unavailable' }}</Badge
            ><Badge variant="outline">Output: {{ panel.output_tokens ?? 'Unavailable' }}</Badge
            ><Badge variant="outline"
              >Cache read: {{ panel.cache_read_tokens ?? 'Unavailable' }}</Badge
            ></span
          >
        </TraceLine>
      </TraceCollapsibleTrigger>
      <TraceCollapsibleContent class="flex flex-col gap-3" data-specialist-content>
        <div v-if="panel.text" class="markdown" v-html="renderAssistantMarkdown(panel.text)" />
        <Trace v-if="activityViews.length">
          <TraceLine v-for="view in activityViews" :key="view.id" :status="view.status">
            <TraceIcon>
              <LoaderCircle v-if="view.status === 'running'" class="animate-spin" />
              <CircleAlert v-else-if="view.status === 'error' || view.status === 'pending'" />
              <CircleCheck v-else />
            </TraceIcon>
            <TraceTitle>{{ view.title }}</TraceTitle>
          </TraceLine>
        </Trace>
        <p v-if="panel.status === 'failed'" class="text-destructive">{{ panel.status }}</p>
        <p v-else-if="panel.status === 'cancelled'" class="text-muted-foreground">cancelled</p>
      </TraceCollapsibleContent>
    </TraceCollapsible>
  </Trace>
</template>
