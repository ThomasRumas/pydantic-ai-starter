import { describe, expect, it } from 'vitest'
import { nextTick } from 'vue'
import { mount } from '@vue/test-utils'
import AskUserForm from './AskUserForm.vue'
import type { AskUserForm as Form } from './dto/tool-results.dto'

const form: Form = {
  title: 'Pour affiner mon conseil',
  intro: "J'ai deux petites questions :",
  submit_label: 'Valider mes préférences',
  questions: [
    { question: 'Tu es droitier ou gaucher ?', options: ['Droitier', 'Gaucher'] },
    { question: 'Quelle taille de main ?', options: ['Petite', 'Moyenne', 'Grande'] },
  ],
}

describe('AskUserForm', () => {
  it('shows the batch like the mockup: title, intro, numbered questions, one radio per option', () => {
    const wrapper = mount(AskUserForm, { props: { form } })
    expect(wrapper.get('h2').text()).toBe(form.title)
    expect(wrapper.text()).toContain(form.intro)
    expect(wrapper.findAll('legend').map((l) => l.text())).toEqual([
      '1. Tu es droitier ou gaucher ?',
      '2. Quelle taille de main ?',
    ])
    expect(wrapper.findAll('[role="radio"]')).toHaveLength(5)
  })

  it('submits only once every question has an answer, as one readable message', async () => {
    const wrapper = mount(AskUserForm, { props: { form } })
    const submit = wrapper.get('button[type="submit"]')
    expect(submit.text()).toBe('Valider mes préférences')
    expect(submit.attributes('disabled')).toBeDefined()

    const radios = wrapper.findAll('[role="radio"]')
    await radios[0]?.trigger('click')
    expect(wrapper.get('button[type="submit"]').attributes('disabled')).toBeDefined()
    await radios[3]?.trigger('click')
    expect(wrapper.get('button[type="submit"]').attributes('disabled')).toBeUndefined()

    await wrapper.get('form').trigger('submit')
    expect(wrapper.emitted('submit')).toEqual([
      ['1. Tu es droitier ou gaucher ?: Droitier\n2. Quelle taille de main ?: Moyenne'],
    ])
  })

  it('is read-only and pre-filled once the user answered', () => {
    const answer = '1. Tu es droitier ou gaucher ?: Gaucher\n2. Quelle taille de main ?: Grande'
    const wrapper = mount(AskUserForm, { props: { form, answer } })
    expect(wrapper.find('button[type="submit"]').exists()).toBe(false)
    expect(
      wrapper
        .findAll('[role="radio"][aria-checked="true"]')
        .map((radio) => radio.attributes('value')),
    ).toEqual(['Gaucher', 'Grande'])
    expect(
      wrapper.findAll('[role="radio"]').every((r) => r.attributes('disabled') !== undefined),
    ).toBe(true)
  })

  it('cannot be submitted while the chat is busy', async () => {
    const wrapper = mount(AskUserForm, { props: { form, disabled: true } })
    await wrapper.get('form').trigger('submit')
    expect(wrapper.emitted('submit')).toBeUndefined()
  })

  it('exposes each question as a labelled radiogroup so arrow keys navigate the options', async () => {
    const wrapper = mount(AskUserForm, { props: { form }, attachTo: document.body })
    const groups = wrapper.findAll('[role="radiogroup"]')
    expect(groups.map((g) => g.attributes('aria-label'))).toEqual([
      'Tu es droitier ou gaucher ?',
      'Quelle taille de main ?',
    ])
    for (const group of groups) expect(group.findAll('[role="radio"]').length).toBeGreaterThanOrEqual(2)

    // reka keeps the radiogroup a single tab stop, on the item under focus (jsdom needs attachTo for focus())
    for (const group of groups) {
      const radios = group.findAll('[role="radio"]')
      const second = radios[1]
      if (second) (second.element as HTMLElement).focus()
      await nextTick()
      expect(radios.map((radio) => radio.attributes('tabindex'))).toEqual(
        radios.map((_, index) => (index === 1 ? '0' : '-1')),
      )
    }
    wrapper.unmount()
  })

  it('works with a single-question form', async () => {
    const single: Form = {
      title: 'Une question',
      questions: [{ question: 'Quest-ce que tu veux ?', options: ['Café', 'Thé'] }],
    }
    const wrapper = mount(AskUserForm, { props: { form: single } })
    await wrapper.findAll('[role="radio"]')[1]?.trigger('click')
    expect(wrapper.get('button[type="submit"]').attributes('disabled')).toBeUndefined()
    await wrapper.get('form').trigger('submit')
    expect(wrapper.emitted('submit')).toEqual([['1. Quest-ce que tu veux ?: Thé']])
  })

  it('renders long option text in full', () => {
    const long: Form = {
      title: 'Long',
      questions: [{ question: 'Un choix long ?', options: ['A'.repeat(200), 'Court'] }],
    }
    const wrapper = mount(AskUserForm, { props: { form: long } })
    expect(wrapper.text()).toContain('A'.repeat(200))
  })

  it('stays locked and unchecked when the answer line matches no option', () => {
    const answer = '1. Tu es droitier ou gaucher ?: Gauchère\n2. Quelle taille de main ?: Grande'
    const wrapper = mount(AskUserForm, { props: { form, answer } })
    expect(wrapper.find('button[type="submit"]').exists()).toBe(false)
    expect(wrapper.findAll('[role="radio"][aria-checked="true"]').map((r) => r.attributes('value'))).toEqual(['Grande'])
  })

  it('disables every control while the chat is busy without hiding the submit button', () => {
    const wrapper = mount(AskUserForm, { props: { form, disabled: true } })
    expect(wrapper.findAll('[role="radio"]').every((r) => r.attributes('disabled') !== undefined)).toBe(true)
    expect(wrapper.get('button[type="submit"]').attributes('disabled')).toBeDefined()
  })
})
