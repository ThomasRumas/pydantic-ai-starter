import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import ShoppingResults from './ShoppingResults.vue'
import type { ShoppingOffer, ShoppingResult } from './dto/tool-results.dto'

const offer = (overrides: Partial<ShoppingOffer> = {}): ShoppingOffer => ({
  rank: 1,
  name: 'TeckNet verticale rechargeable',
  merchant: 'Amazon.fr',
  price: 26.99,
  currency: 'EUR',
  availability: 'in_stock',
  url: 'https://shop/p/1',
  image: 'https://shop/i.png',
  badge: 'best_value',
  highlights: ['Clics silencieux'],
  rating: { value: 4.6, best: 5, count: 51 },
  ...overrides,
})
const result = (overrides: Partial<ShoppingResult> = {}): ShoppingResult => ({
  kind: 'shopping',
  query: 'souris',
  budget: null,
  recommendations: [
    offer(),
    offer({ rank: 2, name: 'T’nB Mini', url: 'https://shop/p/2', badge: null, rating: null }),
  ],
  cheapest_over_budget: null,
  issues: [],
  ...overrides,
})

describe('ShoppingResults', () => {
  it('renders each recommendation as a card: image, rank and name, badge, price, bullets, merchant', () => {
    const wrapper = mount(ShoppingResults, { props: { result: result() } })
    expect(wrapper.get('h2').text()).toBe('2 recommendations')
    const cards = wrapper.findAll('[data-testid="shopping-offer"]')
    expect(cards).toHaveLength(2)
    const first = cards[0]!
    expect(first.get('img').attributes('src')).toBe('https://shop/i.png')
    expect(first.text()).toContain('1. TeckNet verticale rechargeable')
    expect(first.text()).toContain('Best value')
    expect(first.text()).toContain('Clics silencieux')
    expect(first.text()).toContain('Rated 4.6/5 (51 reviews)')
    expect(first.text()).toContain('Amazon.fr')
    expect(first.text()).toMatch(/26[.,]99/)
    expect(cards[1]!.text()).not.toContain('Best value')
  })

  it('opens merchant pages safely in a new tab', () => {
    const wrapper = mount(ShoppingResults, { props: { result: result() } })
    const link = wrapper.get('a')
    expect(link.attributes('href')).toBe('https://shop/p/1')
    expect(link.attributes('rel')).toBe('noopener noreferrer')
    expect(link.attributes('target')).toBe('_blank')
  })

  it('says so when nothing is within budget and points at the cheapest offer', () => {
    const cheapest = offer({ name: 'Cheapest', price: 60, badge: null })
    const wrapper = mount(ShoppingResults, {
      props: {
        result: result({ recommendations: [], budget: 50, cheapest_over_budget: cheapest }),
      },
    })
    expect(wrapper.get('[role="status"]').text()).toContain('within budget')
    expect(wrapper.get('[role="status"]').text()).toContain('Cheapest')
  })

  it('lists the merchants that could not be read', () => {
    const wrapper = mount(ShoppingResults, {
      props: { result: result({ issues: [{ merchant: 'Amazon.fr', reason: 'blocked' }] }) },
    })
    expect(wrapper.get('[aria-label="Merchant issues"]').text()).toContain('Amazon.fr: blocked')
  })
})
