import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { enableAutoUnmount, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { nextTick } from 'vue'
import AdministrationView from './AdministrationView.vue'
import { useAgentPreferencesStore } from '../../stores/agent-preferences/agent-preferences'

enableAutoUnmount(afterEach)

const fetchMock = vi.fn<() => Promise<{ ok: boolean; json: () => Promise<unknown> }>>()

function agentsPayload(searchModels: Array<{ id: string }> = [{ id: 'gamma' }]) {
  return {
    agents: [
      {
        name: 'orchestrator',
        provider: 'https://api.example/v1',
        default_model: 'alpha',
        models: [{ id: 'alpha' }, { id: 'beta' }],
      },
      {
        name: 'web_research',
        provider: 'https://search.example/v1',
        default_model: 'gamma',
        models: searchModels,
      },
    ],
  }
}

async function mountLoaded() {
  await useAgentPreferencesStore().load() // App.vue prefetches; the view itself stays passive
  return mount(AdministrationView)
}

describe('AdministrationView', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.unstubAllGlobals()
    window.localStorage.clear()
    vi.clearAllMocks()
    vi.stubGlobal('fetch', fetchMock)
    fetchMock.mockResolvedValue({ ok: true, json: async () => agentsPayload() })
  })

  it('shows a loading state until the configuration arrives', () => {
    const wrapper = mount(AdministrationView)
    expect(wrapper.text()).toContain('Loading agent configuration')
    expect(wrapper.find('[data-agent]').exists()).toBe(false)
  })

  it('renders one card per agent with read-only provider info and its models', async () => {
    const wrapper = await mountLoaded()

    const cards = wrapper.findAll('[data-agent]')
    expect(cards).toHaveLength(2)
    expect(cards[0]?.attributes('data-agent')).toBe('orchestrator')
    expect(cards[0]?.text()).toContain('https://api.example/v1')

    const select = wrapper.get('#admin-model-orchestrator')
    const options = select.findAll('option')
    expect(options[0]?.text()).toContain('Backend default (alpha)')
    expect(options.map((option) => option.attributes('value'))).toEqual(['', 'alpha', 'beta'])
    // providers are read-only: nothing on the page edits them
    expect(cards[0]?.find('input').exists()).toBe(false)
  })

  it('saves a selection immediately and shows the confirmation', async () => {
    const wrapper = await mountLoaded()

    await wrapper.get('#admin-model-orchestrator').setValue('beta')

    expect(useAgentPreferencesStore().preferences).toEqual({ orchestrator: 'beta' })
    expect(wrapper.text()).toContain('Saved locally for this browser')
    expect(wrapper.get('#admin-model-orchestrator').element).toHaveProperty('value', 'beta')
  })

  it('resets to the backend default when the empty option is chosen', async () => {
    const store = useAgentPreferencesStore()
    await store.load()
    store.setModel('orchestrator', 'beta')

    const wrapper = await mountLoaded()
    await wrapper.get('#admin-model-orchestrator').setValue('')

    expect(store.preferences).toEqual({})
    expect(wrapper.text()).not.toContain('Saved locally for this browser')
  })

  it('disables the select and alerts when the provider has no models', async () => {
    fetchMock.mockResolvedValue({ ok: true, json: async () => agentsPayload([]) })
    const wrapper = await mountLoaded()

    const select = wrapper.get('#admin-model-web_research')
    expect(select.attributes('disabled')).toBeDefined()
    expect(select.text()).toContain('Backend default (gamma)')
    const card = wrapper.get('[data-agent="web_research"]')
    expect(card.find('[role="alert"]').text()).toContain('No models are available')
  })

  it('flags a discarded preference and keeps the other cards usable', async () => {
    window.localStorage.setItem(
      'agent-configurations-v1',
      JSON.stringify({ agentConfigurations: { orchestrator: { model: 'removed-model' } } }),
    )
    const wrapper = await mountLoaded()

    const card = wrapper.get('[data-agent="orchestrator"]')
    expect(card.text()).toContain('no longer available from this provider')
    expect(wrapper.get('#admin-model-orchestrator').element).toHaveProperty('value', '')
    // the other agent is untouched
    expect(wrapper.find('[data-agent="web_research"] [role="status"]').exists()).toBe(false)
  })

  it('warns when browser storage is unavailable', async () => {
    vi.stubGlobal('localStorage', {
      getItem: () => null,
      setItem: () => {
        throw new Error('blocked')
      },
    })
    const wrapper = await mountLoaded()

    useAgentPreferencesStore().setModel('orchestrator', 'beta')
    await nextTick()

    expect(wrapper.text()).toContain('Browser storage is unavailable')
  })

  it('surfaces the load error when the backend is unreachable', async () => {
    fetchMock.mockRejectedValue(new Error('offline'))
    const wrapper = await mountLoaded()

    expect(wrapper.get('[role="alert"]').text()).toContain('could not be retrieved')
    expect(wrapper.find('[data-agent]').exists()).toBe(false)
  })
})
