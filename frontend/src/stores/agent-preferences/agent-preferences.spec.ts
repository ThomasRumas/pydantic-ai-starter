import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { useAgentPreferencesStore } from './agent-preferences'

const STORAGE_KEY = 'agent-configurations-v1'
const fetchMock = vi.fn<() => Promise<{ ok: boolean; json: () => Promise<unknown> }>>()

function agentsPayload(
  agents: Array<{ name: string; models: string[] }> = [
    { name: 'orchestrator', models: ['alpha', 'beta'] },
    { name: 'web_research', models: ['alpha'] },
  ],
) {
  return {
    agents: agents.map((agent) => ({
      name: agent.name,
      provider: 'https://api.example/v1',
      default_model: agent.models[0] ?? 'none',
      models: agent.models.map((id) => ({ id })),
    })),
  }
}

function seedStored(document: unknown) {
  window.localStorage.setItem(STORAGE_KEY, JSON.stringify(document))
}

describe('agent preferences store', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.unstubAllGlobals()
    window.localStorage.clear()
    vi.clearAllMocks()
    vi.stubGlobal('fetch', fetchMock)
    fetchMock.mockResolvedValue({ ok: true, json: async () => agentsPayload() })
  })

  it('loads agents and keeps only valid saved preferences', async () => {
    seedStored({
      agentConfigurations: {
        orchestrator: { model: 'beta' },
        web_research: { model: 'gone-model' },
        ghost_agent: { model: 'alpha' },
      },
    })
    const store = useAgentPreferencesStore()

    await store.load()

    expect(store.agents?.map(({ name }) => name)).toEqual(['orchestrator', 'web_research'])
    expect(store.preferences).toEqual({ orchestrator: 'beta' })
    expect(store.discarded).toEqual(['web_research', 'ghost_agent'])
    // §5.4: outdated preferences leave storage on load
    expect(JSON.parse(window.localStorage.getItem(STORAGE_KEY) ?? '{}')).toEqual({
      agentConfigurations: { orchestrator: { model: 'beta' } },
    })
  })

  it('saves a selection immediately and keeps agents independent', async () => {
    const store = useAgentPreferencesStore()
    await store.load()

    store.setModel('orchestrator', 'beta')
    store.setModel('web_research', 'alpha')

    expect(store.preferences).toEqual({ orchestrator: 'beta', web_research: 'alpha' })
    expect(store.effectiveAgentModels).toEqual({ orchestrator: 'beta', web_research: 'alpha' })
    expect(JSON.parse(window.localStorage.getItem(STORAGE_KEY) ?? '{}')).toEqual({
      agentConfigurations: { orchestrator: { model: 'beta' }, web_research: { model: 'alpha' } },
    })

    store.setModel('orchestrator', null)
    expect(store.preferences).toEqual({ web_research: 'alpha' })
    expect(store.effectiveAgentModels).toEqual({ web_research: 'alpha' })
  })

  it('ignores selections for agents the backend does not configure', async () => {
    const store = useAgentPreferencesStore()
    await store.load()

    store.setModel('wizard', 'beta')

    expect(store.preferences).toEqual({})
    expect(window.localStorage.getItem(STORAGE_KEY)).toBeNull()
  })

  it('excludes a preference that left the provider model list', async () => {
    const store = useAgentPreferencesStore()
    await store.load()
    store.setModel('web_research', 'alpha')

    fetchMock.mockResolvedValue({
      ok: true,
      json: async () => agentsPayload([{ name: 'web_research', models: ['only'] }]),
    })
    await store.load()

    expect(store.preferences).toEqual({})
    expect(store.effectiveAgentModels).toEqual({})
    expect(store.discarded).toEqual(['web_research'])
  })

  it('stays usable with invalid stored data and survives reloads of it', async () => {
    window.localStorage.setItem(STORAGE_KEY, 'not json {')
    const store = useAgentPreferencesStore()

    await store.load()

    expect(store.storageAvailable).toBe(true)
    expect(store.preferences).toEqual({})
    store.setModel('orchestrator', 'alpha')
    expect(
      JSON.parse(window.localStorage.getItem(STORAGE_KEY) ?? '{}').agentConfigurations,
    ).toEqual({
      orchestrator: { model: 'alpha' },
    })
  })

  it('marks storage unavailable when localStorage access throws but still loads', async () => {
    vi.stubGlobal('localStorage', {
      getItem: () => {
        throw new Error('blocked')
      },
      setItem: () => {
        throw new Error('blocked')
      },
    })
    const store = useAgentPreferencesStore()

    await store.load()

    expect(store.storageAvailable).toBe(false)
    expect(store.agents).toHaveLength(2)
    store.setModel('orchestrator', 'beta')
    expect(store.preferences).toEqual({ orchestrator: 'beta' })
    vi.stubGlobal('localStorage', window.localStorage)
  })

  it('surfaces a backend failure and stays retryable', async () => {
    fetchMock.mockRejectedValueOnce(new Error('offline'))
    const store = useAgentPreferencesStore()

    await store.load()

    expect(store.agents).toBeNull()
    expect(store.loadError).toContain('could not be retrieved')

    await store.load()
    expect(store.agents).toHaveLength(2)
    expect(store.loadError).toBe('')
  })

  it('deduplicates concurrent loads into one request', async () => {
    const store = useAgentPreferencesStore()

    await Promise.all([store.load(), store.load()])

    expect(fetchMock).toHaveBeenCalledTimes(1)
  })
})
