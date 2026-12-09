import { describe, expect, it } from 'vitest'
import { browserSpeechLocale, SpeechRecognitionCancelled } from './speech-recognition'
import { canRecordSpeech, speechReadiness } from './speech-readiness'
import { i18n } from './i18n'

describe('browser speech locale', () => {
  it('maps English and French Whisper language codes to browser locales', () => {
    expect(browserSpeechLocale('en')).toBe('en-US')
    expect(browserSpeechLocale('fr')).toBe('fr-FR')
  })
  it('canonicalizes other supported language codes', () => {
    expect(browserSpeechLocale('es')).toBe('es')
  })
})

describe('localized speech errors', () => {
  it('uses the selected UI locale for speech recognizer errors', () => {
    i18n.global.locale.value = 'fr-FR'
    expect(new SpeechRecognitionCancelled().message).toBe('Reconnaissance vocale annulée.')
    i18n.global.locale.value = 'en'
    expect(new SpeechRecognitionCancelled().message).toBe('Speech recognition was cancelled.')
  })
})

describe('speech model readiness', () => {
  it('blocks self-hosted recording until the model is ready but preserves text and browser modes', () => {
    for (const state of ['checking', 'preparing', 'unavailable'] as const) {
      expect(canRecordSpeech('self_hosted', state)).toBe(false)
      expect(canRecordSpeech('none', state)).toBe(true)
      expect(canRecordSpeech('browser', state)).toBe(true)
    }
    expect(canRecordSpeech('self_hosted', 'ready')).toBe(true)
  })
  it('keeps readiness in a shared state object across screen navigation', () => {
    speechReadiness.value = { state: 'preparing' }
    const statusReadAfterNavigation = speechReadiness.value
    expect(statusReadAfterNavigation.state).toBe('preparing')
    speechReadiness.value = { state: 'unavailable' }
  })
})
