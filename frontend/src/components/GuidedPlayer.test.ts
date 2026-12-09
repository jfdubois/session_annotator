import { describe, expect, it } from 'vitest'
import { canRecordSpeech } from '../speech-readiness'
import { speechErrorMessageKey } from '../speech-errors'

describe('correction control readiness', () => {
  it('disables self-hosted recording until model preparation completes', () => {
    expect(canRecordSpeech('self_hosted', 'checking')).toBe(false)
    expect(canRecordSpeech('self_hosted', 'preparing')).toBe(false)
    expect(canRecordSpeech('self_hosted', 'unavailable')).toBe(false)
    expect(canRecordSpeech('self_hosted', 'ready')).toBe(true)
  })

  it('keeps text-only and browser correction available regardless of self-hosted model state', () => {
    for (const state of ['checking', 'preparing', 'unavailable'] as const) {
      expect(canRecordSpeech('none', state)).toBe(true)
      expect(canRecordSpeech('browser', state)).toBe(true)
    }
  })
})

describe('speech transcription error localization', () => {
  it('maps stable self-hosted API error codes to localized catalog keys', () => {
    expect(speechErrorMessageKey('transcription_failed')).toBe('player.transcriptionFailed')
    expect(speechErrorMessageKey('invalid_response')).toBe('player.invalidTranscriptionResponse')
  })

  it('uses the localized generic fallback for unknown API errors', () => {
    expect(speechErrorMessageKey('Request failed (503)')).toBe('player.speechFailed')
  })
})
