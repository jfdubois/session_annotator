import { describe, expect, it } from 'vitest'
import { createSessionMachine, PlaybackMachine } from './playback-machine'

const lines = [
  { text: 'known', start: 1, end: 2 },
  { text: 'needs tag', start: 3, end: 4 },
  { text: 'later', start: 5, end: 6 },
]
const id = (index: number) => `session:${index}`
const machineForFixture = () => new PlaybackMachine(lines, new Set([0]))

describe('PlaybackMachine', () => {
  it('starts and continues across reviewed lines', () => {
    const machine = new PlaybackMachine(lines, new Set([0, 1, 2]))
    machine.start()
    expect(machine.state).toBe('PLAYING')
    machine.checkBoundary(2.01)
    expect(machine.state).toBe('PLAYING')
    expect(machine.annotationTarget).toBeUndefined()
  })
  it('does not treat an imported source diarization label as human review', () => {
    const sourceLabelled = [{ text: 'line', start: 1, end: 2, speaker: 'speaker_0' }]
    const machine = createSessionMachine(sourceLabelled, 'session')
    machine.start(); machine.checkBoundary(2)
    expect(machine.state).toBe('WAITING_FOR_ANNOTATION')
    expect(machine.annotationTarget).toBe(id(0))
  })
  it('gates at the unreviewed segment end and freezes its identity', () => {
    const machine = machineForFixture()
    machine.start(); machine.checkBoundary(4)
    expect(machine.state).toBe('WAITING_FOR_ANNOTATION')
    expect(machine.annotationTarget).toBe(id(1))
    expect(machine.resumeAt).toBe(4)
  })
  it('keeps the target while recovering an overshoot', () => {
    const machine = machineForFixture()
    machine.start(); machine.checkBoundary(4.3)
    expect(machine.annotationTarget).toBe(id(1))
    expect(machine.resumeAt).toBe(4)
    expect(machine.lastOvershootMs).toBe(300)
  })
  it('assigns the current line during speech without pausing it', () => {
    const machine = machineForFixture()
    machine.start()
    const result = machine.assign('Mira', 3.5)
    expect(result).toEqual({ assigned: id(1), resumeAt: undefined })
    expect(machine.state).toBe('PLAYING')
    expect(machine.annotationTarget).toBeUndefined()
  })
  it('resumes once from the gate boundary after assignment', () => {
    const machine = machineForFixture()
    machine.start(); machine.checkBoundary(4)
    expect(machine.assign('Mira', 4)).toEqual({ assigned: id(1), resumeAt: 4 })
    expect(machine.state).toBe('PLAYING')
    expect(machine.assign('Mira', 4)).toEqual({ assigned: undefined, resumeAt: undefined })
  })
  it('does not resume after a manual pause and assignment', () => {
    const machine = machineForFixture()
    machine.start(); machine.manualPause()
    expect(machine.state).toBe('MANUAL_PAUSED')
    machine.assign('Mira', 3.5)
    expect(machine.state).toBe('MANUAL_PAUSED')
    expect(machine.annotationTarget).toBeUndefined()
  })
  it('does not gate a segment the user seeks past, but gates one entered by seek', () => {
    const machine = machineForFixture()
    machine.start(); machine.seek(4.5); machine.checkBoundary(4.9)
    expect(machine.state).toBe('PLAYING')
    machine.seek(5.4); machine.checkBoundary(6)
    expect(machine.annotationTarget).toBe(id(2))
    expect(machine.state).toBe('WAITING_FOR_ANNOTATION')
  })
  it('retries a rejected play without dropping a frozen target', () => {
    const machine = machineForFixture()
    machine.start(); machine.checkBoundary(4); machine.playRejected()
    expect(machine.state).toBe('WAITING_FOR_ANNOTATION')
    expect(machine.annotationTarget).toBe(id(1))
    expect(machine.resumeAvailable).toBe(true)
  })
  it('offers explicit resume when automatic resume after assignment is rejected', () => {
    const machine = machineForFixture()
    machine.start(); machine.checkBoundary(4); machine.assign('Mira', 4); machine.playRejected()
    expect(machine.state).toBe('MANUAL_PAUSED')
    expect(machine.resumeAvailable).toBe(true)
    expect(machine.annotations.get(id(1))).toBe('Mira')
  })
  it('assigns the frozen target if the boundary and tap race', () => {
    const machine = machineForFixture()
    machine.start()
    const assignment = machine.assign('Mira', 4)
    expect(assignment).toEqual({ assigned: id(1), resumeAt: 4 })
    expect(machine.annotations.get(id(1))).toBe('Mira')
  })
  it('applies a tag to the displayed stable segment across a contiguous boundary', () => {
    const adjacent = [{ text: 'first', start: 1, end: 2 }, { text: 'second', start: 2, end: 2.1 }]
    const machine = new PlaybackMachine(adjacent)
    machine.start()
    expect(machine.assign('Mira', 2, id(0)).assigned).toBe(id(0))
    expect(machine.annotations.get(id(1))).toBeUndefined()
    machine.checkBoundary(2.1)
    expect(machine.annotationTarget).toBe(id(1))
  })
  it('does not treat a repeated tap as a tag for the next segment', () => {
    const adjacent = [{ text: 'first', start: 1, end: 2 }, { text: 'second', start: 2, end: 2.1 }]
    const machine = new PlaybackMachine(adjacent)
    machine.start(); machine.assign('Mira', 2, id(0))
    expect(machine.assign('Mira', 2.01, id(0))).toEqual({})
    expect(machine.annotations.get(id(1))).toBeUndefined()
  })
  it('keeps playing through the audio tail until media completion', () => {
    const machine = new PlaybackMachine(lines, new Set([0, 1, 2]))
    machine.start(); machine.checkBoundary(10)
    expect(machine.state).toBe('PLAYING')
    machine.finish()
    expect(machine.state).toBe('FINISHED')
  })
  it('preserves a final line target if media ends at its boundary', () => {
    const machine = new PlaybackMachine([{ text: 'last', start: 1, end: 2 }])
    machine.start(); machine.checkBoundary(2); machine.finish()
    expect(machine.state).toBe('WAITING_FOR_ANNOTATION')
    expect(machine.annotationTarget).toBe('session:0')
  })
  it('replays the frozen line instead of resolving from a boundary time', () => {
    const adjacent = [{ text: 'first', start: 1, end: 2 }, { text: 'second', start: 2, end: 2.1 }]
    const machine = new PlaybackMachine(adjacent)
    machine.start(); machine.checkBoundary(2)
    expect(machine.replaySegment(2)?.index).toBe(0)
    expect(machine.replaySegment(2)?.start).toBe(1)
  })
})
