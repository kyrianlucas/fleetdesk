<script setup>
import { computed, ref, watch } from 'vue'

import { STATUS_LABEL, formatUptime, metricLevel, timeAgo } from '../utils/devices'
import MetricBar from './MetricBar.vue'

const props = defineProps({
  device: { type: Object, required: true },
  now: { type: Number, default: () => Date.now() }, // passed in so "x ago" updates
})

const snap = computed(() => props.device.latest_snapshot)
const headline = computed(() => props.device.status_reasons?.[0]?.message || 'All good')
const extraReasons = computed(() => Math.max(0, (props.device.status_reasons?.length || 0) - 1))

// Briefly highlight the tile whenever a new update for this device arrives.
const flash = ref(false)
let flashTimer = null
watch(
  () => props.device,
  () => {
    flash.value = true
    clearTimeout(flashTimer)
    flashTimer = setTimeout(() => (flash.value = false), 900)
  },
)
</script>

<template>
  <article class="tile" :class="[`tile-${device.status}`, { flash }]">
    <header class="tile-head">
      <h3 class="tile-host" :title="device.hostname">
        <i class="status-dot" :class="`dot-${device.status}`" aria-hidden="true"></i>{{ device.hostname }}
      </h3>
      <!-- Colour AND text, so it also works for colour-blind users. -->
      <span class="status-pill" :class="`pill-${device.status}`">{{ STATUS_LABEL[device.status] }}</span>
    </header>

    <p class="tile-reason" :class="`reason-${device.status}`">
      {{ headline }}<span v-if="extraReasons" class="muted"> (+{{ extraReasons }} more)</span>
    </p>

    <div class="tile-metrics">
      <MetricBar label="CPU" :value="snap?.cpu_percent ?? null" :level="metricLevel(device, 'cpu')" />
      <MetricBar label="RAM" :value="snap?.ram_percent ?? null" :level="metricLevel(device, 'ram')" />
      <MetricBar label="Disk" :value="snap?.disk_percent ?? null" :level="metricLevel(device, 'disk')" />
    </div>

    <footer class="tile-foot">
      <span :title="device.last_seen_at || 'never'">Seen {{ timeAgo(device.last_seen_at, now) }}</span>
      <span v-if="snap?.logged_in_user"><span class="muted">User</span> {{ snap.logged_in_user }}</span>
      <span v-if="device.location"><span class="muted">At</span> {{ device.location }}</span>
      <span v-if="snap"><span class="muted">Up</span> {{ formatUptime(snap.uptime_seconds) }}</span>
    </footer>
  </article>
</template>
