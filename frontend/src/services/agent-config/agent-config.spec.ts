import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fetchAgentConfigurations } from './agent-config'

const fetchMock = vi.fn<() => Promise<{ ok: boolean; json: () => Promise<unknown> }>>()

describe('fetchAgentConfigurations', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.stubGlobal('fetch', fetchMock)
  })

  it('maps agent entries and their model lists', async () => {
    fetchMock.mockResolvedValue({
      ok: true,
      json: async () => ({
        agents: [
          {
            name: 'orchestrator',
            provider: 'https://api.example/v1',
            default_model: 'gpt-4o-mini',
            models: [
              { id: 'gpt-4o-mini', context_size: 128000, input_modalities: ['text'] },
              { id: 'gpt-4o', context_size: '128000' },
            ],
          },
          {
            name: 'web_search',
            provider: 'https://api.example/v1',
            default_model: 'gpt-4o-mini',
            models: [],
          },
        ],
      }),
    })

    expect(await fetchAgentConfigurations('')).toEqual([
      {
        name: 'orchestrator',
        provider: 'https://api.example/v1',
        defaultModel: 'gpt-4o-mini',
        models: [
          { id: 'gpt-4o-mini', contextSize: 128000, inputModalities: ['text'] },
          { id: 'gpt-4o', contextSize: null, inputModalities: [] },
        ],
      },
      {
        name: 'web_search',
        provider: 'https://api.example/v1',
        defaultModel: 'gpt-4o-mini',
        models: [],
      },
    ])
    expect(fetchMock).toHaveBeenCalledWith('/api/agents')
  })

  it.each([
    ['missing agents', {}],
    ['null agents', { agents: null }],
    ['non-array agents', { agents: 'nope' }],
  ])('answers an empty list for %s', async (_case, payload) => {
    fetchMock.mockResolvedValue({ ok: true, json: async () => payload })
    expect(await fetchAgentConfigurations('')).toEqual([])
  })

  it('drops agent entries missing required identity fields', async () => {
    fetchMock.mockResolvedValue({
      ok: true,
      json: async () => ({
        agents: [
          { name: 'orchestrator', provider: 'https://api.example/v1' },
          { name: '', provider: 'https://api.example/v1', default_model: 'm' },
          { name: 'web_search', default_model: 'm' },
          { name: 'custom_tools', provider: 'p', default_model: 'm' },
          null,
        ],
      }),
    })

    expect((await fetchAgentConfigurations('')).map(({ name }) => name)).toEqual(['custom_tools'])
  })

  it('rejects on a non-OK response', async () => {
    fetchMock.mockResolvedValue({ ok: false, json: async () => ({}) })
    await expect(fetchAgentConfigurations('')).rejects.toThrow('Agent configuration unavailable')
  })
})
