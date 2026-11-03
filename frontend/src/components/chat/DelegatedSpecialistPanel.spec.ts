import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import DelegatedSpecialistPanel from './DelegatedSpecialistPanel.vue'

const panel = {
  specialist: 'web_search' as const,
  invocation_id: 'invocation-1',
  status: 'active' as const,
  text: 'Research is streaming.',
  activities: [
    {
      id: 'call-1',
      tool_name: 'search',
      tool_state: 'output-available' as const,
    },
  ],
  model: 'web-model',
  context_size: 8192,
  input_tokens: 12,
  output_tokens: 5,
  cache_read_tokens: 3,
  total_tokens: 17,
}

function expectSharedBadgeDefaults(classes: string[]) {
  expect(classes).toEqual(
    expect.arrayContaining(['w-fit', 'whitespace-nowrap', 'shrink-0', 'font-medium']),
  )
  for (const activityClass of ['max-w-full', 'whitespace-normal', 'break-all', 'font-normal']) {
    expect(classes).not.toContain(activityClass)
  }
}

describe('DelegatedSpecialistPanel', () => {
  it('renders active specialist text and tool activity expanded', () => {
    const wrapper = mount(DelegatedSpecialistPanel, { props: { panel } })

    expect(wrapper.get('details').attributes('open')).toBeDefined()
    expect(wrapper.text()).toContain('Web search specialist')
    expect(wrapper.text()).toContain('Research is streaming.')
    expect(wrapper.text()).toContain('search: result available')
    expect(wrapper.get('[aria-label="Specialist metadata"]').text()).toContain('Model: web-model')
    expect(wrapper.text()).toContain('Context: 8192')
    expect(wrapper.text()).toContain('Input: 12')
    expect(wrapper.text()).toContain('Output: 5')
    expect(wrapper.text()).toContain('Cache read: 3')
    expect(wrapper.text()).toContain('Total: 17')
  })

  it('collapses on completion and can be reopened manually', async () => {
    const wrapper = mount(DelegatedSpecialistPanel, { props: { panel } })
    await wrapper.setProps({ panel: { ...panel, status: 'complete' } })

    expect(wrapper.get('details').attributes('open')).toBeUndefined()
    await wrapper.get('summary').trigger('click')
    expect(wrapper.get('details').attributes('open')).toBeDefined()
  })

  it('shows Unavailable for locally cancelled unmeasured usage', () => {
    const wrapper = mount(DelegatedSpecialistPanel, {
      props: {
        panel: {
          ...panel,
          status: 'cancelled',
          input_tokens: null,
          output_tokens: null,
          cache_read_tokens: null,
          total_tokens: null,
        },
      },
    })
    const metadata = wrapper.get('[aria-label="Specialist metadata"]')
    expect(metadata.text()).toContain('Input: Unavailable')
    for (const badge of metadata.findAll('[data-slot="badge"]')) {
      expectSharedBadgeDefaults(badge.classes())
    }
    expect(wrapper.text()).toContain('cancelled')
  })

  it('contains long failed tool activity without changing status or metadata badges', () => {
    const longUrl = `https://example.com/${'unbroken'.repeat(30)}`
    const wrapper = mount(DelegatedSpecialistPanel, {
      props: {
        panel: {
          ...panel,
          status: 'failed',
          activities: [
            {
              id: 'call-failed',
              tool_name: 'fetch',
              tool_state: 'output-error',
              detail: longUrl,
            },
          ],
        },
      },
    })

    const activity = wrapper
      .findAll('[data-slot="badge"]')
      .find((badge) => badge.text().includes(longUrl))
    expect(activity).toBeDefined()
    expect(activity!.text()).toBe(`fetch: failed — ${longUrl}`)
    expect(activity!.classes()).toEqual(
      expect.arrayContaining(['w-fit', 'max-w-full', 'whitespace-normal', 'break-all']),
    )

    const status = wrapper.get('[data-status="failed"]')
    expectSharedBadgeDefaults(status.classes())
    for (const badge of wrapper
      .get('[aria-label="Specialist metadata"]')
      .findAll('[data-slot="badge"]')) {
      expectSharedBadgeDefaults(badge.classes())
    }
  })
})
