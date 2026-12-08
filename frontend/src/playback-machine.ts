import type { Segment } from './api'
import { findTimelineContext } from './timeline'

export type PlaybackState = 'READY' | 'PLAYING' | 'WAITING_FOR_ANNOTATION' | 'MANUAL_PAUSED' | 'FINISHED'
export type Assignment = { assigned?: string; resumeAt?: number; advanceTo?: number }
export type PersistedAnnotation = { segment_index: number; status: 'assigned' | 'irrelevant' | 'unknown' | 'unreviewed'; speaker_scope?: 'global' | 'session' | null; speaker_id?: string | null; label_ids: string[] }

export class PlaybackMachine {
  state: PlaybackState = 'READY'
  annotationTarget?: string
  targetIndex?: number
  resumeAt?: number
  resumeAvailable = false
  lastOvershootMs = 0
  annotations = new Map<string, string>()
  labels = new Map<string, string[]>()
  private cursor = 0

  constructor(readonly segments: Segment[], reviewed = new Set<number>(), readonly sessionId = 'session') {
    segments.forEach((_segment, index) => { if (reviewed.has(index)) this.annotations.set(this.key(index), 'reviewed') })
  }

  private key(index: number) { return `${this.sessionId}:${index}` }
  private reviewed(index: number) {
    const status = this.annotations.get(this.key(index))
    return status !== undefined && status !== 'unreviewed'
  }
  nextUnreviewedIndex() { return this.segments.findIndex((_, index) => index >= this.cursor && !this.reviewed(index)) }

  nextUnreviewedFrom(time: number) {
    const contextIndex = findTimelineContext(time, this.segments).index
    const start = contextIndex >= 0 ? contextIndex : Math.max(0, this.segments.findIndex(segment => segment.start >= time))
    const normalizedStart = start < 0 ? 0 : start
    for (let offset = 0; offset < this.segments.length; offset++) {
      const index = (normalizedStart + offset) % this.segments.length
      if (!this.reviewed(index)) return index
    }
    return -1
  }

  restore(annotations: PersistedAnnotation[], position: number, pendingIndex?: number | null, correctedIndices: number[] = []) {
    this.loadAnnotations(annotations)
    this.cursor = this.segments.findIndex(segment => segment.end > position)
    if (this.cursor < 0) this.cursor = this.segments.length
    if (pendingIndex !== null && pendingIndex !== undefined && this.segments[pendingIndex] && (!this.reviewed(pendingIndex) || correctedIndices.includes(pendingIndex))) {
      this.state = 'WAITING_FOR_ANNOTATION'
      this.targetIndex = pendingIndex
      this.annotationTarget = this.key(pendingIndex)
      this.resumeAt = this.segments[pendingIndex].end
    } else {
      this.state = 'READY'
      this.targetIndex = undefined
      this.annotationTarget = undefined
      this.resumeAt = undefined
    }
  }

  holdForCorrection(index: number) {
    if (!this.segments[index]) return
    this.state = 'WAITING_FOR_ANNOTATION'
    this.targetIndex = index
    this.annotationTarget = this.key(index)
    this.resumeAt = this.segments[index].end
    this.cursor = index
  }

  loadAnnotations(annotations: PersistedAnnotation[]) {
    this.annotations.clear()
    this.labels.clear()
    for (const annotation of annotations) {
      const key = this.key(annotation.segment_index)
      this.annotations.set(key, annotation.status === 'assigned'
        ? `${annotation.speaker_scope}:${annotation.speaker_id}`
        : annotation.status)
      this.labels.set(key, [...annotation.label_ids])
    }
  }

  start() { this.state = 'PLAYING'; this.resumeAvailable = false }

  manualPause() {
    if (this.state === 'PLAYING') this.state = 'MANUAL_PAUSED'
  }

  seek(time: number) {
    let index = 0
    while (index < this.segments.length && this.segments[index].end <= time) index++
    this.cursor = index
    if (this.state === 'WAITING_FOR_ANNOTATION' || this.state === 'FINISHED') {
      this.state = 'MANUAL_PAUSED'
      this.annotationTarget = undefined
      this.targetIndex = undefined
      this.resumeAt = undefined
    }
  }

  checkBoundary(time: number): number | undefined {
    if (this.state !== 'PLAYING') return undefined
    for (let index = this.cursor; index < this.segments.length; index++) {
      const segment = this.segments[index]
      if (segment.end > time) break
      if (this.reviewed(index)) { this.cursor = index + 1; continue }
      this.state = 'WAITING_FOR_ANNOTATION'
      this.targetIndex = index
      this.annotationTarget = this.key(index)
      this.resumeAt = segment.end
      this.lastOvershootMs = Math.max(0, Math.round((time - segment.end) * 1000))
      return segment.end
    }
    return undefined
  }

  private resolveIndex(time: number, presentedId?: string): number | undefined {
    let presentedIndex: number | undefined
    if (presentedId) {
      const prefix = `${this.sessionId}:`
      if (!presentedId.startsWith(prefix)) return undefined
      const parsed = Number(presentedId.slice(prefix.length))
      if (!Number.isInteger(parsed) || parsed < 0 || parsed >= this.segments.length) return undefined
      presentedIndex = parsed
      if (this.state === 'PLAYING' && this.targetIndex !== presentedIndex && this.reviewed(presentedIndex) && this.segments[presentedIndex].end <= time) return undefined
    }
    if (this.state === 'WAITING_FOR_ANNOTATION') {
      if (presentedIndex !== undefined && presentedIndex !== this.targetIndex) return undefined
      return this.targetIndex
    }
    if (presentedIndex !== undefined) return presentedIndex
    if (this.state === 'PLAYING') this.checkBoundary(time)
    if (this.targetIndex !== undefined) return this.targetIndex
    const active = findTimelineContext(time, this.segments).index
    return active >= 0 ? active : undefined
  }

  private recordReview(status: 'assigned' | 'irrelevant' | 'unknown' | 'unreviewed', time: number, presentedId?: string, speaker?: string, labelIds: string[] = [], advanceOnAssignment = false): Assignment {
    const wasPlaying = this.state === 'PLAYING'
    const index = this.resolveIndex(time, presentedId)
    if (index === undefined) {
      return {}
    }
    const assigned = this.key(index)
    if (status === 'unreviewed') {
      this.annotations.delete(assigned)
      this.labels.delete(assigned)
    } else {
      this.annotations.set(assigned, status === 'assigned' ? speaker ?? '' : status)
      this.labels.set(assigned, [...labelIds])
    }
    if (status !== 'unreviewed' && this.state === 'WAITING_FOR_ANNOTATION' && this.targetIndex === index) {
      const resumeAt = this.resumeAt
      this.state = 'PLAYING'
      this.targetIndex = undefined
      this.annotationTarget = undefined
      this.resumeAt = undefined
      this.resumeAvailable = false
      this.cursor = index + 1
      return { assigned, resumeAt }
    }
    if (status === 'assigned' && wasPlaying && advanceOnAssignment) {
      const next = this.segments[index + 1]
      this.cursor = index + 1
      return next ? { assigned, advanceTo: next.start } : { assigned }
    }
    return { assigned }
  }

  assign(speaker: string, time: number, presentedId?: string, labelIds: string[] = [], advanceOnAssignment = false): Assignment {
    return this.recordReview('assigned', time, presentedId, speaker, labelIds, advanceOnAssignment)
  }

  markReviewed(status: 'irrelevant' | 'unknown', time: number, presentedId?: string): Assignment {
    return this.recordReview(status, time, presentedId)
  }

  clearAnnotation(time: number, presentedId?: string): Assignment {
    return this.recordReview('unreviewed', time, presentedId)
  }

  replaySegment(time: number): { index: number; start: number } | undefined {
    const context = findTimelineContext(time, this.segments)
    const index = this.targetIndex ?? (context.index >= 0 ? context.index : context.previous ? this.segments.indexOf(context.previous) : -1)
    if (index < 0 || index >= this.segments.length) return undefined
    return { index, start: this.segments[index].start }
  }

  finish() {
    if (this.state !== 'WAITING_FOR_ANNOTATION') this.state = 'FINISHED'
  }

  playRejected() {
    this.resumeAvailable = true
    if (this.state === 'PLAYING') this.state = 'MANUAL_PAUSED'
  }

  resumeSucceeded() {
    this.resumeAvailable = false
    if (this.state === 'MANUAL_PAUSED' || this.state === 'READY') this.state = 'PLAYING'
  }
}

export function createSessionMachine(segments: Segment[], sessionId: string) {
  return new PlaybackMachine(segments, new Set(), sessionId)
}
