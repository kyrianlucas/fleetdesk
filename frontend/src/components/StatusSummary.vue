<script setup>
import { computed } from 'vue'

import { STATUS_LABEL } from '../utils/devices'

const props = defineProps({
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

/** Share of the fleet, as a whole-number percentage. */
function percent(count) {
  return props.counts.total ? Math.round((count / props.counts.total) * 100) : 0
}

// One bar showing the whole fleet: red, then yellow, then green.
const segments = computed(() =>
  ['red', 'yellow', 'green']
    .map((key) => ({ key, count: props.counts[key] || 0 }))
    .filter((s) => s.count > 0)
    .map((s) => ({ ...s, width: (s.count / props.counts.total) * 100 })),
)
</script>

<template>
  <div class="summary-wrap">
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
        <span class="summary-top">
          <span class="summary-label">{{ card.label }}</span>
          <i v-if="card.key !== 'all'" class="summary-dot" :class="`dot-${card.key}`" aria-hidden="true"></i>
        </span>
        <span class="summary-count">{{ counts[card.countKey] }}</span>
        <span class="summary-share muted">
          {{ card.key === 'all' ? 'enrolled' : `${percent(counts[card.countKey])}% of fleet` }}
        </span>
      </button>
    </div>

    <div v-if="counts.total" class="fleet-bar">
      <div class="fleet-bar-track" role="img" :aria-label="`${percent(counts.green)}% of devices healthy`">
        <span
          v-for="s in segments"
          :key="s.key"
          class="fleet-bar-seg"
          :class="`dot-${s.key}`"
          :style="{ width: `${s.width}%` }"
          :title="`${STATUS_LABEL[s.key]}: ${s.count}`"
        ></span>
      </div>
      <span class="fleet-bar-text"
        ><strong>{{ percent(counts.green) }}%</strong> <span class="muted">healthy</span></span
      >
    </div>
  </div>
</template>
