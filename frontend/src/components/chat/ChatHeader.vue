<script setup lang="ts">
import { Plus, Wifi } from '@lucide/vue'
import { ref } from 'vue'
import { Badge } from '../ui/badge'
import { Button } from '../ui/button'
import { CardHeader, CardTitle } from '../ui/card'
import type { ModelInfoDTO, ModelsInfoDTO, SessionMetrics } from './dto/chat.dto'

defineProps<{
  metrics: SessionMetrics
  navigationLocked: boolean
}>()
const emit = defineEmits<{
  'new-chat': []
}>()

const apiOrigin = import.meta.env.VITE_API_URL?.trim().replace(/\/+$/, '') ?? ''
const modelName = ref('Unavailable')
const contextSize = ref<number | null>(null)

void fetch(`${apiOrigin}/api/models-info`)
  .then((response) => {
    if (!response.ok) throw new Error('Model metadata unavailable')
    return response.json() as Promise<ModelsInfoDTO>
  })
  .then((payload) => {
    const models = Array.isArray(payload.models) ? payload.models : []
    const first = models[0] as ModelInfoDTO | undefined
    if (typeof first?.id === 'string' && first.id) modelName.value = first.id
    if (typeof first?.context_size === 'number' && first.context_size > 0)
      contextSize.value = first.context_size
  })
  .catch(() => undefined)
</script>

<template>
  <CardHeader class="flex flex-row items-center justify-between gap-4 border-b px-5 py-5 sm:px-8">
    <div class="min-w-0">
      <CardTitle class="text-base tracking-tight sm:text-lg"
        >Pydantic AI <span class="text-muted-foreground">· Signal console</span></CardTitle
      >
      <div
        class="mt-2 flex flex-wrap gap-2 text-xs text-muted-foreground"
        aria-label="Chat metadata"
      >
        <Badge variant="outline">Model: {{ modelName }}</Badge>
        <Badge variant="outline">Context: {{ contextSize ?? 'Unavailable' }}</Badge>
        <Badge variant="outline">Input: {{ metrics.input_tokens }}</Badge>
        <Badge variant="outline">Output: {{ metrics.output_tokens }}</Badge>
        <Badge variant="outline">Cache read: {{ metrics.cache_read_tokens }}</Badge>
        <Badge variant="outline">Total: {{ metrics.total_tokens }}</Badge>
      </div>
    </div>
    <div class="flex items-center gap-3">
      <Badge variant="secondary" class="hidden gap-1.5 sm:flex"> <Wifi /> Local agent </Badge
      ><Button
        variant="outline"
        size="icon"
        type="button"
        aria-label="Start a new chat"
        title="New chat"
        :disabled="navigationLocked"
        @click="emit('new-chat')"
      >
        <Plus />
      </Button>
    </div>
  </CardHeader>
</template>
