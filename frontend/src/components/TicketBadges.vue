<script setup>
/** Status, priority and SLA "pills" used on the list and the detail page. */
import { computed } from 'vue'

import { PRIORITY_LABEL, STATUS_LABEL, slaInfo } from '../utils/tickets'

const props = defineProps({
  ticket: { type: Object, required: true },
  now: { type: Number, default: () => Date.now() },
  show: { type: Array, default: () => ['status', 'priority', 'sla'] },
})

const sla = computed(() => slaInfo(props.ticket.sla, props.now))
</script>

<template>
  <span class="badges">
    <span v-if="show.includes('status')" class="badge" :class="`status-${ticket.status}`">
      {{ STATUS_LABEL[ticket.status] }}
    </span>
    <span v-if="show.includes('priority')" class="badge" :class="`prio-${ticket.priority}`">
      {{ PRIORITY_LABEL[ticket.priority] }}
    </span>
    <span v-if="show.includes('sla') && sla.text" class="badge" :class="`tone-${sla.tone}`">
      {{ sla.text }}
    </span>
  </span>
</template>
