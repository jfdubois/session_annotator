export class ApiError extends Error {
  constructor(readonly status: number, message: string, readonly detail?: unknown) {
    super(message)
    this.name = 'ApiError'
  }
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(path, { credentials: 'same-origin', ...init })
  if (!response.ok) {
    let message = `Request failed (${response.status})`
    let detail: unknown
    try {
      const body = await response.json()
      detail = body.detail
      if (typeof body.detail === 'string') message = body.detail
      else if (body.detail && typeof body.detail.message === 'string') message = body.detail.message
    } catch { /* keep status message */ }
    throw new ApiError(response.status, message, detail)
  }
  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}

export type Segment = { text: string; start: number; end: number; speaker?: string; timestamp?: string }
export type Transcript = { format: 'segmented'; segments: Segment[]; text?: string }
export type Session = { id: string; name: string; media_duration: number; transcript: Transcript }
export type DefinitionInput = { name: string; description: string }
export type SpeakerColor = 'lime' | 'violet' | 'blue' | 'amber'
export type SpeakerDefinition = DefinitionInput & { id: string; created_at: string; updated_at: string; sort_order: number; color: SpeakerColor; active: boolean }
export type SessionSpeaker = DefinitionInput & { id: string; created_at: string; updated_at: string; session_id: string }
export type LabelDefinition = DefinitionInput & { id: string; created_at: string; updated_at: string }
export type SpeechProvider = 'self_hosted' | 'browser' | 'none'
export type UiLanguage = 'en' | 'fr-FR'
export type PlaybackPreference = { advance_on_assignment: boolean; speech_provider: SpeechProvider; ui_language: UiLanguage; speech_language: string }
export type SettingsResponse = { speakers: SpeakerDefinition[]; labels: LabelDefinition[]; speech_languages: string[]; playback: PlaybackPreference }
export type ReviewAnnotation = { segment_index: number; status: 'assigned' | 'irrelevant' | 'unknown' | 'unreviewed'; speaker_scope?: 'global' | 'session' | null; speaker_id?: string | null; label_ids: string[] }
export type ReviewProgress = { position: number; pending_segment_index?: number | null }
export type SegmentCorrection = { segment_index: number; text: string }
export type ReviewState = { annotations: ReviewAnnotation[]; corrections: SegmentCorrection[]; progress: ReviewProgress; annotation_revision: number; progress_revision: number; reviewed_count: number; total_segments: number }
export type AnnotationUpdate = { status: 'assigned' | 'irrelevant' | 'unknown' | 'unreviewed'; speaker_scope?: 'global' | 'session' | null; speaker_id?: string | null; label_ids: string[]; expected_annotation_revision: number }
export type ProgressUpdate = ReviewProgress & { expected_progress_revision: number }

export type SessionSummary = {
  id: string
  name: string
  created_at: string
  media_duration: number
  total_segments: number
  reviewed_count: number
  position: number
  pending_segment_index?: number | null
}

export async function downloadAnnotatedJson(sessionId: string, sessionName: string) {
  const response = await fetch(`/api/sessions/${sessionId}/export`, { credentials: 'same-origin' })
  if (!response.ok) {
    let message = `Download failed (${response.status})`
    try {
      const body = await response.json()
      if (typeof body.detail === 'string') message = body.detail
      else if (body.detail && typeof body.detail.message === 'string') message = body.detail.message
    } catch { /* retain status message */ }
    throw new ApiError(response.status, message)
  }
  const blob = await response.blob()
  const disposition = response.headers.get('Content-Disposition') ?? ''
  const filename = disposition.match(/filename="?([^";]+)"?/i)?.[1] ?? `${sessionName}-annotated.json`
  const href = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = href
  anchor.download = filename
  document.body.append(anchor)
  anchor.click()
  anchor.remove()
  window.setTimeout(() => URL.revokeObjectURL(href), 1000)
}

export async function downloadReadableText(sessionId: string, sessionName: string) {
  const response = await fetch(`/api/sessions/${sessionId}/export-text`, { credentials: 'same-origin' })
  if (!response.ok) {
    let message = `Download failed (${response.status})`
    try {
      const body = await response.json()
      if (typeof body.detail === 'string') message = body.detail
    } catch { /* retain status message */ }
    throw new ApiError(response.status, message)
  }
  const blob = await response.blob()
  const disposition = response.headers.get('Content-Disposition') ?? ''
  const filename = disposition.match(/filename="?([^";]+)"?/i)?.[1] ?? `${sessionName}-annotated.txt`
  const href = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = href
  anchor.download = filename
  document.body.append(anchor)
  anchor.click()
  anchor.remove()
  window.setTimeout(() => URL.revokeObjectURL(href), 1000)
}
