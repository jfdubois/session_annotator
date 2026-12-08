<script setup lang="ts">
import { computed } from 'vue'
import type { Segment } from '../api'
import { formatTime } from '../timeline'

const props = defineProps<{ previous?: Segment; current?: Segment; next?: Segment; target?: Segment }>()
const visible = computed(() => props.target ?? props.current)
</script>

<template>
  <section class="transcript-panel" aria-live="polite">
    <div class="context-line"><span>PREVIOUS</span><p>{{ previous?.text ?? 'Beginning of recording' }}</p></div>
    <div class="active-line" :class="{ 'is-target': target }">
      <div class="line-meta"><span>{{ target ? 'NEEDS A SPEAKER' : 'CURRENT LINE' }}</span><time v-if="visible">{{ formatTime(visible.start) }} — {{ formatTime(visible.end) }}</time></div>
      <p v-if="visible">{{ visible.text }}</p>
      <p v-else class="gap-copy">Between lines · playback continues</p>
    </div>
    <div class="context-line"><span>NEXT</span><p>{{ next?.text ?? 'End of transcript' }}</p></div>
  </section>
</template>
