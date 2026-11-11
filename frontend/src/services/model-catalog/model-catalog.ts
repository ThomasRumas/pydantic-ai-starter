/** Model catalog fetch and untrusted-payload parsing shared by the header and the composer. */

/** Untrusted entry returned by the model catalog endpoint. */
export type ModelInfoDTO = {
  id?: unknown
  context_size?: unknown
}

/** Untrusted payload returned by the model catalog endpoint. */
export type ModelsInfoDTO = {
  models?: unknown
  active_model?: unknown
}

export type ModelCatalogEntry = { id: string; contextSize: number | null }

export type ModelCatalog = { models: ModelCatalogEntry[]; activeModel: string | null }

function toEntry(value: unknown): ModelCatalogEntry | null {
  if (typeof value !== 'object' || value === null) return null
  const { id, context_size } = value as ModelInfoDTO
  if (typeof id !== 'string' || !id) return null
  return {
    id,
    contextSize: typeof context_size === 'number' && context_size > 0 ? context_size : null,
  }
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
  }
}
