<script setup lang="ts">
import { ref } from 'vue'
import { api } from '../api'
import { useI18n } from 'vue-i18n'

const { t } = useI18n()

const emit = defineEmits<{ authenticated: [] }>()
const password = ref('')
const error = ref('')
const busy = ref(false)
async function submit() {
  error.value = ''; busy.value = true
  try {
    await api('/api/auth/login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ password: password.value }) })
    emit('authenticated')
  } catch (e) { error.value = e instanceof Error ? e.message : t('auth.signInError') }
  finally { busy.value = false }
}
</script>

<template>
  <main class="auth-card">
    <div class="eyebrow">{{ t('auth.privateTable') }}</div>
    <h1>{{ t('auth.title') }}</h1>
    <p>{{ t('auth.prompt') }}</p>
    <form @submit.prevent="submit">
      <label for="password">{{ t('auth.password') }}</label>
      <input id="password" v-model="password" type="password" autocomplete="current-password" required />
      <p v-if="error" class="error" role="alert">{{ error }}</p>
      <button class="primary" :disabled="busy">{{ busy ? t('auth.signingIn') : t('auth.signIn') }}</button>
    </form>
  </main>
</template>
