import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { api, type SettingsResponse } from './api'
import Settings from './components/Settings.vue'
import { i18n, setUiLanguage } from './i18n'
import en from './locales/en'
import frFR from './locales/fr-FR'

vi.mock('./api', () => ({ api: vi.fn() }))

const settingsResponse: SettingsResponse = {
  speakers: [],
  labels: [],
  speech_languages: ['en', 'fr', 'es', 'zh'],
  playback: {
    advance_on_assignment: false,
    speech_provider: 'none',
    ui_language: 'fr-FR',
    speech_language: 'fr',
  },
}

afterEach(() => { vi.clearAllMocks(); setUiLanguage('en') })

function flattenKeys(value: Record<string, unknown>, prefix = ''): string[] {
  return Object.entries(value).flatMap(([key, child]) => {
    const fullKey = prefix ? `${prefix}.${key}` : key
    return child && typeof child === 'object' ? flattenKeys(child as Record<string, unknown>, fullKey) : [fullKey]
  }).sort()
}

describe('UI localization', () => {
  it('uses stable semantic IDs for common interface copy in both catalogs', () => {
    try {
      i18n.global.locale.value = 'fr-FR'
      expect(i18n.global.t('player.previous')).toBe('Ligne précédente')
      expect(i18n.global.t('library.title')).toBe('Sessions')
      expect(i18n.global.t('speech.status.ready')).toBe('Prêt')
    } finally { i18n.global.locale.value = 'en' }
  })

  it('updates the document language and title with the selected UI catalog', () => {
    setUiLanguage('fr-FR')
    expect(document.documentElement.lang).toBe('fr-FR')
    expect(document.title).toBe('Annotateur de session')
  })

  it('provides matching English and French core messages with English fallback', () => {
    expect(flattenKeys(frFR)).toEqual(flattenKeys(en))
    expect(i18n.global.t('settings.title')).toBe('Settings')
    i18n.global.locale.value = 'fr-FR'
    expect(i18n.global.t('settings.title')).toBe('Paramètres')
    expect(i18n.global.t('app.loading')).toBe('Chargement de votre espace…')
    expect(i18n.global.fallbackLocale.value).toBe('en')
  })

  it('applies the saved French international locale when Settings opens', async () => {
    vi.mocked(api).mockResolvedValue(settingsResponse)
    const wrapper = mount(Settings, { global: { plugins: [i18n] } })

    await flushPromises()

    expect(wrapper.get('h1').text()).toBe('Paramètres')
    wrapper.unmount()
  })
})
