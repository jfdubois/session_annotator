<script setup lang="ts">
import { ref, watch } from 'vue'
import type { DefinitionInput } from '../api'
import { useI18n } from 'vue-i18n'

const { t } = useI18n()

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
    <div class="speaker-title"><div><span class="eyebrow">{{ t(target ? 'speakers.assignLine' : 'speakers.tags') }}</span><h2>{{ t(target ? 'speakers.whoSpoke' : 'speakers.whoSpokeCurrent') }} <button class="speaker-help-button" type="button" :aria-label="t('speakers.helpLabel')" :title="t('speakers.helpLabel')" @click="speakerHelp?.showModal()">?</button></h2></div><button class="add-speaker-toggle" type="button" :disabled="!ready || !!busy" :aria-expanded="addOpen" @click="addOpen = !addOpen">{{ addOpen ? t('speakers.cancel') : t('speakers.add') }}</button></div>
    <dialog ref="speakerHelp" class="speaker-help-dialog" :aria-label="t('speakers.helpLabel')"><p>{{ t('speakers.help') }}</p><button class="secondary" type="button" @click="speakerHelp?.close()">{{ t('common.close') }}</button></dialog>
    <div v-if="speakers.length" class="speaker-grid">
      <button v-for="speaker in speakers" :key="`${speaker.scope}:${speaker.id}`" class="speaker-chip" :class="`speaker-color-${speaker.color || 'lime'}`" :disabled="!segmentId || busy" :title="speaker.description" @click="emit('assign', { speakerId: speaker.id, speakerScope: speaker.scope, segmentId: segmentId! })"><span class="speaker-dot">{{ speaker.name.slice(0, 1).toUpperCase() }}</span><span class="speaker-name">{{ speaker.name }}</span></button>
    </div>
    <p v-else class="empty-speakers">{{ t('speakers.empty') }}</p>
    <button v-if="persistentChoiceName" class="persistent-review-control" type="button" :aria-pressed="!!persistentMode" :disabled="!!busy" @click="emit('togglePersistent')">{{ t(persistentMode ? 'speakers.stopApplying' : 'speakers.keepApplying', { name: persistentChoiceName }) }}</button>
    <form v-if="addOpen" class="add-speaker add-speaker-form" @submit.prevent="add">
      <label for="session-speaker-name">{{ t('speakers.name') }}</label>
      <input id="session-speaker-name" v-model="name" :aria-label="t('speakers.newName')" :placeholder="t('speakers.name')" maxlength="80" required />
      <label for="session-speaker-description">{{ t('speakers.description') }}</label>
      <textarea id="session-speaker-description" v-model="description" :aria-label="t('speakers.speakerDescription')" :placeholder="t('speakers.description')" maxlength="1000" rows="2"></textarea>
      <button class="secondary" :disabled="!name.trim() || !!busy">{{ busy ? t('speakers.saving') : (state === 'WAITING_FOR_ANNOTATION' ? t('speakers.createAssign') : t('speakers.create')) }}</button>
    </form>
    <section class="system-tags" role="group" :aria-label="t('speakers.systemTags')">
      <div class="system-tag-actions">
        <button class="secondary" :disabled="!ready || !segmentId || !!busy" @click="emit('systemTag', 'irrelevant')">{{ t('speakers.irrelevant') }}</button>
        <button class="secondary" :disabled="!ready || !segmentId || !!busy" @click="emit('systemTag', 'unknown')">{{ t('speakers.unknown') }}</button>
      </div>
      <small>{{ t('speakers.systemHelp') }}</small>
    </section>
    <button v-if="retryAssignment" class="resume-button" :disabled="!!busy" @click="emit('retry')">{{ t('speakers.retryAssignment') }}</button>
  </section>
</template>
