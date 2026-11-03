/** Untrusted payload returned by the model metadata endpoint. */
export type ModelInfoDTO = {
  name?: unknown
  context_size?: unknown
}

export type SessionMetrics = {
  input_tokens: number
  output_tokens: number
  cache_read_tokens: number
  total_tokens: number
}
