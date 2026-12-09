<script setup lang="ts">
import { computed } from 'vue'
import type { Segment } from '../api'
import { formatTime } from '../timeline'
import { useI18n } from 'vue-i18n'

const { t } = useI18n()

const props = defineProps<{ previous?: Segment; current?: Segment; next?: Segment; target?: Segment; correction?: string; corrected?: boolean; showOriginal?: boolean }>()
const emit = defineEmits<{ 'toggle-original': [] }>()
const visible = computed(() => props.target ?? props.current)
const hasCorrection = computed(() => !!props.corrected)
</script>

<template>
  <section class="transcript-panel" aria-live="polite">
    <div class="context-line"><span>{{ t('transcript.previous') }}</span><p>{{ previous?.text ?? t('transcript.beginning') }}</p></div>
    <div class="active-line" :class="{ 'is-target': target }">
      <div class="line-meta"><span>{{ t(target ? 'transcript.needsSpeaker' : 'transcript.current') }}</span><time v-if="visible">{{ formatTime(visible.start) }} — {{ formatTime(visible.end) }}</time></div>
      <div v-if="visible" class="active-transcript-text"><p>{{ showOriginal || !hasCorrection ? visible.text : correction }}</p><button v-if="hasCorrection" type="button" class="edited-badge" :aria-label="t(showOriginal ? 'transcript.showCorrected' : 'transcript.showOriginal')" @click="emit('toggle-original')">{{ t(showOriginal ? 'transcript.original' : 'transcript.edited') }}</button></div>
      <p v-else class="gap-copy">{{ t('transcript.gap') }}</p>
    </div>
    <div class="context-line"><span>{{ t('transcript.next') }}</span><p>{{ next?.text ?? t('transcript.end') }}</p></div>
  </section>
</template>
