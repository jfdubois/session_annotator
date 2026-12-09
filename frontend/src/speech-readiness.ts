import { ref } from 'vue'
import { api } from './api'

export type SpeechReadiness = { state: 'checking' | 'preparing' | 'ready' | 'unavailable'; reason?: string }
export const speechReadiness = ref<SpeechReadiness>({ state: 'unavailable', reason: 'not_configured' })
let polling: ReturnType<typeof setInterval> | undefined

export function canRecordSpeech(provider: 'none' | 'browser' | 'self_hosted', state: SpeechReadiness['state']) {
  return provider !== 'self_hosted' || state === 'ready'
}

export async function refreshSpeechReadiness() {
  try { speechReadiness.value = await api<SpeechReadiness>('/api/speech/status') }
  catch { speechReadiness.value = { state: 'unavailable', reason: 'service_unavailable' } }
  return speechReadiness.value
}

export async function prepareSpeech() {
  speechReadiness.value = { state: 'checking' }
  try { speechReadiness.value = await api<SpeechReadiness>('/api/speech/prepare', { method: 'POST' }) }
  catch { speechReadiness.value = { state: 'unavailable', reason: 'service_unavailable' } }
  if (polling) clearInterval(polling)
  if (speechReadiness.value.state === 'checking' || speechReadiness.value.state === 'preparing') {
    polling = setInterval(async () => {
      await refreshSpeechReadiness()
      if (speechReadiness.value.state !== 'checking' && speechReadiness.value.state !== 'preparing') stopSpeechPolling()
    }, 2000)
  }
  return speechReadiness.value
}

export function stopSpeechPolling() { if (polling) clearInterval(polling); polling = undefined }
