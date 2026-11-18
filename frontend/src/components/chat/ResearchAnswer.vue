<script setup lang="ts">
import { renderAssistantMarkdown } from '../../services/markdown/markdown'
import type { WebResearchResult } from './dto/tool-results.dto'

defineProps<{ result: WebResearchResult }>()
</script>

<template>
  <section class="flex flex-col gap-3" data-testid="research-answer" aria-label="Web research">
    <p v-if="result.status === 'search_unavailable'" class="text-destructive" role="alert">
      Web search is unavailable right now{{ result.detail ? `: ${result.detail}` : '' }}.
    </p>
    <p v-else-if="result.status === 'no_results'" class="text-muted-foreground" role="status">
      The web search returned no results.
    </p>
    <template v-else>
      <div class="markdown" v-html="renderAssistantMarkdown(result.answer)" />
      <div v-if="result.sources.length">
        <h3 class="text-sm font-semibold">Sources</h3>
        <ol class="mt-1 flex flex-col gap-0.5 text-sm">
          <li v-for="source in result.sources" :key="source.number">
            [{{ source.number }}]
            <a
              :href="source.url"
              target="_blank"
              rel="noopener noreferrer"
              class="break-all underline"
              >{{ source.title || source.url }}</a
            >
          </li>
        </ol>
      </div>
    </template>
  </section>
</template>
