import { api } from './api'
import type { SpeechProvider } from './api'

type SpeechAlternative = { transcript: string }
type SpeechResultEvent = { results: ArrayLike<ArrayLike<SpeechAlternative>> }
type SpeechErrorEvent = { error: string }

interface BrowserRecognition {
  lang: string
  continuous: boolean
  interimResults: boolean
  maxAlternatives: number
  onresult: ((event: SpeechResultEvent) => void) | null
  onerror: ((event: SpeechErrorEvent) => void) | null
  onend: (() => void) | null
  start(): void
  stop(): void
  abort(): void
}

type BrowserRecognitionConstructor = new () => BrowserRecognition

declare global {
  interface Window {
    SpeechRecognition?: BrowserRecognitionConstructor
    webkitSpeechRecognition?: BrowserRecognitionConstructor
  }
}

export interface SpeechRecognizer {
  start(): Promise<void>
  stop(): Promise<string>
  cancel(): void
}

export class SpeechRecognitionCancelled extends Error {
  constructor() {
    super('Speech recognition was cancelled.')
    this.name = 'SpeechRecognitionCancelled'
  }
}

function microphoneError(error: unknown) {
  if (error instanceof DOMException && error.name === 'NotAllowedError') {
    return new Error('Microphone access was denied. Allow microphone access in your browser settings and try again.')
  }
  if (error instanceof DOMException && error.name === 'NotFoundError') {
    return new Error('No microphone is available on this device.')
  }
  if (!window.isSecureContext) {
    return new Error('Microphone access requires a secure HTTPS connection (localhost is also allowed).')
  }
  return new Error('Could not start the microphone. Check browser permissions and try again.')
}

function supportedMimeType() {
  if (typeof MediaRecorder === 'undefined') throw new Error('This browser cannot record audio for self-hosted recognition.')
  const choices = ['audio/webm;codecs=opus', 'audio/webm', 'audio/ogg;codecs=opus', 'audio/mp4']
  return choices.find(type => MediaRecorder.isTypeSupported(type))
}

class SelfHostedSpeechRecognizer implements SpeechRecognizer {
  private stream?: MediaStream
  private recorder?: MediaRecorder
  private chunks: Blob[] = []
  private cancelled = false
  private controller?: AbortController

  async start() {
    if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
      throw microphoneError(new Error('Secure microphone capture is unavailable.'))
    }
    const mimeType = supportedMimeType()
    if (!mimeType) throw new Error('This browser has no supported audio recording format.')
    try {
      this.stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      this.cancelled = false
      this.chunks = []
      this.recorder = new MediaRecorder(this.stream, { mimeType })
      this.recorder.ondataavailable = event => { if (event.data.size) this.chunks.push(event.data) }
      this.recorder.start()
    } catch (error) {
      this.stopTracks()
      throw microphoneError(error)
    }
  }

  stop() {
    const recorder = this.recorder
    if (!recorder || recorder.state === 'inactive') return Promise.reject(new Error('The microphone is not recording.'))
    this.controller = new AbortController()
    return new Promise<string>((resolve, reject) => {
      recorder.onerror = () => {
        this.stopTracks()
        reject(new Error('Audio recording failed. Try again.'))
      }
      recorder.onstop = async () => {
        this.stopTracks()
        if (this.cancelled) { this.chunks = []; reject(new SpeechRecognitionCancelled()); return }
        const type = recorder.mimeType || 'audio/webm'
        const blob = new Blob(this.chunks, { type })
        this.chunks = []
        if (!blob.size) { reject(new Error('The recording was empty. Try again.')); return }
        const extension = type.includes('ogg') ? 'ogg' : type.includes('mp4') ? 'mp4' : 'webm'
        const form = new FormData()
        form.append('audio', blob, `correction.${extension}`)
        try {
          const result = await api<{ text: string }>('/api/speech/transcribe', {
            method: 'POST', body: form, signal: this.controller?.signal,
          })
          if (this.cancelled) reject(new SpeechRecognitionCancelled())
          else resolve(result.text)
        } catch (error) {
          if (this.cancelled) reject(new SpeechRecognitionCancelled())
          else reject(error instanceof Error ? error : new Error('Speech recognition failed.'))
        }
      }
      try { recorder.stop() }
      catch (error) { this.stopTracks(); reject(error instanceof Error ? error : new Error('Could not stop the recording.')) }
    })
  }

  cancel() {
    this.cancelled = true
    this.controller?.abort()
    if (this.recorder && this.recorder.state !== 'inactive') {
      try { this.recorder.stop() } catch { /* release the stream even if the recorder has already stopped */ }
    }
    this.chunks = []
    this.stopTracks()
  }

  private stopTracks() {
    this.stream?.getTracks().forEach(track => track.stop())
    this.stream = undefined
  }
}

function browserError(code: string) {
  if (code === 'not-allowed' || code === 'service-not-allowed') return new Error('Browser speech recognition is blocked. Allow microphone access or select self-hosted recognition.')
  if (code === 'no-speech') return new Error('No speech was recognized. Try recording again.')
  if (code === 'network') return new Error('The browser speech service could not be reached.')
  return new Error(`Browser speech recognition failed (${code}).`)
}

class BrowserSpeechRecognizer implements SpeechRecognizer {
  private recognition?: BrowserRecognition
  private result = ''
  private error?: Error
  private ended = false
  private cancelled = false
  private completion?: { resolve: (value: string) => void; reject: (reason: Error) => void }

  async start() {
    if (!window.isSecureContext) throw microphoneError(new Error('Secure microphone capture is unavailable.'))
    const Recognition = window.SpeechRecognition ?? window.webkitSpeechRecognition
    if (!Recognition) throw new Error('Browser speech recognition is unavailable here. Select self-hosted recognition or type the correction.')
    this.result = ''
    this.error = undefined
    this.ended = false
    this.cancelled = false
    const recognition = new Recognition()
    recognition.lang = 'en-US'
    recognition.continuous = false
    recognition.interimResults = false
    recognition.maxAlternatives = 1
    recognition.onresult = event => { this.result = event.results[0]?.[0]?.transcript?.trim() ?? '' }
    recognition.onerror = event => { this.error = browserError(event.error) }
    recognition.onend = () => {
      this.ended = true
      if (this.cancelled) this.completion?.reject(new SpeechRecognitionCancelled())
      else if (this.error) this.completion?.reject(this.error)
      else if (this.result) this.completion?.resolve(this.result)
      else this.completion?.reject(new Error('No speech was recognized. Try recording again.'))
      this.completion = undefined
    }
    this.recognition = recognition
    try { recognition.start() }
    catch (error) { this.recognition = undefined; throw error instanceof Error ? error : new Error('Browser speech recognition could not start.') }
  }

  stop() {
    if (!this.recognition) return Promise.reject(new Error('Browser speech recognition is not active.'))
    if (this.ended) return this.error ? Promise.reject(this.error) : this.result ? Promise.resolve(this.result) : Promise.reject(new Error('No speech was recognized. Try recording again.'))
    return new Promise<string>((resolve, reject) => {
      this.completion = { resolve, reject }
      try { this.recognition?.stop() }
      catch (error) { reject(error instanceof Error ? error : new Error('Could not stop browser speech recognition.')) }
    })
  }

  cancel() {
    this.cancelled = true
    this.recognition?.abort()
    this.completion?.reject(new SpeechRecognitionCancelled())
    this.completion = undefined
    this.recognition = undefined
  }
}

export function createSpeechRecognizer(provider: SpeechProvider): SpeechRecognizer {
  return provider === 'browser' ? new BrowserSpeechRecognizer() : new SelfHostedSpeechRecognizer()
}
