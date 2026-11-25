import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import ResearchAnswer from './ResearchAnswer.vue'
import type { WebResearchResult } from './dto/tool-results.dto'

const okResult: WebResearchResult = {
  kind: 'web_research',
  status: 'ok',
  answer: 'Signal **works** by streaming events.',
  sources: [
    { number: 1, title: 'Signal docs', url: 'https://signal.example/docs' },
    { number: 2, title: '', url: 'https://signal.example/blog' },
    { number: 3, title: 'Signal spec', url: 'https://signal.example/spec' },
  ],
  detail: null,
}

describe('ResearchAnswer', () => {
  it('renders the markdown answer with a Sources trace listing every link', () => {
    const wrapper = mount(ResearchAnswer, { props: { result: okResult } })

    const answer = wrapper.get('[data-testid="research-answer"]')
    expect(answer.text()).toContain('works')
    expect(answer.find('strong').exists()).toBe(true)
    expect(answer.text()).toContain('Used 3 sources')

    const links = answer.findAll('a')
    expect(links).toHaveLength(3)
    for (const [index, source] of okResult.sources.entries()) {
      const link = links[index]!
      expect(link.attributes('href')).toBe(source.url)
      expect(link.attributes('target')).toBe('_blank')
      expect(link.attributes('rel')).toBe('noopener noreferrer')
    }
    expect(links[0]!.text()).toContain('Signal docs')
    expect(links[1]!.text()).toContain('https://signal.example/blog')
    expect(links[0]!.find('.sr-only')!.text()).toContain('(opens in a new tab)')
  })

  it('announces unavailable search without rendering sources', () => {
    const wrapper = mount(ResearchAnswer, {
      props: {
        result: {
          ...okResult,
          status: 'search_unavailable',
          answer: '',
          sources: [],
          detail: 'quota exceeded',
        },
      },
    })

    expect(wrapper.get('[data-testid="research-answer"]').text()).toBe(
      'Web search is unavailable right now: quota exceeded.',
    )
    expect(wrapper.find('a').exists()).toBe(false)
    expect(wrapper.text()).not.toContain('sources')
  })

  it('announces no results without rendering sources', () => {
    const wrapper = mount(ResearchAnswer, {
      props: {
        result: { ...okResult, status: 'no_results', answer: '', sources: [] },
      },
    })

    expect(wrapper.text()).toContain('The web search returned no results.')
    expect(wrapper.find('a').exists()).toBe(false)
  })

  it('names the engines that did not answer when there are no results', () => {
    const wrapper = mount(ResearchAnswer, {
      props: {
        result: {
          ...okResult,
          status: 'no_results',
          answer: '',
          sources: [],
          detail: 'Search engines did not answer: duckduckgo (CAPTCHA).',
        },
      },
    })

    expect(wrapper.text()).toContain(
      'The web search returned no results: Search engines did not answer: duckduckgo (CAPTCHA).',
    )
  })
})
