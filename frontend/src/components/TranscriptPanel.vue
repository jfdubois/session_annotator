<script setup lang="ts">
import { computed } from 'vue'
import type { Segment } from '../api'
import { formatTime } from '../timeline'

const props = defineProps<{ previous?: Segment; current?: Segment; next?: Segment; target?: Segment; correction?: string; corrected?: boolean; showOriginal?: boolean }>()
const emit = defineEmits<{ 'toggle-original': [] }>()
const visible = computed(() => props.target ?? props.current)
const hasCorrection = computed(() => !!props.corrected)
</script>

<template>
  <section class="transcript-panel" aria-live="polite">
    <div class="context-line"><span>PREVIOUS</span><p>{{ previous?.text ?? 'Beginning of recording' }}</p></div>
    <div class="active-line" :class="{ 'is-target': target }">
      <div class="line-meta"><span>{{ target ? 'NEEDS A SPEAKER' : 'CURRENT LINE' }}</span><time v-if="visible">{{ formatTime(visible.start) }} — {{ formatTime(visible.end) }}</time></div>
      <div v-if="visible" class="active-transcript-text"><p>{{ showOriginal || !hasCorrection ? visible.text : correction }}</p><button v-if="hasCorrection" type="button" class="edited-badge" :aria-label="showOriginal ? 'Show corrected wording' : 'Show original wording'" @click="emit('toggle-original')">{{ showOriginal ? 'Original' : 'Edited' }}</button></div>
      <p v-else class="gap-copy">Between lines · playback continues</p>
    </div>
    <div class="context-line"><span>NEXT</span><p>{{ next?.text ?? 'End of transcript' }}</p></div>
  </section>
</template>
