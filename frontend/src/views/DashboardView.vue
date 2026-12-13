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

function clearFilters() {
  statusFilter.value = 'all'
  query.value = ''
}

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
      <div>
        <h1>Device dashboard</h1>
        <p class="muted">Live health of every enrolled computer. Click a colour to filter.</p>
      </div>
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

    <!-- Grey placeholder tiles while the first data arrives. -->
    <div v-if="state === 'connecting'" class="grid" aria-busy="true">
      <span class="sr-only">Loading devices…</span>
      <div v-for="n in 8" :key="n" class="tile skeleton-tile" aria-hidden="true">
        <i class="skeleton" style="width: 55%"></i>
        <i class="skeleton" style="width: 80%"></i>
        <i class="skeleton"></i>
        <i class="skeleton"></i>
        <i class="skeleton"></i>
      </div>
    </div>
    <div v-else-if="counts.total === 0 && state === 'live'" class="empty-state">
      <span class="empty-icon" aria-hidden="true">🖥️</span>
      <p><strong>No devices yet.</strong></p>
      <p class="muted">Create an enrollment token and run the agent on a computer to see it here.</p>
    </div>
    <div v-else-if="visible.length === 0" class="empty-state">
      <span class="empty-icon" aria-hidden="true">🔍</span>
      <p><strong>No devices match this filter.</strong></p>
      <p>
        <button type="button" class="btn btn-link" @click="clearFilters">Clear filters</button>
      </p>
    </div>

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
