<script setup lang="ts">
import { computed } from 'vue'
import {
  ASK_USER_TOOL,
  SHOPPING_TOOL,
  TRAVEL_TOOL,
  WEB_RESEARCH_TOOL,
} from '../../services/chat-history/chat-history'
import { Wrench } from '@lucide/vue'
import { CodeBlock, CodeBlockContent } from '../ui/code-block'
import {
  Trace,
  TraceCollapsible,
  TraceCollapsibleContent,
  TraceCollapsibleTrigger,
  TraceIcon,
  TraceLine,
  TraceTitle,
} from '../ui/trace'
import AskUserForm from './AskUserForm.vue'
import { formatToolOutput, toolTitle, type ToolPart } from './ChatPanel.utils'
import { parseAskUser, parseShopping, parseTravel, parseWebResearch } from './dto/tool-results.dto'
import ResearchAnswer from './ResearchAnswer.vue'
import ShoppingResults from './ShoppingResults.vue'
import TravelAnswer from './TravelAnswer.vue'

const props = defineProps<{
  part: ToolPart & { input?: unknown; output?: unknown }
  /** The user message that followed the part: the questions it asked are then answered. */
  answer?: string
  disabled?: boolean
}>()
defineEmits<{ submit: [message: string] }>()

const view = computed(() => {
  const { type, state, output } = props.part
  if (state !== 'output-available') return null
  if (type === ASK_USER_TOOL) {
    const form = parseAskUser(output)
    return form ? ({ kind: 'ask_user_questions', form } as const) : null
  }
  if (type === SHOPPING_TOOL) {
    const result = parseShopping(output)
    return result ? ({ kind: 'shopping', result } as const) : null
  }
  if (type === WEB_RESEARCH_TOOL) {
    const result = parseWebResearch(output)
    return result ? ({ kind: 'research', result } as const) : null
  }
  if (type === TRAVEL_TOOL) {
    const result = parseTravel(output)
    return result ? ({ kind: 'travel', result } as const) : null
  }
  return null
})
const running = computed(() =>
  ['partial-streaming', 'input-streaming', 'input-available'].includes(props.part.state ?? ''),
)
const finished = computed(
  () => props.part.state === 'output-available' || props.part.state === 'output-error',
)
const traceContent = computed(() =>
  props.part.state === 'output-error'
    ? (props.part.errorText ?? '')
    : formatToolOutput(props.part.output),
)
</script>

<template>
  <AskUserForm
    v-if="view?.kind === 'ask_user_questions'"
    :form="view.form"
    :answer="answer"
    :disabled="disabled"
    @submit="$emit('submit', $event)"
  />
  <ShoppingResults v-else-if="view?.kind === 'shopping'" :result="view.result" />
  <ResearchAnswer v-else-if="view?.kind === 'research'" :result="view.result" />
  <TravelAnswer v-else-if="view?.kind === 'travel'" :result="view.result" />
  <Trace v-else data-testid="tool-trace" class="w-full">
    <TraceCollapsible v-if="finished">
      <TraceCollapsibleTrigger>
        <TraceLine :status="part.state === 'output-error' ? 'error' : undefined">
          <TraceIcon><Wrench /></TraceIcon>
          <TraceTitle>{{ toolTitle(part) }}</TraceTitle>
        </TraceLine>
      </TraceCollapsibleTrigger>
      <TraceCollapsibleContent>
        <CodeBlock size="sm">
          <CodeBlockContent wrap class="max-h-64">{{ traceContent }}</CodeBlockContent>
        </CodeBlock>
      </TraceCollapsibleContent>
    </TraceCollapsible>
    <TraceLine v-else :status="running ? 'running' : undefined">
      <TraceIcon><Wrench /></TraceIcon>
      <TraceTitle>{{ toolTitle(part) }}</TraceTitle>
    </TraceLine>
  </Trace>
</template>
