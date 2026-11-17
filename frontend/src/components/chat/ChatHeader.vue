<script setup lang="ts">
import { Plus } from '@lucide/vue'
import { Badge } from '../ui/badge'
import { Button } from '../ui/button'
import { CardHeader, CardTitle } from '../ui/card'

defineProps<{
  navigationLocked: boolean
  sessionTitle?: string
}>()
const emit = defineEmits<{
  'new-chat': []
}>()
</script>

<template>
  <CardHeader class="flex flex-row items-center justify-between gap-4 px-5 py-5 sm:px-8">
    <CardTitle class="flex min-w-0 items-center gap-3 text-base tracking-tight sm:text-lg"
      >Pydantic AI <span class="text-muted-foreground">· Signal console</span
      ><Badge
        v-if="sessionTitle"
        variant="secondary"
        class="max-w-56 truncate text-xs font-normal"
        aria-label="Current session"
        >{{ sessionTitle }}</Badge
      ></CardTitle
    >
    <Button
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
  </CardHeader>
</template>
