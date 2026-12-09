import { api } from './api'
import type { SpeechProvider } from './api'
import { i18n } from './i18n'

function message(key: string) { return i18n.global.t(`speech.${key}`) }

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
    super(message('cancelled'))
    this.name = 'SpeechRecognitionCancelled'
  }
}

function microphoneError(error: unknown) {
  if (error instanceof DOMException && error.name === 'NotAllowedError') {
    return new Error(message('denied'))
  }
  if (error instanceof DOMException && error.name === 'NotFoundError') {
    return new Error(message('noMicrophone'))
  }
  if (!window.isSecureContext) {
    return new Error(message('secureContext'))
  }
  return new Error(message('micStart'))
}

function supportedMimeType() {
  if (typeof MediaRecorder === 'undefined') throw new Error(message('noRecorder'))
  const choices = ['audio/webm;codecs=opus', 'audio/webm', 'audio/ogg;codecs=opus', 'audio/mp4']
  return choices.find(type => MediaRecorder.isTypeSupported(type))
}

class SelfHostedSpeechRecognizer implements SpeechRecognizer {
  constructor(private readonly language: string) {}
  private stream?: MediaStream
  private recorder?: MediaRecorder
  private chunks: Blob[] = []
  private cancelled = false
  private controller?: AbortController

  async start() {
    if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
      throw microphoneError(new Error(message('captureUnavailable')))
    }
    const mimeType = supportedMimeType()
    if (!mimeType) throw new Error(message('noAudioFormat'))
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
    if (!recorder || recorder.state === 'inactive') return Promise.reject(new Error(message('notRecording')))
    this.controller = new AbortController()
    return new Promise<string>((resolve, reject) => {
      recorder.onerror = () => {
        this.stopTracks()
        reject(new Error(message('recordingFailed')))
      }
      recorder.onstop = async () => {
        this.stopTracks()
        if (this.cancelled) { this.chunks = []; reject(new SpeechRecognitionCancelled()); return }
        const type = recorder.mimeType || 'audio/webm'
        const blob = new Blob(this.chunks, { type })
        this.chunks = []
        if (!blob.size) { reject(new Error(message('emptyRecording'))); return }
        const extension = type.includes('ogg') ? 'ogg' : type.includes('mp4') ? 'mp4' : 'webm'
        const form = new FormData()
        form.append('audio', blob, `correction.${extension}`)
        form.append('language', this.language)
        try {
          const result = await api<{ text: string }>('/api/speech/transcribe', {
            method: 'POST', body: form, signal: this.controller?.signal,
          })
          if (this.cancelled) reject(new SpeechRecognitionCancelled())
          else resolve(result.text)
        } catch (error) {
          if (this.cancelled) reject(new SpeechRecognitionCancelled())
          else reject(error instanceof Error ? error : new Error(message('speechFailed')))
        }
      }
      try { recorder.stop() }
      catch (error) { this.stopTracks(); reject(error instanceof Error ? error : new Error(message('stopFailed'))) }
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
  if (code === 'not-allowed' || code === 'service-not-allowed') return new Error(message('blocked'))
  if (code === 'no-speech') return new Error(message('noSpeech'))
  if (code === 'network') return new Error(message('serviceUnreachable'))
  return new Error(i18n.global.t('speech.browserFailed', { code }))
}

class BrowserSpeechRecognizer implements SpeechRecognizer {
  constructor(private readonly language: string) {}
  private recognition?: BrowserRecognition
  private result = ''
  private error?: Error
  private ended = false
  private cancelled = false
  private completion?: { resolve: (value: string) => void; reject: (reason: Error) => void }

  async start() {
    if (!window.isSecureContext) throw microphoneError(new Error(message('captureUnavailable')))
    const Recognition = window.SpeechRecognition ?? window.webkitSpeechRecognition
    if (!Recognition) throw new Error(message('browserUnavailable'))
    this.result = ''
    this.error = undefined
    this.ended = false
    this.cancelled = false
    const recognition = new Recognition()
    recognition.lang = browserSpeechLocale(this.language)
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
      else this.completion?.reject(new Error(message('noSpeech')))
      this.completion = undefined
    }
    this.recognition = recognition
    try { recognition.start() }
    catch (error) { this.recognition = undefined; throw error instanceof Error ? error : new Error(message('browserStartFailed')) }
  }

  stop() {
    if (!this.recognition) return Promise.reject(new Error(message('browserInactive')))
    if (this.ended) return this.error ? Promise.reject(this.error) : this.result ? Promise.resolve(this.result) : Promise.reject(new Error(message('noSpeech')))
    return new Promise<string>((resolve, reject) => {
      this.completion = { resolve, reject }
      try { this.recognition?.stop() }
      catch (error) { reject(error instanceof Error ? error : new Error(message('browserStopFailed'))) }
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

export function browserSpeechLocale(language: string) {
  if (language === 'en') return 'en-US'
  if (language === 'fr') return 'fr-FR'
  try { return Intl.getCanonicalLocales(language)[0] ?? 'en-US' } catch { return 'en-US' }
}

export function createSpeechRecognizer(provider: SpeechProvider, language = 'en'): SpeechRecognizer {
  return provider === 'browser' ? new BrowserSpeechRecognizer(language) : new SelfHostedSpeechRecognizer(language)
}
