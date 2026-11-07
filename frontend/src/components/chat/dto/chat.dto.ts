/** Untrusted entry returned by the model catalog endpoint. */
export type ModelInfoDTO = {
  id?: unknown
  context_size?: unknown
}

/** Untrusted payload returned by the model catalog endpoint. */
export type ModelsInfoDTO = {
  models?: unknown
}

export type SessionMetrics = {
  input_tokens: number
  output_tokens: number
  cache_read_tokens: number
  total_tokens: number
}
