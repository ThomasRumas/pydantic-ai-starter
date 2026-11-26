type MessagePart = { type: string }
type MessageWithParts = { parts: readonly MessagePart[] }

const CLIENT_ONLY_REASONING_FIELDS = ['id', 'providerMetadata', 'state'] as const

/** Return SDK-6 history stripped of fields Pydantic AI does not accept. */
export function cleanOutgoingChatHistory<T extends MessageWithParts>(messages: readonly T[]): T[] {
  return messages.map(
    (message) =>
      ({
        ...message,
        parts: message.parts.map(cleanOutgoingPart),
      }) as T,
  )
}

function cleanOutgoingPart<T extends MessagePart>(part: T): T {
  if (part.type !== 'reasoning') return part

  const cleaned = { ...part } as T & Record<string, unknown>
  for (const field of CLIENT_ONLY_REASONING_FIELDS) delete cleaned[field]
  return cleaned as T
}

/** Tool parts the orchestrator's tools produce; their parts are rendered by dedicated components. */
export const ASK_USER_TOOL = 'tool-ask_user_questions'
export const SHOPPING_TOOL = 'tool-shopping'
export const WEB_RESEARCH_TOOL = 'tool-web_research'
export const TRAVEL_TOOL = 'tool-travel'

const CONTEXT_TOOL_PARTS: ReadonlySet<string> = new Set([
  ASK_USER_TOOL,
  SHOPPING_TOOL,
  WEB_RESEARCH_TOOL,
  TRAVEL_TOOL,
])

/**
 * A finished tool call worth keeping with the session: the model needs it to resolve "the second
 * one", to reuse a product link, or to know what it already asked. Anything else is noise.
 */
export function isContextToolPart(part: { type: string; state?: unknown }): boolean {
  return CONTEXT_TOOL_PARTS.has(part.type) && part.state === 'output-available'
}
