import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api'
import { i18n } from '../i18n'
import SessionLibrary from './SessionLibrary.vue'

vi.mock('../api', () => ({ api: vi.fn(), downloadAnnotatedJson: vi.fn(), downloadReadableText: vi.fn() }))

afterEach(() => { vi.clearAllMocks(); i18n.global.locale.value = 'en' })

describe('localized session library', () => {
  it('renders the French session title and empty state', async () => {
    vi.mocked(api).mockResolvedValue({ sessions: [] })
    i18n.global.locale.value = 'fr-FR'
    const wrapper = mount(SessionLibrary, { global: { plugins: [i18n] } })
    await flushPromises()
    expect(wrapper.get('h1').text()).toBe('Sessions')
    expect(wrapper.get('.library-empty').text()).toContain('Aucune session')
    wrapper.unmount()
  })
})
