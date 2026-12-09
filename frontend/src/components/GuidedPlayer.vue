<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { api, ApiError } from '../api'
import type { DefinitionInput, ReviewState, Session, SessionSpeaker, SpeakerDefinition, SpeechProvider } from '../api'
import { formatTime, findTimelineContext, millisecondsUntilBoundary } from '../timeline'
import { createSessionMachine } from '../playback-machine'
import { createSpeechRecognizer, SpeechRecognitionCancelled } from '../speech-recognition'
import { canRecordSpeech, prepareSpeech, refreshSpeechReadiness, speechReadiness, stopSpeechPolling } from '../speech-readiness'
import { speechErrorMessageKey } from '../speech-errors'
import TranscriptPanel from './TranscriptPanel.vue'
import SpeakerPalette from './SpeakerPalette.vue'

const props = defineProps<{ session: Session }>()
const { t } = useI18n()
defineEmits<{ back: [] }>()
const audio = ref<HTMLAudioElement>()
const currentTime = ref(0)
const duration = ref(props.session.media_duration)
const speed = ref(1)
const speakers = ref<{ id: string; scope: 'global' | 'session'; name: string; description: string }[]>([])
const advanceOnAssignment = ref(false)
type PersistentChoice = { status: 'assigned'; speaker: { id: string; scope: 'global' | 'session' } } | { status: 'irrelevant' }
const persistentMode = ref(false)
const persistentChoice = ref<PersistentChoice>()
const notice = ref('')
const ready = ref(false)
const busy = ref(false)
const retrySpeaker = ref<{ id: string; scope: 'global' | 'session'; name: string }>()
const draftToken = ref(0)
const saveState = ref('Saved')
const reviewedCount = ref(0)
const annotationRevision = ref(0)
const progressRevision = ref(0)
const corrections = ref(new Map<number, string>())
const speechProvider = ref<SpeechProvider>('none')
const speechLanguage = ref('en')
const correctionMode = ref<'idle' | 'listening' | 'transcribing' | 'draft' | 'error'>('idle')
const correctionDraft = ref('')
const correctionError = ref('')
const correctionIndex = ref<number>()
const showOriginal = ref(false)
let recognizer: ReturnType<typeof createSpeechRecognizer> | undefined
const machine = reactive(createSessionMachine(props.session.transcript.segments, props.session.id))
const context = computed(() => findTimelineContext(currentTime.value, props.session.transcript.segments))
const targetSegment = computed(() => machine.targetIndex === undefined ? undefined : props.session.transcript.segments[machine.targetIndex])
const displayedIndex = computed(() => machine.targetIndex ?? context.value.index)
const correctedGate = computed(() => machine.state === 'WAITING_FOR_ANNOTATION' && machine.targetIndex !== undefined && corrections.value.has(machine.targetIndex))
const persistentChoiceName = computed(() => {
  const choice = persistentChoice.value
  if (choice?.status === 'irrelevant') return t('speakers.irrelevant')
  if (choice?.status === 'assigned') return speakers.value.find(item => item.id === choice.speaker.id && item.scope === choice.speaker.scope)?.name
  return undefined
})
const previousSegment = computed(() => machine.targetIndex === undefined ? context.value.previous : props.session.transcript.segments[machine.targetIndex - 1])
const nextSegment = computed(() => machine.targetIndex === undefined ? context.value.next : props.session.transcript.segments[machine.targetIndex + 1])
const assignmentTargetId = computed(() => machine.annotationTarget ?? (context.value.index >= 0 ? `${props.session.id}:${context.value.index}` : undefined))
const percentage = computed(() => duration.value ? currentTime.value / duration.value * 100 : 0)
let timer: ReturnType<typeof setTimeout> | undefined
let progressTimer: ReturnType<typeof setTimeout> | undefined
let gatePause = false
let lastProgressWrite = 0
let progressSaving = false
let queuedForcedProgressSave = false

function applyReviewState(state: ReviewState) {
  annotationRevision.value = state.annotation_revision
  progressRevision.value = state.progress_revision
  reviewedCount.value = state.reviewed_count
  corrections.value = new Map(state.corrections.map(item => [item.segment_index, item.text]))
  machine.restore(state.annotations, state.progress.position, state.progress.pending_segment_index, [...corrections.value.keys()])
  currentTime.value = state.progress.position
  if (audio.value) audio.value.currentTime = Math.min(state.progress.position, duration.value)
  if (machine.state === 'WAITING_FOR_ANNOTATION' && audio.value) audio.value.currentTime = machine.resumeAt ?? audio.value.currentTime
}
async function reloadState() {
  clearPersistentMode()
  const state = await api<ReviewState>(`/api/sessions/${props.session.id}/review-state`)
  applyReviewState(state)
  return state
}
async function initialize() {
  try {
    const [settings, sessionSpeakers, state] = await Promise.all([
      api<{ speakers: SpeakerDefinition[]; playback: { advance_on_assignment: boolean; speech_provider: SpeechProvider; speech_language: string } }>('/api/settings'),
      api<{ speakers: SessionSpeaker[] }>(`/api/sessions/${props.session.id}/speakers`),
      api<ReviewState>(`/api/sessions/${props.session.id}/review-state`),
    ])
    speakers.value = [
      ...settings.speakers.filter(item => item.active).map(item => ({ ...item, scope: 'global' as const })),
      ...sessionSpeakers.speakers.map(item => ({ ...item, color: 'lime', scope: 'session' as const })),
    ]
    advanceOnAssignment.value = settings.playback.advance_on_assignment
    speechProvider.value = settings.playback.speech_provider
    speechLanguage.value = settings.playback.speech_language
    if (speechProvider.value === 'self_hosted') void prepareSpeech()
    else void refreshSpeechReadiness()
    applyReviewState(state)
    ready.value = true
  } catch {
    notice.value = t('player.couldNotLoad')
  }
}
function clearTimer() { if (timer) clearTimeout(timer); timer = undefined }
function nextUnreviewed() { return machine.nextUnreviewedIndex() < 0 ? undefined : props.session.transcript.segments[machine.nextUnreviewedIndex()] }
function scheduleBoundary() {
  clearTimer()
  if (!ready.value || machine.state !== 'PLAYING' || !audio.value) return
  const line = nextUnreviewed()
  if (!line) return
  const delay = millisecondsUntilBoundary(line.end, audio.value.currentTime, audio.value.playbackRate)
  timer = setTimeout(() => { checkBoundary(); if (machine.state === 'PLAYING') scheduleBoundary() }, delay)
}
function sync() {
  if (!audio.value) return
  currentTime.value = audio.value.currentTime
  checkBoundary()
  if (Date.now() - lastProgressWrite >= 3000) queueProgress()
}
function checkBoundary() {
  if (!audio.value || machine.state !== 'PLAYING') return
  const boundary = machine.checkBoundary(audio.value.currentTime)
  if (boundary !== undefined) {
    clearTimer()
    gatePause = true
    audio.value.pause()
    if (audio.value.currentTime > boundary) audio.value.currentTime = boundary
    currentTime.value = boundary
    void saveProgress(true)
    if (persistentMode.value && persistentChoice.value && machine.targetIndex !== undefined) {
      void applyPersistentTarget(machine.targetIndex, persistentChoice.value)
    }
    return
  }
  scheduleBoundary()
}
async function saveProgress(force = false) {
  if (!ready.value || !audio.value) return
  if (progressSaving) { if (force) queuedForcedProgressSave = true; return }
  if (!force && Date.now() - lastProgressWrite < 3000) return
  progressSaving = true
  lastProgressWrite = Date.now()
  saveState.value = 'Saving…'
  try {
    const result = await api<ReviewState>(`/api/sessions/${props.session.id}/progress`, {
      method: 'PUT', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ position: audio.value.currentTime, pending_segment_index: machine.targetIndex ?? null, expected_progress_revision: progressRevision.value }),
    })
    progressRevision.value = result.progress_revision
    saveState.value = 'Saved'
  } catch (error) {
    if (error instanceof ApiError && error.status === 409) {
      clearTimer()
      audio.value.pause()
      machine.manualPause()
      try { await reloadState(); notice.value = t('player.updatedElsewhere') }
      catch { notice.value = t('player.changedElsewhere') }
    } else saveState.value = t('player.couldNotSave')
  } finally {
    progressSaving = false
    if (queuedForcedProgressSave) { queuedForcedProgressSave = false; void saveProgress(true) }
  }
}
function queueProgress() {
  if (progressTimer) return
  progressTimer = setTimeout(() => { progressTimer = undefined; void saveProgress() }, 3000)
}
function handlePlay() { machine.resumeSucceeded(); notice.value = ''; scheduleBoundary() }
function handlePause() {
  clearTimer()
  if (gatePause) { gatePause = false; return }
  clearPersistentMode()
  if (machine.state === 'PLAYING' && audio.value) {
    const boundary = machine.checkBoundary(audio.value.currentTime)
    if (boundary !== undefined) {
      if (audio.value.currentTime > boundary) audio.value.currentTime = boundary
      currentTime.value = boundary
      return
    }
    machine.manualPause()
    void saveProgress(true)
  }
}
function handleVisibility() {
  if (document.visibilityState === 'visible') { if (audio.value) currentTime.value = audio.value.currentTime }
  else { clearPersistentMode(); if (machine.state === 'PLAYING') pause(); void saveProgress(true) }
}
function start(fromReplay = false) {
  if (!ready.value || !audio.value) return
  if (machine.state === 'WAITING_FOR_ANNOTATION' || (machine.state === 'FINISHED' && !fromReplay)) return
  machine.start()
  audio.value.play().then(() => { machine.resumeSucceeded(); scheduleBoundary() }).catch(() => { clearPersistentMode(); machine.playRejected(); notice.value = t('player.playbackStartFailed') })
}
function pause() { clearPersistentMode(); machine.manualPause(); audio.value?.pause(); void saveProgress(true) }
function toggle() { if (machine.state === 'PLAYING') pause(); else start() }
function annotationPayload(status: 'assigned' | 'irrelevant' | 'unknown' | 'unreviewed', speaker?: { id: string; scope: 'global' | 'session' }) {
  return { status, speaker_scope: speaker?.scope, speaker_id: speaker?.id, label_ids: [], expected_annotation_revision: annotationRevision.value }
}
async function commitAnnotation(index: number, payload: ReturnType<typeof annotationPayload>, successMessage: string, advance = false, remember?: PersistentChoice | null) {
  busy.value = true
  try {
    const state = await api<ReviewState>(`/api/sessions/${props.session.id}/annotations/${index}`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) })
    if (remember !== undefined) persistentChoice.value = remember ?? undefined
    annotationRevision.value = state.annotation_revision
    progressRevision.value = state.progress_revision
    reviewedCount.value = state.reviewed_count
    machine.loadAnnotations(state.annotations)
    const segmentId = `${props.session.id}:${index}`
    let result = { assigned: segmentId } as ReturnType<typeof machine.assign>
    if (payload.status === 'assigned') result = machine.assign(`${payload.speaker_scope}:${payload.speaker_id}`, audio.value?.currentTime ?? currentTime.value, segmentId, payload.label_ids, advance)
    else if (payload.status === 'irrelevant' || payload.status === 'unknown') result = machine.markReviewed(payload.status, audio.value?.currentTime ?? currentTime.value, segmentId)
    else result = machine.clearAnnotation(audio.value?.currentTime ?? currentTime.value, segmentId)
    if (result.resumeAt !== undefined && audio.value) {
      audio.value.currentTime = Math.min(result.resumeAt, duration.value)
      currentTime.value = audio.value.currentTime
      if (result.resumeAt >= duration.value) { machine.finish(); notice.value = t('player.sessionFinished', { message: successMessage }) }
      else { notice.value = successMessage; start() }
    } else if (result.advanceTo !== undefined && audio.value) {
      audio.value.currentTime = result.advanceTo
      currentTime.value = result.advanceTo
      notice.value = successMessage
    } else notice.value = successMessage
    saveState.value = 'Saved'
    void saveProgress(true)
  } catch (error) {
    if (error instanceof ApiError && error.status === 409) {
      try { await reloadState(); notice.value = t('player.changedLine') }
      catch { notice.value = t('player.annotationConflict') }
    } else { saveState.value = t('player.couldNotSave'); notice.value = t('player.couldNotSaveAnnotation') }
  } finally { busy.value = false }
}
async function applyPersistentTarget(index: number, choice: PersistentChoice) {
  if (busy.value || !persistentMode.value || machine.targetIndex !== index || machine.state !== 'WAITING_FOR_ANNOTATION') return
  if (corrections.value.has(index) && choice.status !== 'assigned') {
    notice.value = t('player.correctionNeedsSpeaker')
    return
  }
  const payload = choice.status === 'irrelevant'
    ? annotationPayload('irrelevant')
    : annotationPayload('assigned', choice.speaker)
  const label = choice.status === 'irrelevant'
    ? t('player.markedIrrelevant')
    : t('player.speakerAssigned', { name: speakers.value.find(item => item.id === choice.speaker.id && item.scope === choice.speaker.scope)?.name ?? t('player.speakerFallback') })
  await commitAnnotation(index, payload, label)
}
function clearPersistentMode() {
  persistentMode.value = false
  persistentChoice.value = undefined
}
function togglePersistentMode() {
  if (persistentMode.value) clearPersistentMode()
  else if (persistentChoice.value) persistentMode.value = true
}
function assignmentIndex(segmentId: string) {
  const prefix = `${props.session.id}:`
  if (!segmentId.startsWith(prefix)) return undefined
  const index = Number(segmentId.slice(prefix.length))
  return Number.isInteger(index) && index >= 0 && index < props.session.transcript.segments.length ? index : undefined
}
function assign(selection: { speakerId: string; speakerScope: 'global' | 'session'; segmentId: string }) {
  const index = assignmentIndex(selection.segmentId)
  if (index === undefined || busy.value) return
  const choice: PersistentChoice = { status: 'assigned', speaker: { id: selection.speakerId, scope: selection.speakerScope } }
  void commitAnnotation(index, annotationPayload('assigned', choice.speaker), t('player.speakerAssigned', { name: speakers.value.find(s => s.id === selection.speakerId)?.name ?? t('player.speakerFallback') }), advanceOnAssignment.value, choice)
}
async function createSpeaker(input: DefinitionInput & { segmentId?: string; assign: boolean }) {
  if (busy.value) return
  busy.value = true
  try {
    const speaker = await api<SessionSpeaker>(`/api/sessions/${props.session.id}/speakers`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(input) })
    speakers.value.push({ ...speaker, scope: 'session' })
    draftToken.value++
    if (input.assign && input.segmentId) {
      retrySpeaker.value = { id: speaker.id, scope: 'session', name: speaker.name }
      const index = assignmentIndex(input.segmentId)
      if (index !== undefined) await commitAnnotation(index, annotationPayload('assigned', { id: speaker.id, scope: 'session' }), t('player.speakerCreatedAssigned', { name: speaker.name }), false, { status: 'assigned', speaker: { id: speaker.id, scope: 'session' } })
      if (saveState.value === 'Saved') retrySpeaker.value = undefined
    } else notice.value = t('player.speakerAdded', { name: speaker.name })
  } catch { notice.value = t('player.couldNotCreateSpeaker') }
  finally { busy.value = false }
}
function retryAssignment() {
  if (!retrySpeaker.value || machine.targetIndex === undefined) return
  const speaker = retrySpeaker.value
  void commitAnnotation(machine.targetIndex, annotationPayload('assigned', speaker), t('player.speakerAssigned', { name: speaker.name }), false, { status: 'assigned', speaker: { id: speaker.id, scope: speaker.scope } }).then(() => { if (saveState.value === 'Saved') retrySpeaker.value = undefined })
}
function chooseReviewStatus(status: 'irrelevant' | 'unknown') {
  if (machine.targetIndex !== undefined && corrections.value.has(machine.targetIndex)) {
    notice.value = t('player.correctionNeedsSpeaker')
    return
  }
  if (status === 'unknown') clearPersistentMode()
  const index = machine.targetIndex ?? context.value.index
  if (index >= 0) void commitAnnotation(index, annotationPayload(status), t(status === 'unknown' ? 'player.markedUnknown' : 'player.markedIrrelevant'), false, status === 'irrelevant' ? { status: 'irrelevant' } : null)
}
function nextUnreviewedAction() {
  const index = machine.nextUnreviewedFrom(audio.value?.currentTime ?? currentTime.value)
  if (index < 0) { notice.value = t('player.everyLineReviewed'); return }
  seekTo(props.session.transcript.segments[index].start)
  notice.value = t('player.jumpedToLine', { line: index + 1 })
  void saveProgress(true)
}
function seekTo(value: number) {
  if (!audio.value) return
  clearPersistentMode()
  if (machine.state === 'PLAYING') pause()
  machine.seek(value)
  audio.value.currentTime = Math.max(0, Math.min(duration.value, value))
  currentTime.value = audio.value.currentTime
  void saveProgress(true)
}
function seekInput(event: Event) { seekTo(Number((event.target as HTMLInputElement).value)) }
function navigate(direction: -1 | 1) {
  const lines = props.session.transcript.segments
  const index = machine.targetIndex ?? context.value.index
  const target = direction < 0 ? (index >= 0 ? lines[Math.max(0, index - 1)] : context.value.previous ?? lines[0]) : (index >= 0 ? lines[index + 1] : context.value.next)
  if (target) seekTo(target.start)
}
function replay() { const replay = machine.replaySegment(currentTime.value); if (!replay) return; seekTo(replay.start); start(true) }
function changeSpeed(event: Event) { speed.value = Number((event.target as HTMLSelectElement).value); if (audio.value) audio.value.playbackRate = speed.value; if (machine.state === 'PLAYING') scheduleBoundary() }
async function beginCorrection(withSpeech: boolean) {
  const index = machine.targetIndex ?? context.value.index
  if (index < 0 || busy.value || correctionMode.value === 'listening' || correctionMode.value === 'transcribing') return
  correctionIndex.value = index
  correctionDraft.value = corrections.value.get(index) ?? ''
  correctionError.value = ''
  showOriginal.value = false
  if (machine.state === 'PLAYING') { pause(); await saveProgress(true) }
  if (!withSpeech) { correctionMode.value = 'draft'; return }
  if (speechProvider.value === 'none') { correctionMode.value = 'draft'; return }
  if (!canRecordSpeech(speechProvider.value, speechReadiness.value.state)) {
    correctionError.value = t('player.speechNotReady')
    correctionMode.value = 'error'
    return
  }
  recognizer = createSpeechRecognizer(speechProvider.value, speechLanguage.value)
  correctionMode.value = 'listening'
  try { await recognizer.start() }
  catch (error) {
    recognizer = undefined
    correctionMode.value = 'error'
    correctionError.value = error instanceof Error ? error.message : t('player.couldNotStartSpeech')
  }
}
async function finishCorrection() {
  if (!recognizer || correctionMode.value !== 'listening') return
  correctionMode.value = 'transcribing'
  try {
    correctionDraft.value = await recognizer.stop()
    correctionMode.value = 'draft'
    correctionError.value = ''
  } catch (error) {
    if (!(error instanceof SpeechRecognitionCancelled)) {
      correctionMode.value = 'error'
      correctionError.value = error instanceof ApiError
        ? t(speechErrorMessageKey(error.detail))
        : error instanceof Error ? error.message : t('player.speechFailed')
    } else correctionMode.value = 'idle'
  } finally { recognizer = undefined }
}
function cancelCorrection() {
  recognizer?.cancel()
  recognizer = undefined
  correctionMode.value = 'idle'
  correctionDraft.value = ''
  correctionError.value = ''
  correctionIndex.value = undefined
}
async function acceptCorrection() {
  const index = correctionIndex.value
  const text = correctionDraft.value.trim()
  if (index === undefined || !text || busy.value) return
  busy.value = true
  try {
    const state = await api<ReviewState>(`/api/sessions/${props.session.id}/corrections/${index}`, {
      method: 'PUT', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text, expected_annotation_revision: annotationRevision.value }),
    })
    annotationRevision.value = state.annotation_revision
    progressRevision.value = state.progress_revision
    reviewedCount.value = state.reviewed_count
    corrections.value = new Map(state.corrections.map(item => [item.segment_index, item.text]))
    machine.holdForCorrection(index)
    if (audio.value) {
      audio.value.currentTime = Math.min(props.session.transcript.segments[index].end, duration.value)
      currentTime.value = audio.value.currentTime
    }
    correctionMode.value = 'idle'
    correctionDraft.value = ''
    correctionIndex.value = undefined
    saveState.value = 'Saved'
    notice.value = t('player.correctionSaved')
    await saveProgress(true)
  } catch (error) {
    correctionMode.value = 'error'
    if (error instanceof ApiError && error.status === 409) {
      try { await reloadState(); correctionError.value = t('player.latestReviewLoaded') }
      catch { correctionError.value = t('player.changedBeforeCorrectionSave') }
    } else correctionError.value = error instanceof Error ? error.message : t('player.couldNotSaveCorrection')
  } finally { busy.value = false }
}
function toggleOriginal() { showOriginal.value = !showOriginal.value }
function handleEnded() {
  clearPersistentMode()
  if (machine.state === 'PLAYING' && audio.value) {
    const boundary = machine.checkBoundary(audio.value.currentTime)
    if (boundary !== undefined) { gatePause = true; audio.value.pause(); if (audio.value.currentTime > boundary) audio.value.currentTime = boundary; currentTime.value = boundary; void saveProgress(true); return }
  }
  machine.finish(); void saveProgress(true)
}
onMounted(() => { void initialize(); audio.value?.load(); document.addEventListener('visibilitychange', handleVisibility) })
onBeforeUnmount(() => { recognizer?.cancel(); stopSpeechPolling(); clearTimer(); if (progressTimer) clearTimeout(progressTimer); void saveProgress(true); document.removeEventListener('visibilitychange', handleVisibility); audio.value?.pause() })
</script>

<template>
  <main class="player-view guided-player" :data-last-gate-overshoot-ms="machine.lastOvershootMs">
    <div class="player-heading"><button class="icon-button" :aria-label="t('player.backToImports')" @click="$emit('back')">‹</button><div><small>{{ t('player.eyebrow') }}</small><h1>{{ session.name }}</h1></div><div class="session-heading-actions"><span v-if="displayedIndex >= 0" class="session-index">{{ displayedIndex + 1 }} / {{ session.transcript.segments.length }}</span><button class="next-unreviewed-control" type="button" :disabled="!ready || busy" :aria-label="t('player.nextUnreviewed')" :title="t('player.nextUnreviewed')" @click="nextUnreviewedAction"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 5h10M4 10h7M4 15h5M15 14l3 3 4-5" /></svg></button></div></div>
    <div class="player-meta"><span>{{ t('player.reviewedCount', { count: reviewedCount }) }}</span><span role="status">{{ saveState === 'Saving…' ? t('player.saving') : saveState === 'Saved' ? t('player.saved') : saveState }}</span></div>
    <TranscriptPanel :previous="previousSegment" :current="targetSegment ?? context.current" :next="nextSegment" :target="targetSegment" :correction="displayedIndex >= 0 ? corrections.get(displayedIndex) : undefined" :corrected="displayedIndex >= 0 && corrections.has(displayedIndex)" :show-original="showOriginal" @toggle-original="toggleOriginal" />
    <audio ref="audio" :src="`/api/sessions/${session.id}/audio`" preload="metadata" @timeupdate="sync" @seeked="sync" @play="handlePlay" @pause="handlePause" @ratechange="scheduleBoundary" @loadedmetadata="duration = audio?.duration || session.media_duration" @ended="handleEnded" />
    <div class="transport">
      <div class="scrub-row"><span>{{ formatTime(currentTime) }}</span><input :aria-label="t('player.seek')" type="range" min="0" :max="duration" step="0.05" :value="currentTime" :disabled="correctedGate || correctionMode === 'listening' || correctionMode === 'transcribing'" :style="{ '--progress': `${percentage}%` }" @input="seekInput" /><span>{{ formatTime(duration) }}</span></div>
      <div class="transport-buttons"><button :aria-label="t('player.previous')" class="round-control" :disabled="correctedGate || correctionMode === 'listening' || correctionMode === 'transcribing'" @click="navigate(-1)">⏮</button><button :aria-label="t('player.replay')" class="round-control" :disabled="correctedGate || correctionMode === 'listening' || correctionMode === 'transcribing'" @click="replay">↺</button><button :aria-label="t(machine.state === 'PLAYING' ? 'player.pause' : 'player.play')" class="play-control" :disabled="!ready || machine.state === 'WAITING_FOR_ANNOTATION' || machine.state === 'FINISHED' || correctionMode === 'listening' || correctionMode === 'transcribing'" @click="toggle">{{ machine.state === 'PLAYING' ? 'Ⅱ' : machine.state === 'WAITING_FOR_ANNOTATION' ? '…' : '▶' }}</button><button :aria-label="t('player.next')" class="round-control" :disabled="correctedGate || correctionMode === 'listening' || correctionMode === 'transcribing'" @click="navigate(1)">⏭</button><button v-if="displayedIndex >= 0" class="round-control correction-control" :class="{ 'is-edited': corrections.has(displayedIndex) }" type="button" :disabled="!ready || busy || correctionMode === 'transcribing' || (speechProvider !== 'none' && !canRecordSpeech(speechProvider, speechReadiness.state) && correctionMode !== 'listening')" :aria-label="correctionMode === 'listening' ? t('player.stopSpeech') : speechProvider === 'none' ? (corrections.has(displayedIndex) ? t('player.editCorrection') : t('player.typeCorrection')) : t('player.recordCorrection')" :title="correctionMode === 'listening' ? t('player.stopRecording') : speechProvider === 'none' ? (corrections.has(displayedIndex) ? t('player.editCorrection') : t('player.typeCorrection')) : t('player.recordCorrection')" @click="correctionMode === 'listening' ? finishCorrection() : beginCorrection(speechProvider !== 'none')">{{ correctionMode === 'listening' ? '■' : speechProvider === 'none' ? '✎' : '🎙' }}</button><label class="speed-control"><select :aria-label="t('player.playbackSpeed')" :disabled="correctionMode === 'listening' || correctionMode === 'transcribing'" :value="speed" @change="changeSpeed"><option v-for="value in [0.75, 1, 1.25, 1.5, 1.75, 2]" :key="value" :value="value">{{ value }}×</option></select></label></div>
      <p v-if="speechProvider === 'self_hosted'" class="speech-readiness" role="status">{{ t('player.speechModel', { state: t(`speech.status.${speechReadiness.state}`) }) }}<template v-if="speechReadiness.reason"> · {{ t(`speech.reason.${speechReadiness.reason}`) }}</template></p>
      <section v-if="correctionMode !== 'idle'" class="correction-editor" aria-live="polite">
        <p v-if="correctionMode === 'listening'">{{ t('player.listening') }}</p>
        <p v-else-if="correctionMode === 'transcribing'">{{ t('player.transcribing') }}</p>
        <p v-if="correctionError" class="correction-error" role="alert">{{ correctionError }}</p>
        <template v-if="correctionMode === 'draft' || correctionMode === 'error'">
          <label for="correction-draft">{{ t('player.correctionText') }}</label>
          <textarea id="correction-draft" v-model="correctionDraft" rows="3" maxlength="5000" :placeholder="t('player.correctionPlaceholder')" />
          <div class="correction-actions"><button type="button" :disabled="busy || !correctionDraft.trim()" @click="acceptCorrection">{{ t('player.acceptCorrection') }}</button><button v-if="speechProvider !== 'none'" type="button" :disabled="busy" @click="beginCorrection(true)">{{ t('player.recordAgain') }}</button><button type="button" :disabled="busy" @click="cancelCorrection">{{ t('player.cancel') }}</button></div>
        </template>
        <div v-else-if="correctionMode === 'listening'" class="correction-actions"><button type="button" @click="finishCorrection">{{ t('player.stop') }}</button><button type="button" @click="cancelCorrection">{{ t('player.cancelRecording') }}</button></div>
        <div v-else-if="correctionMode === 'transcribing'" class="correction-actions"><button type="button" @click="cancelCorrection">{{ t('player.cancelTranscription') }}</button></div>
      </section>
      <button v-if="machine.resumeAvailable" class="resume-button" @click="start()">{{ t('player.resume') }}</button>
    </div>
    <SpeakerPalette :speakers="speakers" :target="machine.annotationTarget" :segment-id="assignmentTargetId" :state="machine.state" :ready="ready" :busy="busy || correctionMode === 'listening' || correctionMode === 'transcribing'" :retry-assignment="!!retrySpeaker" :clear-draft-token="draftToken" :persistent-mode="persistentMode" :persistent-choice-name="persistentChoiceName" @assign="assign" @create="createSpeaker" @system-tag="chooseReviewStatus" @retry="retryAssignment" @toggle-persistent="togglePersistentMode" />
    <p v-if="notice" class="player-notice" role="status">{{ notice }}</p>
  </main>
</template>
