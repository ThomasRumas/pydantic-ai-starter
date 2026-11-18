import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fetchModelCatalog, uploadableMediaKinds } from './model-catalog'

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
        max_upload_bytes: 5242880,
      }),
    })

    const catalog = await fetchModelCatalog('')

    expect(fetchMock).toHaveBeenCalledWith('/api/models-info')
    expect(catalog).toEqual({
      models: [
        { id: 'a', contextSize: 8192, inputModalities: [] },
        { id: 'b', contextSize: null, inputModalities: [] },
        { id: 'c', contextSize: null, inputModalities: [] },
        { id: 'd', contextSize: null, inputModalities: [] },
        { id: 'e', contextSize: null, inputModalities: [] },
      ],
      activeModel: 'a',
      maxUploadBytes: 5242880,
    })
  })

  it('keeps string input modalities and drops garbage entries', async () => {
    fetchMock.mockResolvedValue({
      ok: true,
      json: async () => ({
        models: [
          { id: 'audio', input_modalities: ['text', 'audio'] },
          { id: 'mixed', input_modalities: ['image', 42, null, '🤷'] },
          { id: 'broken', input_modalities: 'audio' },
          { id: 'absent' },
        ],
      }),
    })

    expect((await fetchModelCatalog('')).models).toEqual([
      { id: 'audio', contextSize: null, inputModalities: ['text', 'audio'] },
      { id: 'mixed', contextSize: null, inputModalities: ['image', '🤷'] },
      { id: 'broken', contextSize: null, inputModalities: [] },
      { id: 'absent', contextSize: null, inputModalities: [] },
    ])
  })

  it.each([
    ['missing', {}],
    ['null', { max_upload_bytes: null }],
    ['zero', { max_upload_bytes: 0 }],
    ['negative', { max_upload_bytes: -1 }],
    ['fractional', { max_upload_bytes: 1.5 }],
    ['non-numeric', { max_upload_bytes: '5242880' }],
  ])('treats a %s max_upload_bytes as null', async (_case, payload) => {
    fetchMock.mockResolvedValue({ ok: true, json: async () => ({ models: [], ...payload }) })

    expect((await fetchModelCatalog('')).maxUploadBytes).toBeNull()
  })

  describe('uploadableMediaKinds', () => {
    it.each([
      [['text'], []],
      [[], []],
      [['text', 'audio'], ['audio']],
      [
        ['image', 'video'],
        ['image', 'video'],
      ],
      [
        ['text', 'image', 'audio', 'video'],
        ['image', 'audio', 'video'],
      ],
      [['IMAGE', 'Audio', '🤷', 'video-only'], []],
    ])('maps %j to %j', (modalities, expected) => {
      expect(uploadableMediaKinds(modalities)).toEqual(expected)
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
