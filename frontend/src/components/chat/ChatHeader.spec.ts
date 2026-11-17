import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { enableAutoUnmount, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import ChatHeader from './ChatHeader.vue'

describe('ChatHeader', () => {
  enableAutoUnmount(afterEach)

  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('renders the header title and no usage metadata (usage lives in the composer)', () => {
    const wrapper = mount(ChatHeader, { props: { navigationLocked: false } })

    expect(wrapper.get('[data-slot="card-title"]').text()).toContain('Signal console')
    expect(wrapper.find('[aria-label="Chat metadata"]').exists()).toBe(false)
    expect(wrapper.get('[aria-label="Start a new chat"]')).toBeTruthy()
  })

  it('emits new-chat only when its action is enabled', async () => {
    const wrapper = mount(ChatHeader, { props: { navigationLocked: false } })
    await wrapper.get('[aria-label="Start a new chat"]').trigger('click')
    expect(wrapper.emitted('new-chat')).toEqual([[]])

    const locked = mount(ChatHeader, { props: { navigationLocked: true } })
    expect(locked.get('[aria-label="Start a new chat"]').attributes('disabled')).toBeDefined()
    await locked.get('[aria-label="Start a new chat"]').trigger('click')
    expect(locked.emitted('new-chat')).toBeUndefined()
  })
})
