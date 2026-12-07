<script setup>
/**
 * The full device page for technicians: live health, health history chart,
 * the device's tickets, asset details (editable) and the QR label.
 */
import { computed, onUnmounted, reactive, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'

import { api } from '../api'
import { openLabelSheet } from '../labels'
import { useAuthStore } from '../stores/auth'
import { STATUS_LABEL, formatUptime, metricLevel, timeAgo } from '../utils/devices'
import HealthChart from './HealthChart.vue'
import MetricBar from './MetricBar.vue'
import SecurityCard from './SecurityCard.vue'
import TicketBadges from './TicketBadges.vue'

const props = defineProps({ deviceId: { type: String, required: true } })
const emit = defineEmits(['not-found'])

const auth = useAuthStore()
const isAdmin = computed(() => auth.user?.role === 'admin')

const device = ref(null)
const history = ref([])
const hours = ref(1)
const tickets = ref([])
const users = ref([])
const qrUrl = ref('')
const error = ref('')
const now = ref(Date.now())

// --- Loading --------------------------------------------------------------
async function loadDevice() {
  try {
    device.value = await api(`/api/devices/${props.deviceId}/`)
  } catch (e) {
    if (e.status === 404) emit('not-found')
    else error.value = e.message
  }
}

async function loadHistory() {
  history.value = await api(`/api/devices/${props.deviceId}/snapshots/?hours=${hours.value}`).catch(() => [])
}

async function loadTickets() {
  // The newest 50 tickets for this device (the list is paged).
  tickets.value = await api(`/api/tickets/?device=${props.deviceId}`)
    .then((data) => data.results)
    .catch(() => [])
}

async function loadQr() {
  try {
    const blob = await api(`/api/devices/${props.deviceId}/qr/`, { as: 'blob' })
    if (qrUrl.value) URL.revokeObjectURL(qrUrl.value)
    qrUrl.value = URL.createObjectURL(blob)
  } catch {
    qrUrl.value = ''
  }
}

async function loadAll() {
  await loadDevice()
  if (!device.value) return
  await Promise.all([loadHistory(), loadTickets(), loadQr()])
  users.value = await api('/api/users/').catch(() => [])
}

watch(() => props.deviceId, loadAll, { immediate: true })
watch(hours, loadHistory)

// Refresh the health part every 30 seconds while the page is open.
const timer = setInterval(() => {
  now.value = Date.now()
  loadDevice()
  loadHistory()
}, 30_000)
onUnmounted(() => {
  clearInterval(timer)
  if (qrUrl.value) URL.revokeObjectURL(qrUrl.value)
})

const snap = computed(() => device.value?.latest_snapshot)
const openTickets = computed(() => tickets.value.filter((t) => ['new', 'open', 'on_hold'].includes(t.status)))
const warrantyEnded = computed(
  () => device.value?.warranty_expires && new Date(device.value.warranty_expires) < new Date(),
)

// --- Editing asset details --------------------------------------------------
const editing = ref(false)
const saving = ref(false)
const form = reactive({})
const fieldErrors = ref({})
const ASSET_FIELDS = [
  'asset_tag', 'location', 'assigned_to', 'manufacturer', 'hardware_model',
  'serial_number', 'purchase_date', 'warranty_expires', 'notes',
]

function startEditing() {
  for (const field of ASSET_FIELDS) {
    form[field] = field === 'assigned_to' ? (device.value.assigned_to?.id ?? '') : (device.value[field] ?? '')
  }
  fieldErrors.value = {}
  editing.value = true
}

async function save() {
  saving.value = true
  fieldErrors.value = {}
  const body = { ...form }
  body.assigned_to = body.assigned_to === '' ? null : Number(body.assigned_to)
  for (const date of ['purchase_date', 'warranty_expires']) body[date] = body[date] || null
  try {
    device.value = await api(`/api/devices/${props.deviceId}/`, { method: 'PATCH', body })
    editing.value = false
  } catch (e) {
    // Show each problem next to its field ("Already used by LIB-PC-02").
    if (e.status === 400 && e.data && typeof e.data === 'object') fieldErrors.value = e.data
    else error.value = e.message
  } finally {
    saving.value = false
  }
}

function fieldError(name) {
  const value = fieldErrors.value[name]
  return Array.isArray(value) ? value[0] : value
}

const activeUsers = computed(() => users.value.filter((u) => u.is_active))

// --- Actions ------------------------------------------------------------------
async function printLabel() {
  error.value = ''
  try {
    await openLabelSheet([props.deviceId])
  } catch (e) {
    error.value = e.message
  }
}

async function revoke() {
  const ok = window.confirm(
    `Revoke ${device.value.hostname}?\n\nIts agent will be refused from now on (for example ` +
      'if the laptop was stolen). This cannot be undone: the computer would have to enroll again.',
  )
  if (!ok) return
  try {
    device.value = await api(`/api/devices/${props.deviceId}/revoke/`, { method: 'POST' })
  } catch (e) {
    error.value = e.message
  }
}
</script>

<template>
  <div v-if="!device" class="empty-state">{{ error || 'Loading device…' }}</div>

  <template v-else>
    <header class="device-head">
      <div>
        <p class="ref">{{ device.platform }} · {{ device.os_version || 'unknown OS' }} · agent {{ device.agent_version || '?' }}</p>
        <h1>
          {{ device.hostname }}
          <span v-if="!device.is_active" class="status-pill pill-revoked">Revoked</span>
          <span v-else class="status-pill" :class="`pill-${device.status}`">{{ STATUS_LABEL[device.status] }}</span>
        </h1>
        <p class="muted">Last seen {{ timeAgo(device.last_seen_at, now) }}</p>
      </div>
      <div class="head-actions">
        <RouterLink :to="{ name: 'ticket-new', query: { device: device.id } }" class="btn btn-primary">New ticket</RouterLink>
        <button type="button" class="btn btn-secondary" @click="printLabel">Print QR label</button>
        <button v-if="isAdmin && device.is_active" type="button" class="btn btn-danger" @click="revoke">Revoke</button>
      </div>
    </header>

    <p v-if="error" class="banner banner-error" role="alert">{{ error }}</p>
    <p v-if="!device.is_active" class="banner banner-muted">
      This device's key was revoked. It no longer reports health, and its colour is not tracked.
    </p>

    <div class="device-layout">
      <div class="device-main">
        <article class="card">
          <h2>Health right now</h2>
          <ul v-if="device.status_reasons.length" class="reasons">
            <li v-for="r in device.status_reasons" :key="r.code" :class="`reason-${r.level}`">{{ r.message }}</li>
          </ul>
          <p v-else class="muted">All good: no problems detected.</p>
          <div class="tile-metrics">
            <MetricBar label="CPU" :value="snap?.cpu_percent ?? null" :level="metricLevel(device, 'cpu')" />
            <MetricBar label="RAM" :value="snap?.ram_percent ?? null" :level="metricLevel(device, 'ram')" />
            <MetricBar label="Disk" :value="snap?.disk_percent ?? null" :level="metricLevel(device, 'disk')" />
          </div>
          <dl class="facts">
            <div><dt>Logged-in user</dt><dd>{{ snap?.logged_in_user || '—' }}</dd></div>
            <div><dt>Uptime</dt><dd>{{ formatUptime(snap?.uptime_seconds) }}</dd></div>
            <div><dt>Enrolled</dt><dd>{{ new Date(device.enrolled_at).toLocaleDateString() }}</dd></div>
          </dl>
        </article>

        <SecurityCard :security="device.security" :now="now" />

        <article class="card">
          <div class="card-head">
            <h2>Health history</h2>
            <div class="tabs small-tabs" role="tablist" aria-label="Time range">
              <button v-for="h in [1, 24, 168]" :key="h" type="button" role="tab" class="tab"
                      :class="{ active: hours === h }" :aria-selected="hours === h" @click="hours = h">
                {{ h === 1 ? '1 hour' : h === 24 ? '24 hours' : '7 days' }}
              </button>
            </div>
          </div>
          <HealthChart :points="history" />
        </article>

        <article class="card">
          <div class="card-head">
            <h2>Tickets <span class="muted small">({{ openTickets.length }} open)</span></h2>
          </div>
          <p v-if="tickets.length === 0" class="muted">No tickets for this device.</p>
          <ul v-else class="ticket-mini-list">
            <li v-for="t in tickets" :key="t.id">
              <RouterLink :to="{ name: 'ticket', params: { id: t.id } }">
                <span class="ref">{{ t.reference }}</span> {{ t.title }}
              </RouterLink>
              <TicketBadges :ticket="t" :now="now" :show="['status', 'sla']" />
            </li>
          </ul>
        </article>
      </div>

      <aside class="device-side">
        <article class="card">
          <div class="card-head">
            <h2>Asset details</h2>
            <button v-if="!editing" type="button" class="btn btn-link" @click="startEditing">Edit</button>
          </div>

          <dl v-if="!editing" class="facts compact">
            <div><dt>Asset tag</dt><dd>{{ device.asset_tag || '—' }}</dd></div>
            <div><dt>Location</dt><dd>{{ device.location || '—' }}</dd></div>
            <div><dt>Assigned to</dt><dd>{{ device.assigned_to?.full_name || '—' }}</dd></div>
            <div><dt>Model</dt><dd>{{ [device.manufacturer, device.hardware_model].filter(Boolean).join(' ') || '—' }}</dd></div>
            <div><dt>Serial number</dt><dd>{{ device.serial_number || '—' }}</dd></div>
            <div><dt>Purchased</dt><dd>{{ device.purchase_date || '—' }}</dd></div>
            <div>
              <dt>Warranty until</dt>
              <dd :class="{ 'text-red': warrantyEnded }">
                {{ device.warranty_expires || '—' }}<span v-if="warrantyEnded"> (ended)</span>
              </dd>
            </div>
            <div v-if="device.notes"><dt>Notes</dt><dd class="pre">{{ device.notes }}</dd></div>
          </dl>

          <form v-else class="asset-form" @submit.prevent="save">
            <template v-for="f in [
              ['asset_tag', 'Asset tag'], ['location', 'Location'], ['manufacturer', 'Manufacturer'],
              ['hardware_model', 'Model'], ['serial_number', 'Serial number'],
            ]" :key="f[0]">
              <label :for="`f-${f[0]}`">{{ f[1] }}</label>
              <input :id="`f-${f[0]}`" v-model="form[f[0]]" :aria-invalid="!!fieldError(f[0])" />
              <small v-if="fieldError(f[0])" class="field-error">{{ fieldError(f[0]) }}</small>
            </template>

            <label for="f-assigned_to">Assigned to</label>
            <select id="f-assigned_to" v-model="form.assigned_to">
              <option value="">Nobody</option>
              <option v-for="u in activeUsers" :key="u.id" :value="u.id">
                {{ [u.first_name, u.last_name].filter(Boolean).join(' ') || u.username }}
              </option>
            </select>

            <label for="f-purchase_date">Purchased</label>
            <input id="f-purchase_date" v-model="form.purchase_date" type="date" />
            <label for="f-warranty_expires">Warranty until</label>
            <input id="f-warranty_expires" v-model="form.warranty_expires" type="date" />
            <small v-if="fieldError('warranty_expires')" class="field-error">{{ fieldError('warranty_expires') }}</small>

            <label for="f-notes">Notes</label>
            <textarea id="f-notes" v-model="form.notes" rows="3"></textarea>

            <div class="form-actions">
              <button type="button" class="btn btn-secondary" @click="editing = false">Cancel</button>
              <button type="submit" class="btn btn-primary" :disabled="saving">{{ saving ? 'Saving…' : 'Save' }}</button>
            </div>
          </form>
        </article>

        <article class="card qr-card">
          <h2>QR label</h2>
          <img v-if="qrUrl" :src="qrUrl" :alt="`QR code that opens the page for ${device.hostname}`" />
          <p class="muted small">Scanning it opens this page. Teachers see a "report a problem" page instead.</p>
        </article>
      </aside>
    </div>
  </template>
</template>
