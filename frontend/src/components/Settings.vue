<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { api, type DefinitionInput, type PlaybackPreference, type SettingsResponse, type SpeakerColor, type SpeakerDefinition } from '../api'
import { useI18n } from 'vue-i18n'
import { setUiLanguage } from '../i18n'
import { prepareSpeech, refreshSpeechReadiness, speechReadiness, stopSpeechPolling } from '../speech-readiness'

const { t, locale } = useI18n()

const emit = defineEmits<{ back: [] }>()
const speakers = ref<SpeakerDefinition[]>([])
const playback = ref<PlaybackPreference>({ advance_on_assignment: false, speech_provider: 'none', ui_language: 'en', speech_language: 'en' })
const newSpeaker = ref<DefinitionInput>({ name: '', description: '' })
const loading = ref(true)
const loadingError = ref('')
const saving = ref('')
const messages = ref<Record<string, string>>({})
const activeSection = ref<'speakers' | 'playback' | 'speech' | 'language'>('speakers')
const settingTabs = [
  { id: 'speakers', title: 'settings.speakersTab' },
  { id: 'playback', title: 'settings.playbackTab' },
  { id: 'speech', title: 'settings.speechTab' },
  { id: 'language', title: 'settings.languageTab' },
] as const
const paletteColors: { value: SpeakerColor }[] = [
  { value: 'lime' }, { value: 'violet' }, { value: 'blue' }, { value: 'amber' },
]
const paletteError = ref('')
const speechLanguages = ref<string[]>(['en', 'fr'])
const speechLanguageNames = computed(() => {
  const names = new Intl.DisplayNames(locale.value, { type: 'language' })
  return speechLanguages.value.map(code => ({ code, name: names.of(code) ?? code }))
})

function selectSection(section: string) {
  if (section === 'speakers' || section === 'playback' || section === 'speech' || section === 'language') activeSection.value = section
}

function handleSpeechProviderChange() {
  if (playback.value.speech_provider === 'self_hosted') void prepareSpeech()
  else stopSpeechPolling()
}

async function loadSettings() {
  loading.value = true
  loadingError.value = ''
  try {
    const result = await api<SettingsResponse>('/api/settings')
    speakers.value = result.speakers.map(item => ({ ...item }))
    speechLanguages.value = result.speech_languages
    playback.value = { ...result.playback }
    locale.value = playback.value.ui_language
    setUiLanguage(playback.value.ui_language)
    if (playback.value.speech_provider === 'self_hosted') void prepareSpeech()
    else void refreshSpeechReadiness()
  } catch (error) {
    loadingError.value = error instanceof Error ? error.message : t('settings.couldNotLoad')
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
    if (playback.value.speech_provider === 'self_hosted') void prepareSpeech()
    else stopSpeechPolling()
  } catch (error) {
    setMessage(key, error instanceof Error ? error.message : t('settings.couldNotSaveSpeaker'))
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
    paletteError.value = error instanceof Error ? error.message : t('settings.couldNotSavePalette')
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
    setMessage(key, error instanceof Error ? error.message : t('settings.couldNotSavePlayback'))
  } finally {
    saving.value = ''
  }
}

onMounted(loadSettings)
onBeforeUnmount(stopSpeechPolling)
</script>

<template>
  <main class="settings-view">
  <header class="settings-heading">
      <button class="secondary settings-back" :aria-label="t('settings.back')" @click="emit('back')">←</button>
      <div><div class="eyebrow">{{ t('settings.workspace') }}</div><h1>{{ t('settings.title') }}</h1></div>
    </header>

    <nav v-if="!loading && !loadingError" class="settings-tabs" :aria-label="t('settings.sections')">
      <button v-for="tab in settingTabs" :key="tab.id" type="button" :aria-pressed="activeSection === tab.id" :class="{ active: activeSection === tab.id }" @click="selectSection(tab.id)">{{ t(tab.title) }}</button>
    </nav>

    <p v-if="loading" class="settings-state">{{ t('settings.loading') }}</p>
    <section v-else-if="loadingError" class="settings-section" role="alert">
      <p class="error">{{ loadingError }}</p>
      <button class="secondary" @click="loadSettings">{{ t('settings.retryLoad') }}</button>
    </section>
    <div v-else class="settings-sections">
      <section v-if="activeSection === 'speakers'" class="settings-section">
        <div class="settings-section-heading"><div><div class="eyebrow">{{ t('settings.reusable') }}</div><h2>{{ t('settings.speakerTags') }}</h2></div></div>
        <p class="settings-description">{{ t('settings.speakerDescription') }}</p>
        <div v-if="speakers.length" class="definition-list">
          <div v-for="(speaker, index) in speakers" :key="speaker.id" class="speaker-setting-card">
          <form class="definition-form definition-card" @submit.prevent="saveSpeaker(speaker)">
            <label :for="`speaker-name-${speaker.id}`">{{ t('settings.speakerName') }}</label>
            <input :id="`speaker-name-${speaker.id}`" v-model="speaker.name" maxlength="80" required />
            <label :for="`speaker-description-${speaker.id}`">{{ t('common.description') }}</label>
            <textarea :id="`speaker-description-${speaker.id}`" v-model="speaker.description" maxlength="1000" rows="2"></textarea>
            <button class="secondary" :disabled="!!saving">{{ saving === `speaker:${speaker.id}` ? t('common.saving') : (messages[`speaker:${speaker.id}`] && messages[`speaker:${speaker.id}`] !== 'Saved' ? t('common.retrySave') : t('settings.saveSpeaker')) }}</button>
            <p v-if="messages[`speaker:${speaker.id}`]" :class="messages[`speaker:${speaker.id}`] === 'Saved' ? 'save-message' : 'error'" role="status">{{ messages[`speaker:${speaker.id}`] === 'Saved' ? t('common.saved') : messages[`speaker:${speaker.id}`] }}</p>
          </form>
          <div class="speaker-palette-controls">
            <label>{{ t('settings.buttonColor') }}
              <select v-model="speaker.color" :disabled="!!saving" @change="savePalette">
                <option v-for="color in paletteColors" :key="color.value" :value="color.value">{{ t(`settings.color.${color.value}`) }}</option>
              </select>
            </label>
            <label class="speaker-active-toggle"><input v-model="speaker.active" type="checkbox" :disabled="!!saving" @change="savePalette" /> {{ t('settings.availableInPlayer') }}</label>
            <div class="speaker-order-controls" :aria-label="t('settings.speakersTab')">
              <button class="secondary" type="button" :disabled="index === 0 || !!saving" :aria-label="t('settings.moveSpeakerUp', { name: speaker.name })" @click="moveSpeaker(index, -1)">↑</button>
              <button class="secondary" type="button" :disabled="index === speakers.length - 1 || !!saving" :aria-label="t('settings.moveSpeakerDown', { name: speaker.name })" @click="moveSpeaker(index, 1)">↓</button>
            </div>
          </div>
          </div>
        </div>
        <p v-if="paletteError" class="error" role="alert">{{ paletteError }} <button class="secondary" type="button" @click="savePalette">{{ t('settings.retryPalette') }}</button></p>
        <p v-if="!speakers.length && !paletteError" class="settings-empty">{{ t('settings.noSpeakers') }}</p>
        <details class="settings-add-new"><summary>{{ t('settings.addSpeaker') }}</summary>
          <form class="definition-form" @submit.prevent="saveSpeaker()">
            <label for="new-speaker-name">{{ t('settings.speakerName') }}</label>
            <input id="new-speaker-name" v-model="newSpeaker.name" maxlength="80" required />
            <label for="new-speaker-description">{{ t('common.description') }}</label>
            <textarea id="new-speaker-description" v-model="newSpeaker.description" maxlength="1000" rows="2"></textarea>
            <button class="primary" :disabled="!!saving">{{ saving === 'speaker:new' ? t('common.saving') : (messages['speaker:new'] && messages['speaker:new'] !== 'Saved' ? t('common.retrySave') : t('settings.saveSpeaker')) }}</button>
            <p v-if="messages['speaker:new']" :class="messages['speaker:new'] === 'Saved' ? 'save-message' : 'error'" role="status">{{ messages['speaker:new'] === 'Saved' ? t('common.saved') : messages['speaker:new'] }}</p>
          </form>
        </details>
      </section>

      <section v-if="activeSection === 'playback'" class="settings-section">
        <div class="eyebrow">{{ t('settings.playbackTab') }}</div><h2>{{ t('settings.playback') }}</h2>
        <label class="setting-switch">
          <input v-model="playback.advance_on_assignment" type="checkbox" />
          <span>{{ t('settings.skipAfterAssign') }}</span>
        </label>
        <p class="settings-description">{{ t('settings.playbackHelp') }}</p>
        <button class="primary" :disabled="!!saving" @click="savePlayback">{{ saving === 'playback' ? t('common.saving') : (messages.playback && messages.playback !== 'Saved' ? t('common.retrySave') : t('settings.savePlayback')) }}</button>
        <p v-if="messages.playback" :class="messages.playback === 'Saved' ? 'save-message' : 'error'" role="status">{{ messages.playback === 'Saved' ? t('common.saved') : messages.playback }}</p>
      </section>

      <section v-if="activeSection === 'speech'" class="settings-section">
        <div class="eyebrow">{{ t('settings.correctionInput') }}</div><h2>{{ t('settings.speech') }}</h2>
        <label class="speech-provider-form" for="speech-provider">{{ t('settings.recognitionMethod') }}
          <select id="speech-provider" v-model="playback.speech_provider" :disabled="!!saving" @change="handleSpeechProviderChange">
            <option value="self_hosted">{{ t('settings.selfHosted') }}</option>
            <option value="browser">{{ t('settings.browserService') }}</option>
            <option value="none">{{ t('settings.noneText') }}</option>
          </select>
        </label>
        <label class="speech-provider-form" for="speech-language">{{ t('settings.recognitionLanguage') }}
          <select id="speech-language" v-model="playback.speech_language" :disabled="!!saving">
            <option v-for="language in speechLanguageNames" :key="language.code" :value="language.code">{{ language.name }}</option>
          </select>
        </label>
        <p v-if="playback.speech_provider === 'self_hosted'" class="settings-description" role="status">{{ t('settings.speechModel', { state: t(`speech.status.${speechReadiness.state}`) }) }}<template v-if="speechReadiness.reason"> · {{ t(`speech.reason.${speechReadiness.reason}`) }}</template></p>
        <p class="settings-description">{{ t('settings.selfHostedHelp') }}</p>
        <button class="primary" :disabled="!!saving" @click="savePlayback">{{ saving === 'playback' ? t('common.saving') : (messages.playback && messages.playback !== 'Saved' ? t('common.retrySave') : t('settings.saveSpeech')) }}</button>
        <p v-if="messages.playback" :class="messages.playback === 'Saved' ? 'save-message' : 'error'" role="status">{{ messages.playback === 'Saved' ? t('common.saved') : messages.playback }}</p>
      </section>

      <section v-if="activeSection === 'language'" class="settings-section">
        <div class="eyebrow">{{ t('settings.languageTab') }}</div><h2>{{ t('settings.languageTab') }}</h2>
        <label class="speech-provider-form" for="ui-language">{{ t('settings.uiLanguage') }}
          <select id="ui-language" v-model="playback.ui_language" :disabled="!!saving" @change="setUiLanguage(playback.ui_language)">
            <option value="en">{{ t('settings.english') }}</option>
            <option value="fr-FR">{{ t('settings.french') }}</option>
          </select>
        </label>
        <button class="primary" :disabled="!!saving" @click="savePlayback">{{ saving === 'playback' ? t('common.saving') : t('settings.saveLanguage') }}</button>
        <p v-if="messages.playback" :class="messages.playback === 'Saved' ? 'save-message' : 'error'" role="status">{{ t(messages.playback === 'Saved' ? 'settings.saved' : messages.playback) }}</p>
      </section>
    </div>
  </main>
</template>
