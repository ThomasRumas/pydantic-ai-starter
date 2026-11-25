import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import DelegatedSpecialistPanel from './DelegatedSpecialistPanel.vue'

const panel = {
  specialist: 'web_research' as const,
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

function runLine(wrapper: ReturnType<typeof mount>) {
  return wrapper.get('[data-slot="trace-collapsible-trigger"] [data-slot="trace-line"]')
}

describe('DelegatedSpecialistPanel', () => {
  it('renders active specialist text and tool activity expanded', () => {
    const wrapper = mount(DelegatedSpecialistPanel, { props: { panel } })

    expect(wrapper.get('[data-specialist]').attributes('data-specialist')).toBe('web_research')
    expect(runLine(wrapper).attributes('data-status')).toBe('running')
    expect(wrapper.get('[data-slot="trace-collapsible"]').attributes('data-state')).toBe('open')
    const content = wrapper.get('[data-specialist-content]')
    expect(content.text()).toContain('Research is streaming.')
    expect(content.text()).toContain('Ran search')
    expect(wrapper.text()).toContain('Web research')
    expect(wrapper.get('[aria-label="Specialist metadata"]').text()).toContain('Input: 12')
    expect(wrapper.text()).toContain('Output: 5')
    expect(wrapper.text()).toContain('Cache read: 3')
    expect(wrapper.text()).not.toContain('Model:')
    expect(wrapper.text()).not.toContain('Context:')
  })

  it('collapses on completion and can be reopened manually', async () => {
    const wrapper = mount(DelegatedSpecialistPanel, { props: { panel } })
    await wrapper.setProps({ panel: { ...panel, status: 'complete' } })

    expect(wrapper.get('[data-slot="trace-collapsible"]').attributes('data-state')).toBe('closed')
    await wrapper.get('[data-slot="trace-collapsible-trigger"]').trigger('click')
    expect(wrapper.get('[data-slot="trace-collapsible"]').attributes('data-state')).toBe('open')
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
    expect(runLine(wrapper).attributes('data-status')).toBe('pending')
    const metadata = wrapper.get('[aria-label="Specialist metadata"]')
    expect(metadata.text()).toContain('Input: Unavailable')
    // Collapsed terminal panels keep their content mounted, so the cancelled message stays.
    expect(wrapper.get('[data-specialist-content]').text()).toContain('cancelled')
  })

  it('contains long failed tool activity without dropping status or metadata', () => {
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

    expect(runLine(wrapper).attributes('data-status')).toBe('error')
    const activity = wrapper
      .findAll('[data-specialist-content] [data-slot="trace-line"]')
      .find((line) => line.text().includes(longUrl))
    expect(activity).toBeDefined()
    expect(activity!.text()).toBe(`fetch: failed — ${longUrl}`)
    expect(wrapper.get('[data-specialist-content]').text()).toContain('failed')
    expect(wrapper.get('[aria-label="Specialist metadata"]').text()).toContain('Input: 12')
  })
})
