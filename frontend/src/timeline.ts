import type { Segment } from './api'

export type TimelineContext = { previous?: Segment; current?: Segment; next?: Segment; index: number }

export function findTimelineContext(time: number, segments: Segment[]): TimelineContext {
  let low = 0
  let high = segments.length
  while (low < high) {
    const middle = (low + high) >>> 1
    if (segments[middle].start <= time) low = middle + 1
    else high = middle
  }
  const candidate = low - 1
  const active = candidate >= 0 && time < segments[candidate].end ? candidate : -1
  if (active >= 0) {
    return { previous: segments[active - 1], current: segments[active], next: segments[active + 1], index: active }
  }
  return { previous: candidate >= 0 ? segments[candidate] : undefined, current: undefined, next: segments[candidate + 1], index: -1 }
}

export function formatTime(seconds: number): string {
  const safe = Math.max(0, Math.floor(Number.isFinite(seconds) ? seconds : 0))
  const hours = Math.floor(safe / 3600)
  const minutes = Math.floor((safe % 3600) / 60)
  const secs = safe % 60
  return [hours, minutes, secs].map(value => String(value).padStart(2, '0')).join(':')
}

export function millisecondsUntilBoundary(end: number, mediaTime: number, playbackRate: number): number {
  const rate = Number.isFinite(playbackRate) && playbackRate > 0 ? playbackRate : 1
  return Math.max(0, (end - mediaTime) / rate * 1000)
}
