<script setup lang="ts">
import { storeToRefs } from 'pinia'
import { Card, CardContent, CardHeader, CardTitle } from '../ui/card'
import { useAgentPreferencesStore } from '../../stores/agent-preferences/agent-preferences'

const store = useAgentPreferencesStore()
const { agents, preferences, discarded, storageAvailable, loadError } = storeToRefs(store)

function selectModel(agent: string, event: Event) {
  const value = (event.target as HTMLSelectElement).value
  store.setModel(agent, value || null)
}
</script>
<template>
  <section class="mx-auto flex w-full max-w-3xl flex-col gap-4" aria-label="Agent administration">
    <p class="text-sm text-muted-foreground">
      Model selections are saved in this browser only. Providers are configured server-side and are
      read-only here.
    </p>

    <p v-if="loadError" role="alert" class="text-sm text-destructive">{{ loadError }}</p>
    <p v-else-if="agents === null" role="status" class="text-sm text-muted-foreground">
      Loading agent configuration…
    </p>
    <p v-else-if="agents.length === 0" role="status" class="text-sm text-muted-foreground">
      The backend has no configured agents.
    </p>

    <template v-else>
      <Card v-for="agent in agents" :key="agent.name" :data-agent="agent.name">
        <CardHeader>
          <CardTitle class="capitalize">{{ agent.name.replaceAll('_', ' ') }}</CardTitle>
        </CardHeader>
        <CardContent class="flex flex-col gap-3">
          <p class="text-sm text-muted-foreground">
            Provider: <code class="break-all">{{ agent.provider }}</code>
          </p>
          <div class="flex flex-col gap-1">
            <label class="text-sm font-medium" :for="`admin-model-${agent.name}`">Model</label>
            <select
              :id="`admin-model-${agent.name}`"
              class="h-9 w-full rounded-md border border-input bg-transparent px-3 text-sm"
              :value="preferences[agent.name] ?? ''"
              :disabled="agent.models.length === 0"
              @change="selectModel(agent.name, $event)"
            >
              <option value="">Backend default ({{ agent.defaultModel }})</option>
              <option v-for="model in agent.models" :key="model.id" :value="model.id">
                {{ model.id }}
              </option>
            </select>
          </div>
          <p v-if="agent.models.length === 0" role="alert" class="text-sm text-destructive">
            No models are available from this provider.
          </p>
          <p
            v-else-if="discarded.includes(agent.name)"
            role="status"
            class="text-sm text-amber-500"
          >
            The saved model is no longer available from this provider — reset to the backend
            default.
          </p>
          <p
            v-else-if="preferences[agent.name]"
            role="status"
            class="text-sm text-muted-foreground"
          >
            Saved locally for this browser.
          </p>
        </CardContent>
      </Card>
    </template>

    <p v-if="!storageAvailable" role="alert" class="text-sm text-destructive">
      Browser storage is unavailable — selections apply until this page is reloaded.
    </p>
  </section>
</template>
