<script setup lang="ts">
import { renderAssistantMarkdown } from '../../services/markdown/markdown'
import type { TravelResult } from './dto/tool-results.dto'

defineProps<{ result: TravelResult }>()
</script>

<template>
  <section class="flex flex-col gap-3" data-testid="travel-answer" aria-label="Trip proposal">
    <p v-if="result.status === 'unavailable'" class="text-destructive" role="alert">
      The travel search is unavailable{{ result.detail ? `: ${result.detail}` : '' }}
    </p>
    <div v-else class="markdown" v-html="renderAssistantMarkdown(result.answer)" />
  </section>
</template>
