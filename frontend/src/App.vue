<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { api, type Session, type SettingsResponse } from './api'
import LoginForm from './components/LoginForm.vue'
import SessionLibrary from './components/SessionLibrary.vue'
import GuidedPlayer from './components/GuidedPlayer.vue'
import Settings from './components/Settings.vue'
import { version as appVersion } from '../package.json'
import { useI18n } from 'vue-i18n'
import { setUiLanguage } from './i18n'

const { t } = useI18n()

const authenticated = ref(false)
const session = ref<Session>()
const startup = ref(true)
const routePath = ref(window.location.pathname)
const routeError = ref('')
const settingsReturnPath = ref('/')
const routeSessionId = computed(() => routePath.value.match(/^\/sessions\/([^/]+)$/)?.[1])
const showingSettings = computed(() => routePath.value === '/settings')
async function loadCurrentSession() {
  routeError.value = ''
  if (!routeSessionId.value) { session.value = undefined; return }
  try { session.value = await api<Session>(`/api/sessions/${routeSessionId.value}`) }
  catch { session.value = undefined; routeError.value = t('app.sessionLinkError') }
}
async function syncLanguage() { try { const settings = await api<SettingsResponse>('/api/settings'); setUiLanguage(settings.playback.ui_language) } catch { /* settings are loaded after authentication */ } }
async function onAuthenticated() { authenticated.value = true; await syncLanguage(); await loadCurrentSession() }
function openSession(value: Session) { window.history.pushState({}, '', `/sessions/${value.id}`); routePath.value = window.location.pathname; void loadCurrentSession() }
function backToLibrary() { window.history.pushState({}, '', '/'); routePath.value = window.location.pathname; session.value = undefined; routeError.value = '' }
function openSettings() {
  settingsReturnPath.value = routePath.value
  window.history.pushState({}, '', '/settings')
  routePath.value = window.location.pathname
}
async function closeSettings() {
  window.history.pushState({}, '', settingsReturnPath.value)
  routePath.value = window.location.pathname
  await loadCurrentSession()
}
function handlePopState() { routePath.value = window.location.pathname; if (authenticated.value) void loadCurrentSession() }
onMounted(async () => {
  window.addEventListener('popstate', handlePopState)
  try { await api('/api/auth/status'); authenticated.value = true; await syncLanguage(); await loadCurrentSession() }
  catch { authenticated.value = false }
  finally { startup.value = false }
})
onBeforeUnmount(() => window.removeEventListener('popstate', handlePopState))
</script>

<template>
  <div class="app-shell">
    <header class="app-header"><span class="brand-mark">SA</span><span>{{ t('app.brand').toLocaleUpperCase() }}</span><button v-if="authenticated && !showingSettings" class="header-nav" @click="openSettings">{{ t('app.settings') }}</button></header>
    <div v-if="startup" class="loading">{{ t('app.loading') }}</div>
    <LoginForm v-else-if="!authenticated" @authenticated="onAuthenticated" />
    <Settings v-else-if="showingSettings" @back="closeSettings" />
    <GuidedPlayer v-else-if="session" :session="session" @back="backToLibrary" />
    <template v-else><p v-if="routeError" class="error route-error" role="alert">{{ routeError }}</p><SessionLibrary @open="openSession" @settings="openSettings" /></template>
    <footer>{{ t('app.brand') }} <span>·</span> v{{ appVersion }}</footer>
  </div>
</template>
