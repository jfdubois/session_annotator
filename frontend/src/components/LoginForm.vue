<script setup lang="ts">
import { ref } from 'vue'
import { api } from '../api'

const emit = defineEmits<{ authenticated: [] }>()
const password = ref('')
const error = ref('')
const busy = ref(false)
async function submit() {
  error.value = ''; busy.value = true
  try {
    await api('/api/auth/login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ password: password.value }) })
    emit('authenticated')
  } catch (e) { error.value = e instanceof Error ? e.message : 'Could not sign in.' }
  finally { busy.value = false }
}
</script>

<template>
  <main class="auth-card">
    <div class="eyebrow">PRIVATE TABLE</div>
    <h1>Session Annotator</h1>
    <p>Sign in to review a recorded session.</p>
    <form @submit.prevent="submit">
      <label for="password">App password</label>
      <input id="password" v-model="password" type="password" autocomplete="current-password" required />
      <p v-if="error" class="error" role="alert">{{ error }}</p>
      <button class="primary" :disabled="busy">{{ busy ? 'Signing in…' : 'Sign in' }}</button>
    </form>
  </main>
</template>
