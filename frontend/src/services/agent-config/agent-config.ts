/** Agent configuration fetch and untrusted-payload parsing for the administration surface. */

import { toEntry, type ModelCatalogEntry } from '../model-catalog/model-catalog'

/** Untrusted agent entry returned by the agents endpoint. */
export type AgentInfoDTO = {
  name?: unknown
  provider?: unknown
  default_model?: unknown
  models?: unknown
}

/** Untrusted payload returned by the agents endpoint. */
export type AgentsInfoDTO = {
  agents?: unknown
}

export type AgentConfigurationEntry = {
  name: string
  provider: string
  defaultModel: string
  models: ModelCatalogEntry[]
}

function toAgent(value: unknown): AgentConfigurationEntry | null {
  if (typeof value !== 'object' || value === null) return null
  const { name, provider, default_model, models } = value as AgentInfoDTO
  if (typeof name !== 'string' || !name) return null
  if (typeof provider !== 'string' || !provider) return null
  if (typeof default_model !== 'string' || !default_model) return null
  return {
    name,
    provider,
    defaultModel: default_model,
    models: (Array.isArray(models) ? models : [])
      .map(toEntry)
      .filter((entry): entry is ModelCatalogEntry => entry !== null),
  }
}

export async function fetchAgentConfigurations(
  apiOrigin: string,
): Promise<AgentConfigurationEntry[]> {
  const response = await fetch(`${apiOrigin}/api/agents`)
  if (!response.ok) throw new Error('Agent configuration unavailable')
  const payload = (await response.json()) as AgentsInfoDTO
  return (Array.isArray(payload.agents) ? payload.agents : [])
    .map(toAgent)
    .filter((entry): entry is AgentConfigurationEntry => entry !== null)
}
