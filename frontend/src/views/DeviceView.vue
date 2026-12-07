<script setup>
/**
 * /devices/:id  (this is the address inside every QR code label)
 *
 *   technicians/admins -> the full device page
 *   everyone else      -> a simple "report a problem with this device" page
 */
import { ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'

import { api } from '../api'
import DeviceStaffPage from '../components/DeviceStaffPage.vue'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()
const route = useRoute()

const scanned = ref(null) // end users: { id, hostname, asset_tag, location, platform }
const myTickets = ref([])
const notFound = ref(false)

async function loadForEndUser() {
  notFound.value = false
  scanned.value = null
  try {
    scanned.value = await api(`/api/devices/${route.params.id}/scan/`)
    const mine = await api(`/api/tickets/?device=${route.params.id}&open=true`)
    myTickets.value = mine.results
  } catch (e) {
    if (e.status === 404 || e.status === 400) notFound.value = true
  }
}

watch(
  () => route.params.id,
  () => {
    if (!auth.isTech) loadForEndUser()
  },
  { immediate: true },
)
</script>

<template>
  <section class="page">
    <div v-if="notFound" class="empty-state">
      <p><strong>Device not found.</strong></p>
      <p class="muted">It isn't registered in FleetDesk, or it has been retired.</p>
    </div>

    <template v-else-if="auth.isTech">
      <RouterLink :to="{ name: 'devices' }" class="back">← All devices</RouterLink>
      <DeviceStaffPage :device-id="String(route.params.id)" @not-found="notFound = true" />
    </template>

    <div v-else-if="scanned" class="scan-card card">
      <p class="muted">You scanned</p>
      <h1>{{ scanned.hostname }}</h1>
      <p class="scan-meta">
        <span v-if="scanned.location">{{ scanned.location }}</span>
        <span v-if="scanned.asset_tag">Asset {{ scanned.asset_tag }}</span>
      </p>
      <RouterLink :to="{ name: 'ticket-new', query: { device: scanned.id } }" class="btn btn-primary btn-big">
        Report a problem with this device
      </RouterLink>

      <div v-if="myTickets.length" class="scan-tickets">
        <p class="muted small">Your open tickets for this device:</p>
        <ul>
          <li v-for="t in myTickets" :key="t.id">
            <RouterLink :to="{ name: 'ticket', params: { id: t.id } }">{{ t.reference }} · {{ t.title }}</RouterLink>
          </li>
        </ul>
      </div>
    </div>
    <div v-else class="empty-state">Loading…</div>
  </section>
</template>
