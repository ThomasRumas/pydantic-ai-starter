<script setup lang="ts">
import { computed } from 'vue'
import {
  ASK_USER_TOOL,
  SHOPPING_TOOL,
  TRAVEL_TOOL,
  WEB_RESEARCH_TOOL,
} from '../../services/chat-history/chat-history'
import { Badge } from '../ui/badge'
import AskUserForm from './AskUserForm.vue'
import { toolLabel, type ToolPart } from './ChatPanel.utils'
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
    return form ? ({ kind: 'ask_user', form } as const) : null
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
</script>

<template>
  <AskUserForm
    v-if="view?.kind === 'ask_user'"
    :form="view.form"
    :answer="answer"
    :disabled="disabled"
    @submit="$emit('submit', $event)"
  />
  <ShoppingResults v-else-if="view?.kind === 'shopping'" :result="view.result" />
  <ResearchAnswer v-else-if="view?.kind === 'research'" :result="view.result" />
  <TravelAnswer v-else-if="view?.kind === 'travel'" :result="view.result" />
  <Badge v-else variant="outline" class="w-fit font-normal" :data-state="part.state">{{
    toolLabel(part)
  }}</Badge>
</template>
