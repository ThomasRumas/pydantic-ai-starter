import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fetchModelCatalog } from './model-catalog'

const fetchMock = vi.fn<() => Promise<{ ok: boolean; json: () => Promise<unknown> }>>()

describe('fetchModelCatalog', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.stubGlobal('fetch', fetchMock)
  })

  it('parses entries and keeps only positive numeric context sizes', async () => {
    fetchMock.mockResolvedValue({
      ok: true,
      json: async () => ({
        models: [
          { id: 'a', context_size: 8192 },
          { id: 'b', context_size: null },
          { id: 'c', context_size: 0 },
          { id: 'd', context_size: -5 },
          { id: 'e', context_size: '8192' },
          { id: 42 },
          { id: '' },
          null,
          'nope',
        ],
        active_model: 'a',
      }),
    })

    const catalog = await fetchModelCatalog('')

    expect(fetchMock).toHaveBeenCalledWith('/api/models-info')
    expect(catalog).toEqual({
      models: [
        { id: 'a', contextSize: 8192 },
        { id: 'b', contextSize: null },
        { id: 'c', contextSize: null },
        { id: 'd', contextSize: null },
        { id: 'e', contextSize: null },
      ],
      activeModel: 'a',
    })
  })

  it.each([
    ['missing', {}],
    ['null', { active_model: null }],
    ['empty', { active_model: '' }],
    ['non-string', { active_model: 42 }],
  ])('treats a %s active_model as null', async (_case, payload) => {
    fetchMock.mockResolvedValue({ ok: true, json: async () => ({ models: [], ...payload }) })

    expect((await fetchModelCatalog('')).activeModel).toBeNull()
  })

  it.each([
    ['missing models', {}],
    ['null models', { models: null }],
    ['non-array models', { models: 'nope' }],
  ])('answers an empty catalog for %s', async (_case, payload) => {
    fetchMock.mockResolvedValue({ ok: true, json: async () => payload })

    expect((await fetchModelCatalog('')).models).toEqual([])
  })

  it('rejects on a non-OK response', async () => {
    fetchMock.mockResolvedValue({ ok: false, json: async () => ({}) })
    await expect(fetchModelCatalog('')).rejects.toThrow('Model metadata unavailable')
  })

  it('rejects when the network or JSON parsing fails', async () => {
    fetchMock.mockRejectedValueOnce(new Error('offline'))
    await expect(fetchModelCatalog('')).rejects.toThrow('offline')
    fetchMock.mockResolvedValue({ ok: true, json: () => Promise.reject(new SyntaxError('json')) })
    await expect(fetchModelCatalog('')).rejects.toThrow(SyntaxError)
  })
})
