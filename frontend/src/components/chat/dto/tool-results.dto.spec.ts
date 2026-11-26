import { describe, expect, it } from 'vitest'
import fc from 'fast-check'
import {
  formatAnswers,
  parseAskUser,
  parseShopping,
  parseTravel,
  parseWebResearch,
  selectedAnswers,
  type AskUserForm,
} from './tool-results.dto'

const offer = {
  rank: 1,
  name: 'Mouse',
  merchant: 'Shop',
  price: 26.99,
  currency: 'EUR',
  availability: 'in_stock',
  url: 'https://shop/p/1',
  image: 'https://shop/i.png',
  badge: 'best_value',
  highlights: ['Silent clicks'],
  rating: { value: 4.6, best: 5, count: 51 },
}
const shopping = {
  kind: 'shopping',
  query: 'souris',
  budget: 50,
  recommendations: [offer],
  cheapest_over_budget: null,
  issues: [],
}

describe('tool result parsing', () => {
  it('accepts the shapes the backend sends', () => {
    expect(parseShopping(shopping)?.recommendations[0]?.name).toBe('Mouse')
    expect(
      parseWebResearch({
        kind: 'web_research',
        status: 'ok',
        answer: 'a [1]',
        sources: [{ number: 1, title: 't', url: 'https://a' }],
        detail: null,
      })?.sources,
    ).toHaveLength(1)
    expect(
      parseAskUser({
        kind: 'ask_user_questions',
        title: 'T',
        questions: [{ question: 'Hand?', options: ['L', 'R'] }],
      }),
    ).not.toBeNull()
  })

  it('rejects unsafe links and malformed payloads instead of rendering them', () => {
    expect(
      parseShopping({
        ...shopping,
        recommendations: [{ ...offer, url: 'javascript:alert(1)' }],
      }),
    ).toBeNull()
    expect(parseShopping({ ...shopping, kind: 'other' })).toBeNull()
    expect(parseAskUser({ kind: 'ask_user_questions', title: 'T', questions: [] })).toBeNull()
    expect(
      parseAskUser({
        kind: 'ask_user_questions',
        title: 'T',
        questions: [{ question: 'q', options: ['only one'] }],
      }),
    ).toBeNull()
    // the tool arguments are not a form: only what the backend wrote is rendered
    expect(
      parseAskUser({ title: 'T', questions: [{ question: 'q', options: ['a', 'b'] }] }),
    ).toBeNull()
    fc.assert(
      fc.property(fc.anything(), (value) => {
        expect(parseShopping(value)).toBeNull()
        expect(parseWebResearch(value)).toBeNull()
        expect(parseAskUser(value)).toBeNull()
        expect(parseTravel(value)).toBeNull()
      }),
    )
  })

  it('reads a trip proposal and the unavailable status, and nothing looser', () => {
    const ok = { kind: 'travel', status: 'ok', answer: '## Flights', detail: null }
    expect(parseTravel(ok)).toEqual(ok)
    expect(parseTravel({ ...ok, status: 'unavailable', detail: 'trvl is down' })?.detail).toBe(
      'trvl is down',
    )
    expect(parseTravel({ ...ok, status: 'maybe' })).toBeNull()
    expect(parseTravel({ ...ok, kind: 'web_research' })).toBeNull()
    expect(parseTravel({ ...ok, answer: undefined })).toBeNull()
  })

  it('accepts any text as a proposal', () => {
    fc.assert(
      fc.property(fc.string(), (answer) => {
        expect(parseTravel({ kind: 'travel', status: 'ok', answer, detail: null })?.answer).toBe(
          answer,
        )
      }),
    )
  })
})

describe('answers text', () => {
  const option = fc.string({ minLength: 1, maxLength: 12 }).filter((s) => !s.includes('\n'))
  const form = fc
    .array(
      fc.record({
        question: option,
        options: fc.uniqueArray(option, { minLength: 2, maxLength: 4 }),
      }),
      { minLength: 1, maxLength: 3 },
    )
    .map((questions): AskUserForm => ({ title: 'T', questions }))

  it('reads back exactly the options that were chosen', () => {
    fc.assert(
      fc.property(form, fc.nat(3), (value, pick) => {
        const chosen = value.questions.map((q) => q.options[pick % q.options.length] ?? null)
        expect(selectedAnswers(value, formatAnswers(value, chosen))).toEqual(chosen)
      }),
    )
  })

  it('does not invent a choice from a free-text reply', () => {
    const value: AskUserForm = {
      title: 'T',
      questions: [{ question: 'Hand?', options: ['Left', 'Right'] }],
    }
    expect(selectedAnswers(value, 'Left')).toEqual([null])
  })
})
