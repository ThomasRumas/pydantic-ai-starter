<script setup lang="ts">
import { ArrowUpRight, Globe } from '@lucide/vue'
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
import type { WebResearchResult } from './dto/tool-results.dto'

defineProps<{ result: WebResearchResult }>()
</script>

<template>
  <section class="flex flex-col gap-3" data-testid="research-answer" aria-label="Web research">
    <p v-if="result.status === 'search_unavailable'" class="text-destructive" role="alert">
      Web search is unavailable right now{{ result.detail ? `: ${result.detail}` : '' }}.
    </p>
    <p v-else-if="result.status === 'no_results'" class="text-muted-foreground" role="status">
      The web search returned no results{{ result.detail ? `: ${result.detail}` : '' }}.
    </p>
    <template v-else>
      <div class="markdown" v-html="renderAssistantMarkdown(result.answer)" />
      <Trace v-if="result.sources.length">
        <TraceCollapsible default-open>
          <TraceCollapsibleTrigger>
            <TraceLine>
              <TraceIcon><Globe /></TraceIcon>
              <TraceTitle>Used {{ result.sources.length }} sources</TraceTitle>
            </TraceLine>
          </TraceCollapsibleTrigger>
          <TraceCollapsibleContent>
            <Trace>
              <a
                v-for="source in result.sources"
                :key="source.number"
                :href="source.url"
                target="_blank"
                rel="noopener noreferrer"
              >
                <TraceLine>
                  <TraceTitle>
                    {{ source.title || source.url }}
                    <span class="sr-only"> (opens in a new tab)</span>
                  </TraceTitle>
                  <TraceIcon><ArrowUpRight /></TraceIcon>
                </TraceLine>
              </a>
            </Trace>
          </TraceCollapsibleContent>
        </TraceCollapsible>
      </Trace>
    </template>
  </section>
</template>
