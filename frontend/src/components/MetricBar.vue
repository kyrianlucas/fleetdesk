<script setup>
import { computed } from 'vue'

const props = defineProps({
  label: { type: String, required: true },
  value: { type: Number, default: null }, // percent, or null if unknown
  level: { type: String, default: '' }, // '', 'yellow' or 'red' (from the server's reasons)
})

const width = computed(() => `${Math.min(100, Math.max(0, props.value ?? 0))}%`)
const text = computed(() => (props.value == null ? '–' : `${Math.round(props.value)}%`))
</script>

<template>
  <div class="metric" :class="level && `metric-${level}`">
    <span class="metric-label">{{ label }}</span>
    <span
      class="metric-track"
      role="meter"
      :aria-label="`${label} usage`"
      aria-valuemin="0"
      aria-valuemax="100"
      :aria-valuenow="value ?? undefined"
    >
      <span class="metric-fill" :style="{ width }"></span>
    </span>
    <span class="metric-value">{{ text }}</span>
  </div>
</template>
