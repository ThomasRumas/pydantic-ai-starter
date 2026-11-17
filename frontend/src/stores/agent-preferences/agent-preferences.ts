import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import {
  fetchAgentConfigurations,
  type AgentConfigurationEntry,
} from '../../services/agent-config/agent-config'

const STORAGE_KEY = 'agent-configurations-v1'

function resolveApiOrigin(): string {
  return import.meta.env.VITE_API_URL?.trim().replace(/\/+$/, '') ?? ''
}

type StoredEntry = { model?: unknown }
type StoredDocument = { agentConfigurations?: Record<string, StoredEntry> }

export const useAgentPreferencesStore = defineStore('agent-preferences', () => {
  // null distinguishes "not loaded" from a backend that configured zero agents.
  const agents = ref<AgentConfigurationEntry[] | null>(null)
  const preferences = ref<Record<string, string>>({})
  const discarded = ref<string[]>([])
  const storageAvailable = ref(true)
  const loadError = ref('')
  let inFlight: Promise<void> | null = null

  function readStored(): Record<string, string> {
    let raw: string | null
    try {
      raw = window.localStorage.getItem(STORAGE_KEY)
    } catch {
      storageAvailable.value = false
      return {}
    }
    if (!raw) return {}
    try {
      const document = JSON.parse(raw) as StoredDocument
      const table = document?.agentConfigurations
      if (typeof table !== 'object' || table === null) return {}
      const stored: Record<string, string> = {}
      for (const [agent, entry] of Object.entries(table))
        if (typeof entry?.model === 'string' && entry.model) stored[agent] = entry.model
      return stored
    } catch {
      return {} // invalid data is ignored; storage itself still works
    }
  }

  function writeStored(preferences: Record<string, string>): void {
    try {
      const document = {
        agentConfigurations: Object.fromEntries(
          Object.entries(preferences).map(([agent, model]) => [agent, { model }]),
        ),
      }
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(document))
    } catch {
      storageAvailable.value = false
    }
  }

  function applyStoredPreference(agent: AgentConfigurationEntry, model: string): boolean {
    return agent.models.some(({ id }) => id === model)
  }

  function load(): Promise<void> {
    if (inFlight) return inFlight
    inFlight = (async () => {
      loadError.value = ''
      try {
        const loaded = await fetchAgentConfigurations(resolveApiOrigin())
        const stored = readStored()
        const valid: Record<string, string> = {}
        const invalid: string[] = []
        for (const [agent, model] of Object.entries(stored)) {
          const entry = loaded.find((candidate) => candidate.name === agent)
          if (entry && applyStoredPreference(entry, model)) valid[agent] = model
          else invalid.push(agent)
        }
        agents.value = loaded
        preferences.value = valid
        discarded.value = invalid
        if (invalid.length) writeStored(valid) // §5.4 outdated preferences leave storage immediately
      } catch {
        agents.value = null
        loadError.value = 'Agent configuration could not be retrieved from the backend.'
      } finally {
        inFlight = null // a failed load stays retryable
      }
    })()
    return inFlight
  }

  function setModel(agent: string, model: string | null): void {
    if (!agents.value?.some((entry) => entry.name === agent)) return
    const next = { ...preferences.value }
    if (model) next[agent] = model
    else delete next[agent]
    preferences.value = next
    discarded.value = discarded.value.filter((name) => name !== agent)
    writeStored(next)
  }

  /** Valid preferences only: the backend validates again, but nothing invalid leaves the browser. */
  const effectiveAgentModels = computed(() => {
    const effective: Record<string, string> = {}
    if (!agents.value) return effective
    for (const agent of agents.value) {
      const model = preferences.value[agent.name]
      if (model && applyStoredPreference(agent, model)) effective[agent.name] = model
    }
    return effective
  })

  return {
    agents,
    preferences,
    discarded,
    storageAvailable,
    loadError,
    load,
    setModel,
    effectiveAgentModels,
  }
})
