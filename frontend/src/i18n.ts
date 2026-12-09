import { createI18n } from 'vue-i18n'
import en from './locales/en'
import frFR from './locales/fr-FR'

export const i18n = createI18n({ legacy: false, locale: 'en', fallbackLocale: 'en', messages: { en, 'fr-FR': frFR }, fallbackFormat: true })
export type UiLanguage = 'en' | 'fr-FR'
export function setUiLanguage(language: UiLanguage) {
  i18n.global.locale.value = language
  if (typeof document !== 'undefined') {
    document.documentElement.lang = language
    document.title = i18n.global.t('app.brand')
  }
}
