import { describe, expect, it } from 'vitest'
import { nextTick } from 'vue'
import { mount } from '@vue/test-utils'
import AskUserForm from './AskUserForm.vue'
import { formatAnswers, type AskUserForm as Form } from './dto/tool-results.dto'

const form: Form = {
  title: 'Pour affiner mon conseil',
  intro: "J'ai deux petites questions :",
  submit_label: 'Valider mes préférences',
  questions: [
    { question: 'Tu es droitier ou gaucher ?', options: ['Droitier', 'Gaucher'] },
    { question: 'Quelle taille de main ?', options: ['Petite', 'Moyenne', 'Grande'] },
  ],
}

const three: Form = {
  ...form,
  questions: [
    { question: 'Tu es droitier ou gaucher ?', options: ['Droitier', 'Gaucher'] },
    { question: 'Quelle taille de main ?', options: ['Petite', 'Moyenne', 'Grande'] },
    { question: 'Plutôt dur ou souple ?', options: ['Dur', 'Souple'] },
  ],
}

describe('AskUserForm', () => {
  it('walks the batch one question at a time, with title, intro and a progress marker', async () => {
    const wrapper = mount(AskUserForm, { props: { form } })
    expect(wrapper.get('h2').text()).toBe(form.title)
    expect(wrapper.text()).toContain(form.intro)

    expect(wrapper.findAll('[role="radiogroup"]')).toHaveLength(1)
    expect(wrapper.findAll('legend').map((l) => l.text())).toEqual([
      '1. Tu es droitier ou gaucher ?',
    ])
    expect(wrapper.get('[role="status"]').text()).toBe('Question 1 of 2')

    await wrapper.get('[data-testid="ask-user-next"]').trigger('click')
    expect(wrapper.findAll('legend').map((l) => l.text())).toEqual([
      '2. Quelle taille de main ?',
    ])
    expect(wrapper.get('[role="status"]').text()).toBe('Question 2 of 2')
  })

  it('a pick on the visible question advances to the next one and saves the answer', async () => {
    const wrapper = mount(AskUserForm, { props: { form } })
    await wrapper.get('[role="radio"]').trigger('click')
    expect(wrapper.findAll('legend').map((l) => l.text())).toEqual(['2. Quelle taille de main ?'])
  })

  it('Back and Next keep every answer: the picked option stays pre-selected', async () => {
    const wrapper = mount(AskUserForm, { props: { form } })
    await wrapper.findAll('[role="radio"]')[1]?.trigger('click')
    await wrapper.get('[data-testid="ask-user-back"]').trigger('click')
    expect(wrapper.findAll('legend').map((l) => l.text())).toEqual([
      '1. Tu es droitier ou gaucher ?',
    ])
    expect(
      wrapper
        .findAll('[role="radio"][aria-checked="true"]')
        .map((radio) => radio.attributes('value')),
    ).toEqual(['Gaucher'])
  })

  it('submits only once every question has an answer, as one readable message', async () => {
    const wrapper = mount(AskUserForm, { props: { form } })
    const submit = wrapper.get('button[type="submit"]')
    expect(submit.text()).toBe('Valider mes préférences')
    expect(submit.attributes('disabled')).toBeDefined()

    await wrapper.get('[role="radio"]').trigger('click')
    expect(wrapper.get('button[type="submit"]').attributes('disabled')).toBeDefined()

    await wrapper.findAll('[role="radio"]')[1]?.trigger('click')
    expect(wrapper.get('button[type="submit"]').attributes('disabled')).toBeUndefined()

    await wrapper.get('form').trigger('submit')
    expect(wrapper.emitted('submit')).toEqual([
      [formatAnswers(form, ['Droitier', 'Moyenne'])],
    ])
    expect(wrapper.emitted('submit')).toEqual([
      ['1. Tu es droitier ou gaucher ?: Droitier\n2. Quelle taille de main ?: Moyenne'],
    ])
  })

  it('is read-only and pre-filled once the user answered: every question at once, no submit', () => {
    const answer = '1. Tu es droitier ou gaucher ?: Gaucher\n2. Quelle taille de main ?: Grande'
    const wrapper = mount(AskUserForm, { props: { form, answer } })
    expect(wrapper.find('button[type="submit"]').exists()).toBe(false)
    expect(wrapper.findAll('[role="radiogroup"]')).toHaveLength(2)
    expect(wrapper.find('[role="status"]').exists()).toBe(false)
    expect(wrapper.findAll('legend')).toHaveLength(2)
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

  it('exposes the visible question as a labelled radiogroup so arrow keys navigate the options', async () => {
    const wrapper = mount(AskUserForm, { props: { form }, attachTo: document.body })
    for (const [index, label] of ['Tu es droitier ou gaucher ?', 'Quelle taille de main ?'].entries()) {
      const group = wrapper.get('[role="radiogroup"]')
      expect(group.attributes('aria-label')).toBe(label)
      const radios = group.findAll('[role="radio"]')
      expect(radios.length).toBeGreaterThanOrEqual(2)

      // reka keeps the radiogroup a single tab stop, on the item under focus (jsdom needs attachTo for focus())
      const second = radios[1]
      if (second) (second.element as HTMLElement).focus()
      await nextTick()
      expect(radios.map((radio) => radio.attributes('tabindex'))).toEqual(
        radios.map((_, i) => (i === 1 ? '0' : '-1')),
      )
      if (index === 0) await wrapper.get('[data-testid="ask-user-next"]').trigger('click')
    }
    wrapper.unmount()
  })

  it('moves focus to the new question when stepping', async () => {
    const wrapper = mount(AskUserForm, { props: { form }, attachTo: document.body })
    const step = wrapper.get('[data-testid="ask-user-step"]').element
    await wrapper.get('[data-testid="ask-user-next"]').trigger('click')
    expect(document.activeElement).toBe(step)
    wrapper.unmount()
  })

  it('a single-question form needs no Back, Next or progress', async () => {
    const single: Form = {
      title: 'Une question',
      questions: [{ question: 'Quest-ce que tu veux ?', options: ['Café', 'Thé'] }],
    }
    const wrapper = mount(AskUserForm, { props: { form: single } })
    expect(wrapper.find('[data-testid="ask-user-back"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="ask-user-next"]').exists()).toBe(false)
    expect(wrapper.find('[role="status"]').exists()).toBe(false)

    await wrapper.findAll('[role="radio"]')[1]?.trigger('click')
    expect(wrapper.get('button[type="submit"]').attributes('disabled')).toBeUndefined()
    await wrapper.get('form').trigger('submit')
    expect(wrapper.emitted('submit')).toEqual([['1. Quest-ce que tu veux ?: Thé']])
  })

  it('walks three questions to the end before Submit unlocks', async () => {
    const wrapper = mount(AskUserForm, { props: { form: three } })
    // picking advances to the next question: Q1 -> Q2, Q2 -> Q3
    await wrapper.get('[role="radio"]').trigger('click')
    await wrapper.get('[role="radio"]').trigger('click')
    expect(wrapper.get('[role="status"]').text()).toBe('Question 3 of 3')
    expect(wrapper.find('[data-testid="ask-user-next"]').exists()).toBe(false)
    expect(wrapper.get('button[type="submit"]').attributes('disabled')).toBeDefined()

    await wrapper.get('[role="radio"]').trigger('click')
    expect(wrapper.get('button[type="submit"]').attributes('disabled')).toBeUndefined()
    await wrapper.get('form').trigger('submit')
    expect(wrapper.emitted('submit')).toEqual([
      [formatAnswers(three, ['Droitier', 'Petite', 'Dur'])],
    ])
  })

  it('never lets Back go before the first question', async () => {
    const wrapper = mount(AskUserForm, { props: { form } })
    expect(wrapper.get('[data-testid="ask-user-back"]').attributes('disabled')).toBeDefined()
    await wrapper.get('[role="radio"]').trigger('click')
    const back = wrapper.get('[data-testid="ask-user-back"]')
    expect(back.attributes('disabled')).toBeUndefined()
    await back.trigger('click')
    expect(wrapper.findAll('legend').map((l) => l.text())).toEqual([
      '1. Tu es droitier ou gaucher ?',
    ])
  })

  it('renders long option text in full', () => {
    const long: Form = {
      title: 'Long',
      questions: [{ question: 'Un choix long ?', options: ['A'.repeat(200), 'Court'] }],
    }
    const wrapper = mount(AskUserForm, { props: { form: long } })
    expect(wrapper.text()).toContain('A'.repeat(200))
    // 005 regression guard: the option text keeps its break-words/min-w-0 shrink class
    expect(wrapper.findAll('span.break-words').length).toBeGreaterThan(0)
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
    // stepping through the wizard is pure UI navigation: it stays usable mid-run
    expect(wrapper.get('[data-testid="ask-user-next"]').attributes('disabled')).toBeUndefined()
  })

  it('the wizard navigation never submits the form', () => {
    const wrapper = mount(AskUserForm, { props: { form } })
    for (const testid of ['ask-user-back', 'ask-user-next']) {
      const button = wrapper.get(`[data-testid="${testid}"]`)
      expect(button.attributes('type')).toBe('button')
    }
  })
})
