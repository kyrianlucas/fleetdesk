<script setup>
/** "1–50 of 133" with Previous / Next buttons, for the paged ticket and device lists. */
import { computed } from 'vue'

const props = defineProps({
  page: { type: Number, required: true },
  count: { type: Number, required: true }, // total rows on all pages
  pageSize: { type: Number, default: 50 },
})
const emit = defineEmits(['change'])

const first = computed(() => (props.count === 0 ? 0 : (props.page - 1) * props.pageSize + 1))
const last = computed(() => Math.min(props.page * props.pageSize, props.count))
const hasPrevious = computed(() => props.page > 1)
const hasNext = computed(() => last.value < props.count)
</script>

<template>
  <nav v-if="hasPrevious || hasNext" class="pager" aria-label="Pages">
    <span class="muted">{{ first }}–{{ last }} of {{ count }}</span>
    <button type="button" class="btn btn-secondary" :disabled="!hasPrevious" @click="emit('change', page - 1)">
      ← Previous
    </button>
    <button type="button" class="btn btn-secondary" :disabled="!hasNext" @click="emit('change', page + 1)">
      Next →
    </button>
  </nav>
</template>
