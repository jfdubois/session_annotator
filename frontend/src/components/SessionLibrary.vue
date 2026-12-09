<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { api, downloadAnnotatedJson, downloadReadableText } from '../api'
import type { Session, SessionSummary } from '../api'
import ImportSession from './ImportSession.vue'
import { useI18n } from 'vue-i18n'

const { t } = useI18n()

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
  catch (caught) { error.value = caught instanceof Error ? caught.message : t('library.loadError') }
  finally { loading.value = false }
}
async function open(item: SessionSummary) {
  if (busyId.value) return
  busyId.value = item.id
  error.value = ''
  try { emit('open', await api<Session>(`/api/sessions/${item.id}`)) }
  catch (caught) { error.value = caught instanceof Error ? caught.message : t('library.openError') }
  finally { busyId.value = '' }
}
async function download(item: SessionSummary) {
  if (busyId.value) return
  busyId.value = `download:${item.id}`
  error.value = ''
  try { await downloadAnnotatedJson(item.id, item.name); notice.value = t('library.downloaded', { name: item.name }) }
  catch (caught) { error.value = caught instanceof Error ? caught.message : t('library.downloadJsonError') }
  finally { busyId.value = '' }
}
async function downloadText(item: SessionSummary) {
  if (busyId.value) return
  busyId.value = `text:${item.id}`
  error.value = ''
  try { await downloadReadableText(item.id, item.name); notice.value = t('library.downloadedText', { name: item.name }) }
  catch (caught) { error.value = caught instanceof Error ? caught.message : t('library.downloadTextError') }
  finally { busyId.value = '' }
}
async function remove(item: SessionSummary) {
  if (busyId.value) return
  const accepted = window.confirm(t('library.deleteConfirm', { name: item.name }))
  if (!accepted) return
  busyId.value = `delete:${item.id}`
  error.value = ''
  notice.value = ''
  try {
    await api<void>(`/api/sessions/${item.id}`, { method: 'DELETE' })
    sessions.value = sessions.value.filter(session => session.id !== item.id)
    notice.value = t('library.deleted', { name: item.name })
  } catch (caught) {
    error.value = caught instanceof Error ? caught.message : t('library.deleteError')
  } finally { busyId.value = '' }
}
function imported(session: Session) { emit('open', session) }
function formatTime(seconds: number) {
  const total = Math.floor(Math.max(0, seconds))
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, '0')}`
}
function playbackStatus(item: SessionSummary) {
  if (item.position > 0) return t('library.playbackSaved', { time: formatTime(item.position) })
  if (item.reviewed_count > 0) return t('library.playbackAtStart')
  return t('library.notStarted')
}
onMounted(refresh)
</script>

<template>
  <main class="library-view">
    <div class="library-heading"><div><div class="eyebrow">{{ t('library.workspace') }}</div><h1>{{ t('library.title') }}</h1></div></div>
    <div class="library-actions"><button class="primary" @click="showImport = !showImport">{{ showImport ? t('library.importClose') : t('library.importOpen') }}</button><button class="secondary" :disabled="loading" @click="refresh">{{ t('library.refresh') }}</button></div>
    <ImportSession v-if="showImport" @imported="imported" />
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-if="notice" class="save-message" role="status">{{ notice }}</p>
    <p v-if="loading" class="loading">{{ t('library.loading') }}</p>
    <p v-else-if="!sessions.length" class="library-empty">{{ t('library.empty') }}</p>
    <section v-else class="session-list" :aria-label="t('library.listLabel')">
      <article v-for="item in sessions" :key="item.id" class="session-card">
        <div class="session-card-heading"><div><h2>{{ item.name }}</h2><p>{{ t('library.linesAndDuration', { count: item.total_segments, duration: formatTime(item.media_duration) }) }}</p></div><span class="review-count">{{ item.reviewed_count }} / {{ item.total_segments }}</span></div>
        <div class="session-progress"><div><span>{{ t('library.reviewed') }}</span><strong>{{ item.total_segments ? Math.round(item.reviewed_count / item.total_segments * 100) : 0 }}%</strong></div><progress :max="Math.max(item.total_segments, 1)" :value="item.reviewed_count"></progress><small>{{ playbackStatus(item) }}<template v-if="item.pending_segment_index !== null && item.pending_segment_index !== undefined"> · {{ t('library.waitingOnLine', { line: item.pending_segment_index + 1 }) }}</template></small></div>
        <div class="session-card-actions"><button class="primary" :disabled="!!busyId" @click="open(item)">{{ busyId === item.id ? t('library.opening') : t('library.continue') }}</button><button class="secondary" :disabled="!!busyId" @click="download(item)">{{ busyId === `download:${item.id}` ? t('library.preparing') : t('library.downloadJson') }}</button><button class="secondary" :disabled="!!busyId" @click="downloadText(item)">{{ busyId === `text:${item.id}` ? t('library.preparing') : t('library.downloadText') }}</button><button class="danger" :disabled="!!busyId" @click="remove(item)">{{ busyId === `delete:${item.id}` ? t('library.deleting') : t('library.delete') }}</button></div>
      </article>
    </section>
  </main>
</template>
