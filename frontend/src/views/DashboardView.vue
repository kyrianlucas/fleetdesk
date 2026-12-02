<script setup>
import { computed, onUnmounted, ref } from 'vue'
import { RouterLink } from 'vue-router'

import DeviceTile from '../components/DeviceTile.vue'
import StatusSummary from '../components/StatusSummary.vue'
import { useDashboardSocket } from '../composables/useDashboardSocket'
import { countByStatus, filterDevices, sortDevices } from '../utils/devices'

const { devices, state, error } = useDashboardSocket()

const statusFilter = ref('all')
const query = ref('')

const all = computed(() => Object.values(devices.value))
const counts = computed(() => countByStatus(all.value))
const visible = computed(() =>
  sortDevices(filterDevices(all.value, { status: statusFilter.value, query: query.value })),
)

// Tick every 5 seconds so "Seen 12s ago" keeps counting up.
const now = ref(Date.now())
const clock = setInterval(() => (now.value = Date.now()), 5000)
onUnmounted(() => clearInterval(clock))

const connectionText = {
  connecting: 'Connecting…',
  live: 'Live',
  reconnecting: 'Reconnecting…',
  error: 'Disconnected',
}
</script>

<template>
  <section class="page">
    <div class="page-head">
      <h1>Device dashboard</h1>
      <span class="connection" :class="`connection-${state}`" role="status">
        <i aria-hidden="true"></i>{{ connectionText[state] }}
      </span>
    </div>

    <p v-if="error" class="banner banner-error" role="alert">{{ error }}</p>

    <StatusSummary :counts="counts" :selected="statusFilter" @select="statusFilter = $event" />

    <div class="toolbar">
      <input
        v-model="query"
        type="search"
        class="search"
        placeholder="Search hostname, location, asset tag or user…"
        aria-label="Search devices"
      />
      <span class="muted">{{ visible.length }} of {{ counts.total }} shown</span>
    </div>

    <div v-if="state === 'connecting'" class="empty-state">Loading devices…</div>
    <div v-else-if="counts.total === 0 && state === 'live'" class="empty-state">
      <p><strong>No devices yet.</strong></p>
      <p class="muted">Create an enrollment token and run the agent on a computer to see it here.</p>
    </div>
    <div v-else-if="visible.length === 0" class="empty-state">No devices match this filter.</div>

    <div v-else class="grid">
      <RouterLink
        v-for="device in visible"
        :key="device.id"
        :to="{ name: 'device', params: { id: device.id } }"
        class="tile-link"
        :aria-label="`Open ${device.hostname}`"
      >
        <DeviceTile :device="device" :now="now" />
      </RouterLink>
    </div>
  </section>
</template>
