<script setup lang="ts">
import { Plus } from '@lucide/vue'
import { Button } from '../ui/button'
import { CardHeader, CardTitle } from '../ui/card'

defineProps<{
  navigationLocked: boolean
}>()
const emit = defineEmits<{
  'new-chat': []
}>()
</script>

<template>
  <CardHeader class="flex flex-row items-center justify-between gap-4 px-5 py-5 sm:px-8">
    <CardTitle class="text-base tracking-tight sm:text-lg"
      >Pydantic AI <span class="text-muted-foreground">· Signal console</span></CardTitle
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
