<script setup lang="ts">
import { ref, watch } from 'vue'
import type { DefinitionInput } from '../api'

export type SpeakerChoice = { id: string; scope: 'global' | 'session'; name: string; description: string; color?: string }
const props = defineProps<{
  speakers: SpeakerChoice[]
  target?: string
  segmentId?: string
  state: string
  ready?: boolean
  busy?: boolean
  retryAssignment?: boolean
  clearDraftToken?: number
  persistentMode?: boolean
  persistentChoiceName?: string
}>()
const emit = defineEmits<{
  assign: [selection: { speakerId: string; speakerScope: 'global' | 'session'; segmentId: string }]
  create: [input: DefinitionInput & { segmentId?: string; assign: boolean }]
  systemTag: [status: 'irrelevant' | 'unknown']
  togglePersistent: []
  retry: []
}>()
const name = ref('')
const description = ref('')
const addOpen = ref(false)
const speakerHelp = ref<HTMLDialogElement | null>(null)
watch(() => props.clearDraftToken, () => { name.value = ''; description.value = ''; addOpen.value = false })
function add() {
  const cleanName = name.value.trim()
  if (!cleanName) return
  const assign = props.state === 'WAITING_FOR_ANNOTATION' && !!props.segmentId
  emit('create', { name: cleanName, description: description.value.trim(), segmentId: props.segmentId, assign })
}
</script>

<template>
  <section class="speaker-panel">
    <div class="speaker-title"><div><span class="eyebrow">{{ target ? 'ASSIGN THIS LINE' : 'SPEAKER TAGS' }}</span><h2>{{ target ? 'Who said this?' : 'Who said the current line?' }} <button class="speaker-help-button" type="button" aria-label="Speaker tag help" title="Speaker tag help" @click="speakerHelp?.showModal()">?</button></h2></div><button class="add-speaker-toggle" type="button" :disabled="!ready || !!busy" :aria-expanded="addOpen" @click="addOpen = !addOpen">{{ addOpen ? 'Cancel' : '+ Add speaker' }}</button></div>
    <dialog ref="speakerHelp" class="speaker-help-dialog" aria-label="Speaker tag help"><p>Choose who is speaking. Create a speaker here for this audio project only; reusable speakers are managed in Settings.</p><button class="secondary" type="button" @click="speakerHelp?.close()">Close</button></dialog>
    <div v-if="speakers.length" class="speaker-grid">
      <button v-for="speaker in speakers" :key="`${speaker.scope}:${speaker.id}`" class="speaker-chip" :class="`speaker-color-${speaker.color || 'lime'}`" :disabled="!segmentId || busy" :title="speaker.description" @click="emit('assign', { speakerId: speaker.id, speakerScope: speaker.scope, segmentId: segmentId! })"><span class="speaker-dot">{{ speaker.name.slice(0, 1).toUpperCase() }}</span><span class="speaker-name">{{ speaker.name }}</span></button>
    </div>
    <p v-else class="empty-speakers">Add reusable speaker tags in Settings or create one for this session.</p>
    <button v-if="persistentChoiceName" class="persistent-review-control" type="button" :aria-pressed="!!persistentMode" :disabled="!!busy" @click="emit('togglePersistent')">{{ persistentMode ? `Stop applying ${persistentChoiceName}` : `Keep applying ${persistentChoiceName}` }}</button>
    <form v-if="addOpen" class="add-speaker add-speaker-form" @submit.prevent="add">
      <label for="session-speaker-name">Name</label>
      <input id="session-speaker-name" v-model="name" aria-label="New speaker name" placeholder="Name" maxlength="80" required />
      <label for="session-speaker-description">Description</label>
      <textarea id="session-speaker-description" v-model="description" aria-label="Speaker description" placeholder="Description" maxlength="1000" rows="2"></textarea>
      <button class="secondary" :disabled="!name.trim() || !!busy">{{ busy ? 'Saving…' : (state === 'WAITING_FOR_ANNOTATION' ? 'Create and assign' : 'Create speaker') }}</button>
    </form>
    <section class="system-tags" role="group" aria-label="System tags">
      <div class="system-tag-actions">
        <button class="secondary" :disabled="!ready || !segmentId || !!busy" @click="emit('systemTag', 'irrelevant')">Irrelevant</button>
        <button class="secondary" :disabled="!ready || !segmentId || !!busy" @click="emit('systemTag', 'unknown')">Unknown</button>
      </div>
      <small>Irrelevant means the line needs no speaker tag. Unknown means you cannot identify the speaker. Both count as reviewed.</small>
    </section>
    <button v-if="retryAssignment" class="resume-button" :disabled="!!busy" @click="emit('retry')">Retry assignment</button>
  </section>
</template>
