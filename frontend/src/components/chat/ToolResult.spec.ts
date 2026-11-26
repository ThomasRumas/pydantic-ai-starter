import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import ToolResult from './ToolResult.vue'

const askInput = { known: 'a mouse', missing: 'hand' }
const askOutput = {
  kind: 'ask_user_questions',
  title: 'Questions',
  intro: 'A few details',
  submit_label: 'Go',
  questions: [{ question: 'Hand?', options: ['Left', 'Right'] }],
  note: 'Shown to the user as a form of choices.',
}

describe('ToolResult', () => {
  it('shows the questions form the backend wrote', () => {
    const wrapper = mount(ToolResult, {
      props: {
        part: {
          type: 'tool-ask_user_questions',
          state: 'output-available',
          input: askInput,
          output: askOutput,
        },
      },
    })
    expect(wrapper.find('[data-testid="ask-user-form"]').exists()).toBe(true)
    expect(wrapper.text()).toContain('A few details')
  })

  it('shows progress while the form is being written, never the tool arguments', () => {
    const wrapper = mount(ToolResult, {
      props: { part: { type: 'tool-ask_user_questions', state: 'input-available', input: askInput } },
    })
    expect(wrapper.find('[data-testid="ask-user-form"]').exists()).toBe(false)
    expect(wrapper.text()).toContain('ask_user_questions')
  })

  it('falls back to the status when the tool answered with text instead of a form', () => {
    const wrapper = mount(ToolResult, {
      props: {
        part: { type: 'tool-ask_user_questions', state: 'output-available', output: 'could not prepare' },
      },
    })
    expect(wrapper.find('[data-testid="ask-user-form"]').exists()).toBe(false)
  })

  it('forwards the answers of the form', async () => {
    const wrapper = mount(ToolResult, {
      props: {
        part: {
          type: 'tool-ask_user_questions',
          state: 'output-available',
          input: askInput,
          output: askOutput,
        },
      },
    })
    await wrapper.get('[role="radio"]').trigger('click')
    await wrapper.get('form').trigger('submit')
    expect(wrapper.emitted('submit')).toEqual([['1. Hand?: Left']])
  })

  it('shows progress while a specialist is still working, and a fallback for a malformed result', async () => {
    const working = mount(ToolResult, {
      props: { part: { type: 'tool-shopping', state: 'input-available' } },
    })
    expect(working.find('[data-testid="shopping-results"]').exists()).toBe(false)
    expect(working.text()).toContain('shopping')
    const malformed = mount(ToolResult, {
      props: { part: { type: 'tool-shopping', state: 'output-available', output: { nope: 1 } } },
    })
    expect(malformed.find('[data-testid="shopping-results"]').exists()).toBe(false)
    // the fallback trace row still surfaces the raw payload the parser rejected
    await malformed.get('[data-slot="trace-collapsible-trigger"]').trigger('click')
    expect(malformed.text()).toContain('"nope": 1')
  })

  it('renders a web research answer with its sources', () => {
    const wrapper = mount(ToolResult, {
      props: {
        part: {
          type: 'tool-web_research',
          state: 'output-available',
          output: {
            kind: 'web_research',
            status: 'ok',
            answer: 'Blue because of scattering [1]',
            sources: [{ number: 1, title: 'Sky', url: 'https://sky.example' }],
            detail: null,
          },
        },
      },
    })
    expect(wrapper.get('[data-testid="research-answer"]').text()).toContain('scattering')
    expect(wrapper.get('a').attributes('href')).toBe('https://sky.example')
  })
})

describe('ToolResult travel proposal', () => {
  const part = (output: unknown) => ({
    type: 'tool-travel',
    state: 'output-available',
    output,
  })

  it('renders the proposal as markdown, with a real table', () => {
    const wrapper = mount(ToolResult, {
      props: {
        part: part({
          kind: 'travel',
          status: 'ok',
          answer: '## Flights\n\n| Airline | Price |\n| --- | --- |\n| Vueling | 78 |',
          detail: null,
        }),
      },
    })
    const answer = wrapper.get('[data-testid="travel-answer"]')
    expect(answer.find('h2').text()).toBe('Flights')
    expect(answer.find('.markdown-table table').exists()).toBe(true)
    expect(answer.text()).toContain('Vueling')
  })

  it('says so, with the reason, when the travel search is unavailable', () => {
    const wrapper = mount(ToolResult, {
      props: {
        part: part({
          kind: 'travel',
          status: 'unavailable',
          answer: '',
          detail: 'is trvl running?',
        }),
      },
    })
    expect(wrapper.get('[role="alert"]').text()).toContain('is trvl running?')
  })

  it('shows progress while the specialist works', () => {
    const wrapper = mount(ToolResult, {
      props: { part: { type: 'tool-travel', state: 'input-available' } },
    })
    expect(wrapper.find('[data-testid="travel-answer"]').exists()).toBe(false)
    expect(wrapper.text()).toContain('travel')
  })
})

describe('ToolResult trace fallback', () => {
  it('renders a running line while the tool call has no output yet', () => {
    const wrapper = mount(ToolResult, {
      props: { part: { type: 'tool-orchestrator_search', state: 'input-available' } },
    })
    const line = wrapper.get('[data-testid="tool-trace"] [data-slot="trace-line"]')
    expect(line.attributes('data-status')).toBe('running')
    expect(wrapper.text()).toContain('Running orchestrator_search')
    expect(wrapper.find('[data-slot="trace-collapsible"]').exists()).toBe(false)
    expect(wrapper.find('[data-slot="code-block-content"]').exists()).toBe(false)
  })

  it('collapses the finished output in a scrollable code block', async () => {
    const wrapper = mount(ToolResult, {
      props: {
        part: { type: 'tool-orchestrator_search', state: 'output-available', output: { hits: [1, 2] } },
      },
    })
    expect(wrapper.text()).toContain('Ran orchestrator_search')
    const trigger = wrapper.get('[data-slot="trace-collapsible-trigger"]')
    expect(trigger.attributes('aria-expanded')).toBe('false')
    await trigger.trigger('click')
    const code = wrapper.get('[data-testid="tool-trace"] [data-slot="code-block-content"]')
    expect(code.text()).toContain(JSON.stringify({ hits: [1, 2] }, null, 2))
    expect(code.classes()).toContain('max-h-64')
  })

  it('marks the failed line with error status and shows errorText in the code block', async () => {
    const wrapper = mount(ToolResult, {
      props: { part: { type: 'tool-web_fetch', state: 'output-error', errorText: 'timed out' } },
    })
    expect(wrapper.text()).toContain('Failed to run web_fetch')
    wrapper.get('[data-testid="tool-trace"] [data-status="error"]')
    await wrapper.get('[data-slot="trace-collapsible-trigger"]').trigger('click')
    expect(wrapper.get('[data-testid="tool-trace"] [data-slot="code-block-content"]').text()).toBe(
      'timed out',
    )
  })

  it('renders an empty code block when a failure carries no error text', async () => {
    const wrapper = mount(ToolResult, { props: { part: { type: 'tool-x', state: 'output-error' } } })
    expect(wrapper.text()).toContain('Failed to run x')
    await wrapper.get('[data-slot="trace-collapsible-trigger"]').trigger('click')
    expect(wrapper.get('[data-testid="tool-trace"] [data-slot="code-block-content"]').text()).toBe('')
  })

  it('renders unknown states as a plain titled line, never a blank row', () => {
    const wrapper = mount(ToolResult, {
      props: { part: { type: 'tool-x', state: 'output-denied' } },
    })
    expect(wrapper.text()).toContain('Denied x')
    const line = wrapper.get('[data-testid="tool-trace"] [data-slot="trace-line"]')
    expect(line.attributes('data-status')).toBeUndefined()
  })
})

describe('ToolResult with parts the SDK mutates in place', () => {
  it('shows the result once a fresh copy of the finished part comes in', async () => {
    const part: { type: string; state: string; input?: unknown; output?: unknown } = {
      type: 'tool-shopping',
      state: 'input-available',
      input: { product: 'mouse' },
    }
    const wrapper = mount(ToolResult, { props: { part } })
    expect(wrapper.find('[data-testid="shopping-results"]').exists()).toBe(false)

    part.state = 'output-available'
    part.output = {
      kind: 'shopping',
      query: 'souris',
      budget: null,
      recommendations: [],
      cheapest_over_budget: null,
      issues: [],
    }
    await wrapper.setProps({ part: { ...part } })

    expect(wrapper.find('[data-testid="shopping-results"]').exists()).toBe(true)
  })
})
