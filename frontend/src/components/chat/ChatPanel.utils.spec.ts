import { describe, expect, it } from 'vitest'
import * as fc from 'fast-check'
import type { UIMessage } from 'ai'
import {
  applyDelegatedSpecialistEvent,
  chatErrorMessage,
  closeDelegatedSpecialists,
  completedExchange,
  formatToolOutput,
  parseDelegatedSpecialistEvent,
  parseSessionMetrics,
  shouldStayPinned,
  specialistLabel,
  textParts,
  toolLabel,
  toolTitle,
  type ToolPart,
} from './ChatPanel.utils'

const message = (id: string, role: UIMessage['role'], parts: UIMessage['parts']): UIMessage => ({
  id,
  role,
  parts,
})

describe('ChatPanel utilities', () => {
  it('knows the travel specialist and labels every specialist', () => {
    expect(
      parseDelegatedSpecialistEvent({
        specialist: 'travel',
        invocation_id: 'one',
        event: 'start',
        model: 'trip-model',
        context_size: 8192,
      })?.specialist,
    ).toBe('travel')
    expect(
      (['web_research', 'shopping', 'travel'] as const).map((name) => specialistLabel(name)),
    ).toEqual(['Web research', 'Shopping', 'Travel'])
  })

  it('validates delegated specialist data and ignores malformed payloads', () => {
    expect(
      parseDelegatedSpecialistEvent({
        specialist: 'web_research',
        invocation_id: 'one',
        event: 'start',
        model: 'web-model',
        context_size: 8192,
      }),
    ).toEqual({
      specialist: 'web_research',
      invocation_id: 'one',
      event: 'start',
      model: 'web-model',
      context_size: 8192,
    })
    expect(
      parseDelegatedSpecialistEvent({
        specialist: 'unknown',
        invocation_id: 'one',
        event: 'start',
        model: 'model',
        context_size: 1,
      }),
    ).toBeNull()
    expect(
      parseDelegatedSpecialistEvent({
        specialist: 'web_research',
        invocation_id: 'one',
        event: 'start',
        model: 'model',
        context_size: 1,
        extra: true,
      }),
    ).toBeNull()
  })

  it('keeps repeated specialist invocations independent in arrival order', () => {
    let panels = applyDelegatedSpecialistEvent(
      {},
      {
        specialist: 'web_research',
        invocation_id: 'first',
        event: 'start',
        model: 'web-model',
        context_size: 8192,
      },
    )
    panels = applyDelegatedSpecialistEvent(panels, {
      specialist: 'web_research',
      invocation_id: 'first',
      event: 'text',
      text: 'first ',
    })
    panels = applyDelegatedSpecialistEvent(panels, {
      specialist: 'web_research',
      invocation_id: 'second',
      event: 'start',
      model: 'web-model',
      context_size: 8192,
    })
    panels = applyDelegatedSpecialistEvent(panels, {
      specialist: 'web_research',
      invocation_id: 'first',
      event: 'tool',
      tool_name: 'search',
      tool_call_id: 'call-1',
      tool_state: 'output-available',
    })
    panels = applyDelegatedSpecialistEvent(panels, {
      specialist: 'web_research',
      invocation_id: 'first',
      event: 'complete',
      input_tokens: 4,
      output_tokens: 3,
      cache_read_tokens: 2,
      total_tokens: 7,
    })

    expect(Object.keys(panels)).toEqual(['first', 'second'])
    expect(panels.first).toMatchObject({
      status: 'complete',
      text: 'first ',
      model: 'web-model',
      context_size: 8192,
      input_tokens: 4,
      output_tokens: 3,
      cache_read_tokens: 2,
      total_tokens: 7,
    })
    expect(panels.first?.activities).toHaveLength(1)
    expect(panels.second?.status).toBe('active')

    const closed = closeDelegatedSpecialists(panels)
    expect(closed.first?.status).toBe('complete')
    expect(closed.second).toMatchObject({
      status: 'cancelled',
      input_tokens: null,
      total_tokens: null,
    })
  })

  it.each([
    { specialist: 'web_research', invocation_id: '', event: 'text', text: 'x' },
    { specialist: 'web_research', invocation_id: 'one', event: 'text' },
    {
      specialist: 'web_research',
      invocation_id: 'one',
      event: 'start',
      model: 'model',
      context_size: 0,
    },
    {
      specialist: 'web_research',
      invocation_id: 'one',
      event: 'complete',
      input_tokens: -1,
      output_tokens: 2,
      cache_read_tokens: 0,
      total_tokens: 1,
    },
    {
      specialist: 'web_research',
      invocation_id: 'one',
      event: 'complete',
      input_tokens: 1,
      output_tokens: 2,
      cache_read_tokens: 0,
      total_tokens: 4,
    },
    {
      specialist: 'web_research',
      invocation_id: 'one',
      event: 'complete',
      input_tokens: Number.NaN,
      output_tokens: 2,
      cache_read_tokens: 0,
      total_tokens: 2,
    },
  ])('rejects malformed specialist metadata and usage %#', (payload) => {
    expect(parseDelegatedSpecialistEvent(payload)).toBeNull()
  })

  it('accepts only complete finite session metrics', () => {
    expect(
      parseSessionMetrics({
        input_tokens: 4,
        output_tokens: 3,
        cache_read_tokens: 2,
        total_tokens: 7,
      }),
    ).toEqual({ input_tokens: 4, output_tokens: 3, cache_read_tokens: 2, total_tokens: 7 })
    expect(parseSessionMetrics(null)).toBeNull()
    expect(parseSessionMetrics(undefined)).toBeNull()
    expect(parseSessionMetrics({ input_tokens: 4, output_tokens: 3 })).toBeNull()
    expect(
      parseSessionMetrics({
        input_tokens: Number.NaN,
        output_tokens: 3,
        cache_read_tokens: 2,
        total_tokens: 7,
      }),
    ).toBeNull()
    expect(
      parseSessionMetrics({
        input_tokens: 4,
        output_tokens: 3,
        cache_read_tokens: Infinity,
        total_tokens: 7,
      }),
    ).toBeNull()
  })

  it('filters non-empty text parts', () => {
    const value = message('u', 'user', [
      { type: 'text', text: ' answer ' },
      { type: 'text', text: '  ' },
      { type: 'reasoning', text: 'hidden' },
    ])
    expect(textParts(value)).toEqual([{ type: 'text', text: ' answer ' }])
    expect(textParts(undefined)).toEqual([])
  })

  it('collapses a server ProblemDetails chat error to its human detail line', () => {
    const problem = JSON.stringify({
      type: 'file_too_large',
      title: 'File too large',
      status: 413,
      detail: 'big.mp3 exceeds the 5242880-byte upload limit',
    })
    expect(chatErrorMessage(new Error(problem))).toBe(
      'big.mp3 exceeds the 5242880-byte upload limit',
    )
  })

  it('keeps non-ProblemDetails chat error messages and the empty-message fallback', () => {
    expect(chatErrorMessage(new Error('Failed to fetch the chat response.'))).toBe(
      'Failed to fetch the chat response.',
    )
    expect(chatErrorMessage(new Error('{"detail": 42}'))).toBe('{"detail": 42}')
    expect(chatErrorMessage(new Error(''))).toBe('Something went wrong. Try again.')
    expect(chatErrorMessage(undefined)).toBe('Something went wrong. Try again.')
  })

  it('returns the latest matching completed exchange', () => {
    const messages = [
      message('old', 'user', [{ type: 'text', text: 'prompt' }]),
      message('old-a', 'assistant', [{ type: 'text', text: 'old answer' }]),
      message('new', 'user', [{ type: 'text', text: 'prompt' }]),
      message('new-a', 'assistant', [{ type: 'text', text: 'new answer' }]),
    ]
    expect(completedExchange(messages, 'prompt')?.map(({ id }) => id)).toEqual(['new', 'new-a'])
  })

  it('keeps the finished results of the orchestrator tools with the answer', () => {
    const shopping = {
      type: 'tool-shopping' as const,
      toolCallId: 'c1',
      state: 'output-available' as const,
      input: { product: 'mouse' },
      output: { kind: 'shopping' },
    }
    const pending = { ...shopping, toolCallId: 'c2', state: 'input-available' as const }
    const messages = [
      message('u', 'user', [{ type: 'text', text: 'prompt' }]),
      message('a', 'assistant', [
        pending as never,
        shopping as never,
        { type: 'text', text: 'answer' },
      ]),
    ]
    expect(completedExchange(messages, 'prompt')?.[1]?.parts).toEqual([
      shopping,
      { type: 'text', text: 'answer' },
    ])
    const toolOnly = [messages[0]!, message('a', 'assistant', [shopping as never])]
    expect(completedExchange(toolOnly, 'prompt')?.[1]?.parts).toEqual([shopping])
  })

  it('returns a text-only completed exchange and rejects incomplete exchanges', () => {
    const messages = [
      message('u', 'user', [
        { type: 'text', text: 'prompt' },
        { type: 'reasoning', text: 'x' },
      ]),
      message('a', 'assistant', [
        {
          type: 'tool-x',
          toolCallId: 'x',
          state: 'output-available',
          input: {},
          output: {},
        },
        { type: 'text', text: 'answer' },
      ]),
    ]
    expect(completedExchange(messages, 'prompt')).toEqual([
      message('u', 'user', [{ type: 'text', text: 'prompt' }]),
      message('a', 'assistant', [{ type: 'text', text: 'answer' }]),
    ])
    expect(completedExchange([messages[0]!], 'prompt')).toBeNull()
    expect(completedExchange(messages, 'other')).toBeNull()
    expect(
      completedExchange(
        [
          message('u', 'user', [{ type: 'text', text: 'prompt' }]),
          message('a', 'assistant', [{ type: 'reasoning', text: 'hidden' }]),
        ],
        'prompt',
      ),
    ).toBeNull()
  })

  it('keeps user file parts in the completed exchange so attachments persist', () => {
    const filePart = {
      type: 'file' as const,
      url: 'data:audio/mpeg;base64,QUJD',
      mediaType: 'audio/mpeg',
      filename: 'a.mp3',
    }
    const messages = [
      message('u', 'user', [
        { type: 'text', text: 'look' },
        filePart,
        { type: 'reasoning', text: 'hidden' },
      ]),
      message('a', 'assistant', [{ type: 'text', text: 'seen' }]),
    ]
    expect(completedExchange(messages, 'look')?.[0]?.parts).toEqual([
      { type: 'text', text: 'look' },
      filePart,
    ])
  })

  it('pins the stream follow for any scroll geometry within range (hypothesis via fast-check)', () => {
    fc.assert(
      fc.property(
        fc.integer({ min: 0, max: 10000 }), // scrollHeight
        fc.integer({ min: 1, max: 2000 }), // clientHeight
        fc.integer({ min: 0, max: 500 }), // threshold
        fc.nat(), // scroll position seed
        (scrollHeight, clientHeight, threshold, seed) => {
          const maxScroll = Math.max(0, scrollHeight - clientHeight)
          const scrollTop = seed % (maxScroll + 1)
          const distance = scrollHeight - scrollTop - clientHeight
          expect(shouldStayPinned({ scrollTop, scrollHeight, clientHeight }, threshold)).toBe(
            distance <= threshold,
          )
          // being at the bottom is always pinned
          expect(
            shouldStayPinned({ scrollTop: maxScroll, scrollHeight, clientHeight }, threshold),
          ).toBe(true)
        },
      ),
    )
  })

  it('pins exactly at the threshold boundary and releases one pixel past it', () => {
    expect(shouldStayPinned({ scrollTop: 920, scrollHeight: 1000, clientHeight: 0 }, 80)).toBe(true)
    expect(shouldStayPinned({ scrollTop: 919, scrollHeight: 1000, clientHeight: 0 }, 80)).toBe(
      false,
    )
  })

  it('formats tool labels for known, unknown, and failed states', () => {
    expect(toolLabel({ type: 'tool-search', state: 'output-available' })).toBe(
      'search: result available',
    )
    expect(toolLabel({ type: 'tool-search', state: 'output-error', errorText: 'no' })).toBe(
      'search: failed — no',
    )
    expect(toolLabel({ type: 'custom-tool' })).toBe('custom-tool: tool activity')
  })

  it('titles trace rows per state with the label name (hypothesis via fast-check)', () => {
    const prefixes: Record<string, string> = {
      'partial-streaming': 'Running',
      'input-streaming': 'Running',
      'input-available': 'Running',
      'approval-responded': 'Running',
      'output-available': 'Ran',
      'output-error': 'Failed to run',
      'output-denied': 'Denied',
    }
    fc.assert(
      fc.property(
        fc.constantFrom(...Object.keys(prefixes)),
        fc.string({ maxLength: 40 }),
        fc.option(fc.string({ minLength: 1, maxLength: 40 }), { nil: undefined }),
        (state, nameTail, toolName) => {
          const part = { type: `tool-${nameTail}`, state, toolName } as ToolPart
          const name = toolName ?? nameTail
          expect(toolTitle(part)).toBe(`${prefixes[state]} ${name}`)
        },
      ),
    )
    expect(toolTitle({ type: 'custom-tool' })).toBe('Tool activity custom-tool')
    expect(toolTitle({ type: 'tool-x', state: 'approval-requested' })).toBe('Tool activity x')
  })

  it('formats tool output for code blocks (hypothesis via fast-check)', () => {
    fc.assert(
      fc.property(fc.string(), (value) => {
        expect(formatToolOutput(value)).toBe(value)
      }),
    )
    fc.assert(
      fc.property(
        fc.dictionary(fc.string({ maxLength: 20 }), fc.oneof(fc.string(), fc.integer(), fc.boolean())),
        (value) => {
          expect(JSON.parse(formatToolOutput(value))).toEqual(value)
        },
      ),
    )
    expect(formatToolOutput(undefined)).toBe('')
    expect(formatToolOutput(null)).toBe('')
    expect(formatToolOutput({ hits: 2 })).toBe('{\n  "hits": 2\n}')
  })
})
