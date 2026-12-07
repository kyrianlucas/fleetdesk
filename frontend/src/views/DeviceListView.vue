<script setup>
/**
 * /devices - the inventory (technicians and admins).
 * Filter, then tick devices and print their QR labels in one go.
 */
import { computed, ref, watch } from 'vue'
import { RouterLink, useRouter } from 'vue-router'

import { api } from '../api'
import PagerBar from '../components/PagerBar.vue'
import { openLabelSheet } from '../labels'
import { STATUS_LABEL, timeAgo } from '../utils/devices'

const router = useRouter()

const devices = ref([]) // the current page
const count = ref(0) // devices on all pages together
const page = ref(1)
const loading = ref(true)
const error = ref('')
const search = ref('')
const warrantyOnly = ref(false)
const showRevoked = ref(false)
const selected = ref(new Set()) // kept across pages, so you can print labels from several

async function load() {
  error.value = ''
  const params = new URLSearchParams()
  if (search.value.trim()) params.set('search', search.value.trim())
  if (warrantyOnly.value) params.set('warranty', 'expiring')
  // The server filters revoked devices out (filtering in the browser would only see one page).
  if (!showRevoked.value) params.set('active', 'true')
  if (page.value > 1) params.set('page', String(page.value))
  try {
    const data = await api(`/api/devices/${params.size ? `?${params}` : ''}`)
    devices.value = data.results
    count.value = data.count
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
}

function restart() {
  if (page.value === 1) load()
  else page.value = 1 // the page watcher reloads
}

let searchTimer = null
watch(search, () => {
  clearTimeout(searchTimer)
  searchTimer = setTimeout(restart, 300)
})
watch([warrantyOnly, showRevoked], restart)
watch(page, load)
load()

const visible = computed(() => devices.value)
const printable = computed(() => visible.value.filter((d) => d.is_active))
const allSelected = computed(
  () => printable.value.length > 0 && printable.value.every((d) => selected.value.has(d.id)),
)

function toggle(id) {
  const next = new Set(selected.value)
  next.has(id) ? next.delete(id) : next.add(id)
  selected.value = next
}
/** Select or unselect everything on THIS page (selections on other pages are kept). */
function toggleAll() {
  const next = new Set(selected.value)
  for (const d of printable.value) {
    if (allSelected.value) next.delete(d.id)
    else next.add(d.id)
  }
  selected.value = next
}

async function printSelected() {
  error.value = ''
  try {
    await openLabelSheet([...selected.value])
  } catch (e) {
    error.value = e.message
  }
}

function warrantyState(device) {
  if (!device.warranty_expires) return ''
  const days = (new Date(device.warranty_expires) - Date.now()) / 86400e3
  if (days < 0) return 'ended'
  if (days <= 90) return 'soon'
  return ''
}
</script>

<template>
  <section class="page">
    <div class="page-head">
      <h1>Devices</h1>
      <button type="button" class="btn btn-primary" :disabled="selected.size === 0" @click="printSelected">
        Print QR labels{{ selected.size ? ` (${selected.size})` : '' }}
      </button>
    </div>

    <div class="toolbar">
      <input v-model="search" type="search" class="search"
             placeholder="Search hostname, serial number or asset tag…" aria-label="Search devices" />
      <label class="checkbox"><input v-model="warrantyOnly" type="checkbox" /> Warranty ending within 90 days</label>
      <label class="checkbox"><input v-model="showRevoked" type="checkbox" /> Show revoked</label>
    </div>

    <p v-if="error" class="banner banner-error" role="alert">{{ error }}</p>

    <div v-if="loading" class="empty-state">Loading devices…</div>
    <div v-else-if="visible.length === 0" class="empty-state">No devices match.</div>

    <div v-else class="table-wrap">
      <table class="table">
        <thead>
          <tr>
            <th class="check-col">
              <input type="checkbox" :checked="allSelected" aria-label="Select all devices on this page" @change="toggleAll" />
            </th>
            <th>Device</th>
            <th>Status</th>
            <th>Location</th>
            <th>Assigned to</th>
            <th>Model</th>
            <th>Warranty</th>
            <th>Last seen</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="d in visible" :key="d.id" class="clickable" :class="{ revoked: !d.is_active }"
              tabindex="0" @click="router.push({ name: 'device', params: { id: d.id } })"
              @keydown.enter="router.push({ name: 'device', params: { id: d.id } })">
            <td class="check-col" @click.stop>
              <input type="checkbox" :checked="selected.has(d.id)" :disabled="!d.is_active"
                     :aria-label="`Select ${d.hostname}`" @change="toggle(d.id)" />
            </td>
            <td>
              <RouterLink :to="{ name: 'device', params: { id: d.id } }" class="ticket-title" @click.stop>
                {{ d.hostname }}
              </RouterLink>
              <span v-if="d.asset_tag" class="ref">{{ d.asset_tag }}</span>
            </td>
            <td>
              <span v-if="!d.is_active" class="status-pill pill-revoked">Revoked</span>
              <span v-else class="status-pill" :class="`pill-${d.status}`">{{ STATUS_LABEL[d.status] }}</span>
            </td>
            <td>{{ d.location || '—' }}</td>
            <td>{{ d.assigned_to?.full_name || '—' }}</td>
            <td>{{ [d.manufacturer, d.hardware_model].filter(Boolean).join(' ') || '—' }}</td>
            <td :class="{ 'text-red': warrantyState(d) === 'ended', 'text-amber': warrantyState(d) === 'soon' }">
              {{ d.warranty_expires || '—' }}
              <span v-if="warrantyState(d) === 'ended'">(ended)</span>
              <span v-else-if="warrantyState(d) === 'soon'">(soon)</span>
            </td>
            <td class="muted">{{ timeAgo(d.last_seen_at) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <PagerBar v-if="!loading" :page="page" :count="count" @change="page = $event" />
  </section>
</template>
