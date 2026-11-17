/** Model catalog fetch and untrusted-payload parsing shared by the header and the composer. */

/** Untrusted entry returned by the model catalog endpoint. */
export type ModelInfoDTO = {
  id?: unknown
  context_size?: unknown
  input_modalities?: unknown
}

/** Untrusted payload returned by the model catalog endpoint. */
export type ModelsInfoDTO = {
  models?: unknown
  active_model?: unknown
  max_upload_bytes?: unknown
}

export type ModelCatalogEntry = {
  id: string
  contextSize: number | null
  inputModalities: string[]
}

export type ModelCatalog = {
  models: ModelCatalogEntry[]
  activeModel: string | null
  maxUploadBytes: number | null
}

/** Media kinds an upload control may accept; provider modality strings are unvalidated pass-through. */
export type MediaKind = 'image' | 'audio' | 'video'

const MEDIA_MODALITIES: readonly MediaKind[] = ['image', 'audio', 'video']

/** Parse one untrusted model entry; shared by every catalog-shaped payload. */
export function toEntry(value: unknown): ModelCatalogEntry | null {
  if (typeof value !== 'object' || value === null) return null
  const { id, context_size, input_modalities } = value as ModelInfoDTO
  if (typeof id !== 'string' || !id) return null
  return {
    id,
    contextSize: typeof context_size === 'number' && context_size > 0 ? context_size : null,
    inputModalities: Array.isArray(input_modalities)
      ? input_modalities.filter((modality): modality is string => typeof modality === 'string')
      : [],
  }
}

/** The uploadable media kinds a model advertises; unknown or garbage modalities match nothing. */
export function uploadableMediaKinds(modalities: readonly string[]): MediaKind[] {
  return MEDIA_MODALITIES.filter((kind) => modalities.includes(kind))
}

export async function fetchModelCatalog(apiOrigin: string): Promise<ModelCatalog> {
  const response = await fetch(`${apiOrigin}/api/models-info`)
  if (!response.ok) throw new Error('Model metadata unavailable')
  const payload = (await response.json()) as ModelsInfoDTO
  return {
    models: (Array.isArray(payload.models) ? payload.models : [])
      .map(toEntry)
      .filter((entry): entry is ModelCatalogEntry => entry !== null),
    activeModel:
      typeof payload.active_model === 'string' && payload.active_model
        ? payload.active_model
        : null,
    maxUploadBytes:
      typeof payload.max_upload_bytes === 'number' &&
      Number.isSafeInteger(payload.max_upload_bytes) &&
      payload.max_upload_bytes > 0
        ? payload.max_upload_bytes
        : null,
  }
}
