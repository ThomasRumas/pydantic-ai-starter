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
