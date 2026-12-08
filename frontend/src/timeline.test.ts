import { describe, expect, it } from 'vitest'
import { findTimelineContext, millisecondsUntilBoundary } from './timeline'

const segments = [
  { text: 'lead', start: 1, end: 2 },
  { text: 'next', start: 3, end: 4 },
  { text: 'tail', start: 5, end: 7 },
]

describe('findTimelineContext', () => {
  it('returns active subtitle and adjacent context from media time', () => {
    expect(findTimelineContext(3.5, segments)).toEqual({ previous: segments[0], current: segments[1], next: segments[2], index: 1 })
  })
  it('preserves lead-in and gaps with no active subtitle', () => {
    expect(findTimelineContext(0, segments).current).toBeUndefined()
    expect(findTimelineContext(2.5, segments)).toEqual({ previous: segments[0], current: undefined, next: segments[1], index: -1 })
  })
  it('uses end-exclusive timing at the audio tail', () => {
    expect(findTimelineContext(7, segments).current).toBeUndefined()
    expect(findTimelineContext(5, segments).current).toBe(segments[2])
  })
})

describe('millisecondsUntilBoundary', () => {
  it('uses playback rate to schedule an exact media boundary check', () => {
    expect(millisecondsUntilBoundary(4, 3, 2)).toBe(500)
    expect(millisecondsUntilBoundary(4, 5, 1)).toBe(0)
  })
})
