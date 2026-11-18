import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import DelegatedSpecialistAside from './DelegatedSpecialistAside.vue'

const panels = [
  {
    specialist: 'web_research' as const,
    invocation_id: 'first',
    status: 'failed' as const,
    text: 'Research failed.',
    activities: [
      {
        id: 'search-1',
        tool_name: 'search',
        tool_state: 'output-error' as const,
        detail: 'offline',
      },
      { id: 'search-2', tool_name: 'search', tool_state: 'output-available' as const },
    ],
    model: 'web-model',
    context_size: 8192,
    input_tokens: 5,
    output_tokens: 2,
    cache_read_tokens: 1,
    total_tokens: 7,
  },
  {
    specialist: 'web_research' as const,
    invocation_id: 'second',
    status: 'cancelled' as const,
    text: '',
    activities: [],
    model: 'web-model',
    context_size: 8192,
    input_tokens: 0,
    output_tokens: 0,
    cache_read_tokens: 0,
    total_tokens: 0,
  },
]

describe('DelegatedSpecialistAside', () => {
  it('stays visible with a concise empty state', () => {
    const wrapper = mount(DelegatedSpecialistAside, { props: { panels: [] } })

    expect(wrapper.get('aside').attributes('aria-label')).toBe('Delegated specialist work')
    expect(wrapper.get('[data-empty-state]').text()).toBe('No specialist work yet.')
  })

  it('renders each specialist panel in keyed input order with activity and terminal state', () => {
    const wrapper = mount(DelegatedSpecialistAside, { props: { panels } })

    expect(wrapper.findAll('[data-specialist]')).toHaveLength(2)
    expect(
      wrapper.findAll('[data-specialist]').map((item) => item.attributes('data-specialist')),
    ).toEqual(['web_research', 'web_research'])
    expect(wrapper.text()).toContain('search: failed — offline')
    expect(wrapper.text()).toContain('search: result available')
    expect(wrapper.text()).toContain('cancelled')
  })
})
