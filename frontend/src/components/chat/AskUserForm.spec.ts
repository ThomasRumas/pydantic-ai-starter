import { describe, expect, it } from 'vitest'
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
})
