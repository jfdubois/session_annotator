<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { api, type DefinitionInput, type PlaybackPreference, type SettingsResponse, type SpeakerColor, type SpeakerDefinition } from '../api'

const emit = defineEmits<{ back: [] }>()
const speakers = ref<SpeakerDefinition[]>([])
const playback = ref<PlaybackPreference>({ advance_on_assignment: false, speech_provider: 'self_hosted' })
const newSpeaker = ref<DefinitionInput>({ name: '', description: '' })
const loading = ref(true)
const loadingError = ref('')
const saving = ref('')
const messages = ref<Record<string, string>>({})
const activeSection = ref<'speakers' | 'playback'>('speakers')
const settingTabs = [
  { id: 'speakers', title: 'Speakers' },
  { id: 'playback', title: 'Playback' },
] as const
const paletteColors: { value: SpeakerColor; label: string }[] = [
  { value: 'lime', label: 'Lime' }, { value: 'violet', label: 'Violet' },
  { value: 'blue', label: 'Blue' }, { value: 'amber', label: 'Amber' },
]
const paletteError = ref('')

function selectSection(section: string) {
  if (section === 'speakers' || section === 'playback') activeSection.value = section
}

async function loadSettings() {
  loading.value = true
  loadingError.value = ''
  try {
    const result = await api<SettingsResponse>('/api/settings')
    speakers.value = result.speakers.map(item => ({ ...item }))
    playback.value = { ...result.playback }
  } catch (error) {
    loadingError.value = error instanceof Error ? error.message : 'Could not load Settings.'
  } finally {
    loading.value = false
  }
}

function setMessage(key: string, value: string) {
  messages.value = { ...messages.value, [key]: value }
}

async function saveSpeaker(item?: SpeakerDefinition) {
  const key = item ? `speaker:${item.id}` : 'speaker:new'
  const draft = item ?? newSpeaker.value
  saving.value = key
  setMessage(key, '')
  try {
    const saved = item
      ? await api<SpeakerDefinition>(`/api/settings/speakers/${item.id}`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name: draft.name, description: draft.description }) })
      : await api<SpeakerDefinition>('/api/settings/speakers', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(draft) })
    if (item) Object.assign(item, saved)
    else { speakers.value.push(saved); newSpeaker.value = { name: '', description: '' } }
    setMessage(key, 'Saved')
  } catch (error) {
    setMessage(key, error instanceof Error ? error.message : "Couldn't save speaker tag.")
  } finally {
    saving.value = ''
  }
}

async function savePalette() {
  if (saving.value) return
  saving.value = 'palette'
  paletteError.value = ''
  try {
    const result = await api<{ speakers: SpeakerDefinition[] }>('/api/settings/speakers/palette', {
      method: 'PUT', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ speakers: speakers.value.map(({ id, color, active }) => ({ id, color, active })) }),
    })
    speakers.value = result.speakers.map(item => ({ ...item }))
  } catch (error) {
    paletteError.value = error instanceof Error ? error.message : "Couldn't save the speaker palette."
    await loadSettings()
  } finally {
    saving.value = ''
  }
}

function moveSpeaker(index: number, offset: -1 | 1) {
  const next = index + offset
  if (next < 0 || next >= speakers.value.length || saving.value) return
  const reordered = [...speakers.value]
  const moving = reordered[index]
  reordered[index] = reordered[next]
  reordered[next] = moving
  speakers.value = reordered
  void savePalette()
}

async function savePlayback() {
  const key = 'playback'
  saving.value = key
  setMessage(key, '')
  try {
    playback.value = await api<PlaybackPreference>('/api/settings/playback', {
      method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(playback.value),
    })
    setMessage(key, 'Saved')
  } catch (error) {
    setMessage(key, error instanceof Error ? error.message : "Couldn't save playback setting.")
  } finally {
    saving.value = ''
  }
}

onMounted(loadSettings)
</script>

<template>
  <main class="settings-view">
    <header class="settings-heading">
      <button class="secondary settings-back" aria-label="Back" @click="emit('back')">←</button>
      <div><div class="eyebrow">WORKSPACE</div><h1>Settings</h1></div>
    </header>

    <nav v-if="!loading && !loadingError" class="settings-tabs" aria-label="Settings sections">
      <button v-for="tab in settingTabs" :key="tab.id" type="button" :aria-pressed="activeSection === tab.id" :class="{ active: activeSection === tab.id }" @click="selectSection(tab.id)">{{ tab.title }}</button>
    </nav>

    <p v-if="loading" class="settings-state">Loading Settings…</p>
    <section v-else-if="loadingError" class="settings-section" role="alert">
      <p class="error">{{ loadingError }}</p>
      <button class="secondary" @click="loadSettings">Retry load</button>
    </section>
    <div v-else class="settings-sections">
      <section v-if="activeSection === 'speakers'" class="settings-section">
        <div class="settings-section-heading"><div><div class="eyebrow">REUSABLE</div><h2>Speaker tags</h2></div></div>
        <p class="settings-description">These tags are available in every audio project. Each segment still needs an explicit speaker selection.</p>
        <div v-if="speakers.length" class="definition-list">
          <div v-for="(speaker, index) in speakers" :key="speaker.id" class="speaker-setting-card">
          <form class="definition-form definition-card" @submit.prevent="saveSpeaker(speaker)">
            <label :for="`speaker-name-${speaker.id}`">Name</label>
            <input :id="`speaker-name-${speaker.id}`" v-model="speaker.name" maxlength="80" required />
            <label :for="`speaker-description-${speaker.id}`">Description</label>
            <textarea :id="`speaker-description-${speaker.id}`" v-model="speaker.description" maxlength="1000" rows="2"></textarea>
            <button class="secondary" :disabled="!!saving">{{ saving === `speaker:${speaker.id}` ? 'Saving…' : (messages[`speaker:${speaker.id}`] && messages[`speaker:${speaker.id}`] !== 'Saved' ? 'Retry save' : 'Save speaker tag') }}</button>
            <p v-if="messages[`speaker:${speaker.id}`]" :class="messages[`speaker:${speaker.id}`] === 'Saved' ? 'save-message' : 'error'" role="status">{{ messages[`speaker:${speaker.id}`] }}</p>
          </form>
          <div class="speaker-palette-controls">
            <label>Button color
              <select v-model="speaker.color" :disabled="!!saving" @change="savePalette">
                <option v-for="color in paletteColors" :key="color.value" :value="color.value">{{ color.label }}</option>
              </select>
            </label>
            <label class="speaker-active-toggle"><input v-model="speaker.active" type="checkbox" :disabled="!!saving" @change="savePalette" /> Available in player</label>
            <div class="speaker-order-controls" aria-label="Speaker order">
              <button class="secondary" type="button" :disabled="index === 0 || !!saving" :aria-label="`Move ${speaker.name} up`" @click="moveSpeaker(index, -1)">↑</button>
              <button class="secondary" type="button" :disabled="index === speakers.length - 1 || !!saving" :aria-label="`Move ${speaker.name} down`" @click="moveSpeaker(index, 1)">↓</button>
            </div>
          </div>
          </div>
        </div>
        <p v-if="paletteError" class="error" role="alert">{{ paletteError }} <button class="secondary" type="button" @click="savePalette">Retry palette save</button></p>
        <p v-if="!speakers.length && !paletteError" class="settings-empty">No reusable speaker tags yet.</p>
        <details class="settings-add-new"><summary>Add a reusable speaker tag</summary>
          <form class="definition-form" @submit.prevent="saveSpeaker()">
            <label for="new-speaker-name">Name</label>
            <input id="new-speaker-name" v-model="newSpeaker.name" maxlength="80" required />
            <label for="new-speaker-description">Description</label>
            <textarea id="new-speaker-description" v-model="newSpeaker.description" maxlength="1000" rows="2"></textarea>
            <button class="primary" :disabled="!!saving">{{ saving === 'speaker:new' ? 'Saving…' : (messages['speaker:new'] && messages['speaker:new'] !== 'Saved' ? 'Retry save' : 'Save speaker tag') }}</button>
            <p v-if="messages['speaker:new']" :class="messages['speaker:new'] === 'Saved' ? 'save-message' : 'error'" role="status">{{ messages['speaker:new'] }}</p>
          </form>
        </details>
      </section>

      <section v-if="activeSection === 'playback'" class="settings-section">
        <div class="eyebrow">PLAYBACK</div><h2>Playback setting</h2>
        <label class="definition-form" for="speech-provider">Speech recognition
          <select id="speech-provider" v-model="playback.speech_provider" :disabled="!!saving">
            <option value="self_hosted">Self-hosted</option>
            <option value="browser">Browser</option>
          </select>
        </label>
        <p class="settings-description">Self-hosted processes the short recording on this app's server. Browser mode uses the browser's speech recognition when available.</p>
        <label class="setting-switch">
          <input v-model="playback.advance_on_assignment" type="checkbox" />
          <span>Skip to the next sentence after assigning a speaker</span>
        </label>
        <p class="settings-description">When enabled, assigning a speaker while a sentence is playing jumps to the next sentence. When disabled, playback continues normally. At an automatic review gate, assigning always resumes from the end of that sentence. A manual pause stays paused.</p>
        <button class="primary" :disabled="!!saving" @click="savePlayback">{{ saving === 'playback' ? 'Saving…' : (messages.playback && messages.playback !== 'Saved' ? 'Retry save' : 'Save playback setting') }}</button>
        <p v-if="messages.playback" :class="messages.playback === 'Saved' ? 'save-message' : 'error'" role="status">{{ messages.playback }}</p>
      </section>
    </div>
  </main>
</template>
