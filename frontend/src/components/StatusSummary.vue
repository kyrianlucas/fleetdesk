<script setup>
import { STATUS_LABEL } from '../utils/devices'

defineProps({
  counts: { type: Object, required: true }, // { red, yellow, green, total }
  selected: { type: String, default: 'all' },
})
const emit = defineEmits(['select'])

const cards = [
  { key: 'all', label: 'All devices', countKey: 'total' },
  { key: 'red', label: STATUS_LABEL.red, countKey: 'red' },
  { key: 'yellow', label: STATUS_LABEL.yellow, countKey: 'yellow' },
  { key: 'green', label: STATUS_LABEL.green, countKey: 'green' },
]
</script>

<template>
  <div class="summary" role="group" aria-label="Filter by status">
    <button
      v-for="card in cards"
      :key="card.key"
      type="button"
      class="summary-card"
      :class="[`summary-${card.key}`, { active: selected === card.key }]"
      :aria-pressed="selected === card.key"
      @click="emit('select', card.key)"
    >
      <span class="summary-count">{{ counts[card.countKey] }}</span>
      <span class="summary-label">{{ card.label }}</span>
    </button>
  </div>
</template>
