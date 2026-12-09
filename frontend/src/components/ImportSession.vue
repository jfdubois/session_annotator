<script setup lang="ts">
import { ref } from 'vue'
import { api, type Session } from '../api'
import { useI18n } from 'vue-i18n'

const { t } = useI18n()

const emit = defineEmits<{ imported: [session: Session] }>()
const name = ref('')
const transcript = ref<File>()
const audio = ref<File>()
const busy = ref(false)
const error = ref('')
const result = ref<Session>()
function selected(which: 'transcript' | 'audio', event: Event) {
  const input = event.target as HTMLInputElement
  if (which === 'transcript') transcript.value = input.files?.[0]
  else audio.value = input.files?.[0]
}
function size(file?: File) { return file ? `${file.name} · ${(file.size / 1024 / 1024).toFixed(1)} MB` : t('import.noFile') }
async function submit() {
  error.value = ''; result.value = undefined; busy.value = true
  try {
    const form = new FormData()
    form.append('name', name.value)
    if (transcript.value) form.append('transcript', transcript.value)
    if (audio.value) form.append('audio', audio.value)
    const created = await api<Omit<Session, 'transcript'>>('/api/sessions/import', { method: 'POST', body: form })
    const loaded = await api<Session>(`/api/sessions/${created.id}`)
    result.value = loaded
    emit('imported', loaded)
  } catch (e) { error.value = e instanceof Error ? e.message : t('import.failed') }
  finally { busy.value = false }
}
</script>

<template>
  <section class="import-card">
    <div class="eyebrow">{{ t('import.eyebrow') }}</div>
    <h1>{{ t('import.title') }}</h1>
    <p>{{ t('import.help') }}</p>
    <form @submit.prevent="submit">
      <label for="session-name">{{ t('import.sessionName') }}</label>
      <input id="session-name" v-model="name" maxlength="200" :placeholder="t('import.sessionName')" required />
      <label for="transcript">{{ t('import.transcript') }}</label>
      <input id="transcript" type="file" accept=".json,application/json" required @change="selected('transcript', $event)" />
      <small>{{ size(transcript) }}</small>
      <label for="audio">{{ t('import.recording') }}</label>
      <input id="audio" type="file" accept=".flac,audio/flac" required @change="selected('audio', $event)" />
      <small>{{ size(audio) }} · maximum 512 MB</small>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
      <button class="primary" :disabled="busy || !transcript || !audio">{{ busy ? t('import.checking') : t('import.import') }}</button>
    </form>
    <div v-if="result" class="success" role="status">
      <strong>{{ t('import.ready', { name: result.name }) }}</strong>
      <button class="secondary" @click="emit('imported', result)">{{ t('import.openPlayer') }}</button>
    </div>
  </section>
</template>
