<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { api, downloadAnnotatedJson, downloadReadableText } from '../api'
import type { Session, SessionSummary } from '../api'
import ImportSession from './ImportSession.vue'

const emit = defineEmits<{ open: [session: Session]; settings: [] }>()
const sessions = ref<SessionSummary[]>([])
const loading = ref(true)
const busyId = ref('')
const error = ref('')
const notice = ref('')
const showImport = ref(false)
async function refresh() {
  loading.value = true
  error.value = ''
  try { sessions.value = (await api<{ sessions: SessionSummary[] }>('/api/sessions')).sessions }
  catch (caught) { error.value = caught instanceof Error ? caught.message : 'Could not load sessions.' }
  finally { loading.value = false }
}
async function open(item: SessionSummary) {
  if (busyId.value) return
  busyId.value = item.id
  error.value = ''
  try { emit('open', await api<Session>(`/api/sessions/${item.id}`)) }
  catch (caught) { error.value = caught instanceof Error ? caught.message : 'Could not open session.' }
  finally { busyId.value = '' }
}
async function download(item: SessionSummary) {
  if (busyId.value) return
  busyId.value = `download:${item.id}`
  error.value = ''
  try { await downloadAnnotatedJson(item.id, item.name); notice.value = `Downloaded ${item.name}.` }
  catch (caught) { error.value = caught instanceof Error ? caught.message : 'Could not download export.' }
  finally { busyId.value = '' }
}
async function downloadText(item: SessionSummary) {
  if (busyId.value) return
  busyId.value = `text:${item.id}`
  error.value = ''
  try { await downloadReadableText(item.id, item.name); notice.value = `Downloaded readable text for ${item.name}.` }
  catch (caught) { error.value = caught instanceof Error ? caught.message : 'Could not download readable text.' }
  finally { busyId.value = '' }
}
async function remove(item: SessionSummary) {
  if (busyId.value) return
  const accepted = window.confirm(`Delete “${item.name}”? This permanently removes the uploaded transcript, audio, annotations, and progress from the server.`)
  if (!accepted) return
  busyId.value = `delete:${item.id}`
  error.value = ''
  notice.value = ''
  try {
    await api<void>(`/api/sessions/${item.id}`, { method: 'DELETE' })
    sessions.value = sessions.value.filter(session => session.id !== item.id)
    notice.value = `Deleted ${item.name} and its files from the server.`
  } catch (caught) {
    error.value = caught instanceof Error ? caught.message : 'Could not delete session.'
  } finally { busyId.value = '' }
}
function imported(session: Session) { emit('open', session) }
function formatTime(seconds: number) {
  const total = Math.floor(Math.max(0, seconds))
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, '0')}`
}
function playbackStatus(item: SessionSummary) {
  if (item.position > 0) return `Playback saved at ${formatTime(item.position)}`
  if (item.reviewed_count > 0) return 'Playback at 0:00'
  return 'Not started'
}
onMounted(refresh)
</script>

<template>
  <main class="library-view">
    <div class="library-heading"><div><div class="eyebrow">YOUR WORKSPACE</div><h1>Sessions</h1></div></div>
    <div class="library-actions"><button class="primary" @click="showImport = !showImport">{{ showImport ? 'Close import' : 'Import JSON + FLAC' }}</button><button class="secondary" :disabled="loading" @click="refresh">Refresh</button></div>
    <ImportSession v-if="showImport" @imported="imported" />
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-if="notice" class="save-message" role="status">{{ notice }}</p>
    <p v-if="loading" class="loading">Loading sessions…</p>
    <p v-else-if="!sessions.length" class="library-empty">No sessions yet. Import a matching transcript JSON and FLAC recording to begin.</p>
    <section v-else class="session-list" aria-label="Imported sessions">
      <article v-for="item in sessions" :key="item.id" class="session-card">
        <div class="session-card-heading"><div><h2>{{ item.name }}</h2><p>{{ item.total_segments }} transcript lines · {{ formatTime(item.media_duration) }}</p></div><span class="review-count">{{ item.reviewed_count }} / {{ item.total_segments }}</span></div>
        <div class="session-progress"><div><span>Reviewed</span><strong>{{ item.total_segments ? Math.round(item.reviewed_count / item.total_segments * 100) : 0 }}%</strong></div><progress :max="Math.max(item.total_segments, 1)" :value="item.reviewed_count"></progress><small>{{ playbackStatus(item) }}<template v-if="item.pending_segment_index !== null && item.pending_segment_index !== undefined"> · waiting on line {{ item.pending_segment_index + 1 }}</template></small></div>
        <div class="session-card-actions"><button class="primary" :disabled="!!busyId" @click="open(item)">{{ busyId === item.id ? 'Opening…' : 'Continue session' }}</button><button class="secondary" :disabled="!!busyId" @click="download(item)">{{ busyId === `download:${item.id}` ? 'Preparing…' : 'Download JSON' }}</button><button class="secondary" :disabled="!!busyId" @click="downloadText(item)">{{ busyId === `text:${item.id}` ? 'Preparing…' : 'Download text' }}</button><button class="danger" :disabled="!!busyId" @click="remove(item)">{{ busyId === `delete:${item.id}` ? 'Deleting…' : 'Delete project' }}</button></div>
      </article>
    </section>
  </main>
</template>
