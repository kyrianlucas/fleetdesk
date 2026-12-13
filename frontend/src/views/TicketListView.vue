<script setup>
/**
 * /tickets
 *   End users:   "My tickets"
 *   Technicians: the helpdesk queue, with quick filters and search
 */
import { computed, onUnmounted, ref, watch } from 'vue'
import { RouterLink, useRouter } from 'vue-router'

import { api } from '../api'
import PagerBar from '../components/PagerBar.vue'
import TicketBadges from '../components/TicketBadges.vue'
import { useAuthStore } from '../stores/auth'
import { timeAgo } from '../utils/devices'
import { initials } from '../utils/initials'
import { personName } from '../utils/tickets'

const auth = useAuthStore()
const router = useRouter()

// Quick filters for staff. Each one is just a set of API query parameters.
const STAFF_VIEWS = [
  { key: 'open', label: 'All open', params: { open: 'true', ordering: 'sla' } },
  { key: 'mine', label: 'Assigned to me', params: { open: 'true', assignee: 'me', ordering: 'sla' } },
  { key: 'unassigned', label: 'Unassigned', params: { open: 'true', assignee: 'none', ordering: 'sla' } },
  { key: 'breached', label: 'SLA breached', params: { sla: 'breached', ordering: 'sla' } },
  { key: 'all', label: 'All tickets', params: {} },
]

const view = ref(auth.isTech ? 'open' : 'all')
const search = ref('')
const tickets = ref([]) // the current page
const count = ref(0) // tickets on all pages together
const page = ref(1)
const loading = ref(true)
const error = ref('')

const params = computed(() => {
  const base = auth.isTech ? STAFF_VIEWS.find((v) => v.key === view.value).params : {}
  const text = search.value.trim()
  const withSearch = text ? { ...base, search: text } : base
  return page.value > 1 ? { ...withSearch, page: String(page.value) } : withSearch
})

async function load() {
  error.value = ''
  try {
    const query = new URLSearchParams(params.value).toString()
    const data = await api(`/api/tickets/${query ? `?${query}` : ''}`)
    tickets.value = data.results
    count.value = data.count
  } catch (e) {
    if (e.status === 404 && page.value > 1) {
      page.value = 1 // the page we were on no longer exists (tickets were closed)
      return
    }
    error.value = e.message
  } finally {
    loading.value = false
  }
}

// Reload when a filter changes (search waits until typing pauses); start again at page 1.
let searchTimer = null
watch(view, () => (page.value === 1 ? load() : (page.value = 1)))
watch(search, () => {
  clearTimeout(searchTimer)
  searchTimer = setTimeout(() => (page.value === 1 ? load() : (page.value = 1)), 300)
})
watch(page, load)
load()

// Keep the queue fresh: reload every 30s, and tick the SLA countdowns every 15s.
const now = ref(Date.now())
const refresher = setInterval(load, 30_000)
const clock = setInterval(() => (now.value = Date.now()), 15_000)
onUnmounted(() => {
  clearInterval(refresher)
  clearInterval(clock)
  clearTimeout(searchTimer)
})

function open(ticket) {
  router.push({ name: 'ticket', params: { id: ticket.id } })
}
</script>

<template>
  <section class="page">
    <div class="page-head">
      <h1>{{ auth.isTech ? 'Helpdesk queue' : 'My tickets' }}</h1>
      <RouterLink :to="{ name: 'ticket-new' }" class="btn btn-primary">New ticket</RouterLink>
    </div>

    <div class="toolbar">
      <div v-if="auth.isTech" class="tabs" role="tablist" aria-label="Ticket views">
        <button
          v-for="v in STAFF_VIEWS"
          :key="v.key"
          type="button"
          role="tab"
          class="tab"
          :class="{ active: view === v.key }"
          :aria-selected="view === v.key"
          @click="view = v.key"
        >
          {{ v.label }}
        </button>
      </div>
      <input
        v-model="search"
        type="search"
        class="search"
        placeholder="Search title, description or FD-number…"
        aria-label="Search tickets"
      />
    </div>

    <p v-if="error" class="banner banner-error" role="alert">{{ error }}</p>

    <div v-if="loading" class="table-wrap" aria-busy="true">
      <span class="sr-only">Loading tickets…</span>
      <div class="skeleton-table" aria-hidden="true">
        <i v-for="n in 6" :key="n" class="skeleton"></i>
      </div>
    </div>
    <div v-else-if="tickets.length === 0" class="empty-state">
      <template v-if="search.trim()">
        <span class="empty-icon" aria-hidden="true">🔍</span>
        <p>No tickets match “{{ search.trim() }}”.</p>
      </template>
      <template v-else-if="auth.isTech">
        <span class="empty-icon" aria-hidden="true">🎉</span>
        <p><strong>Nothing here: this queue is clear.</strong></p>
      </template>
      <template v-else>
        <p><strong>You haven't reported any problems yet.</strong></p>
        <p class="muted">Something not working? Click “New ticket”.</p>
      </template>
    </div>

    <div v-else class="table-wrap">
      <table class="table">
        <thead>
          <tr>
            <th>Ticket</th>
            <th>Status</th>
            <th v-if="auth.isTech">Requester</th>
            <th>Device</th>
            <th>Assigned to</th>
            <th>Opened</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="ticket in tickets"
            :key="ticket.id"
            tabindex="0"
            class="clickable"
            @click="open(ticket)"
            @keydown.enter="open(ticket)"
          >
            <td>
              <span class="ref">{{ ticket.reference }}</span>
              <RouterLink :to="{ name: 'ticket', params: { id: ticket.id } }" class="ticket-title" @click.stop>
                {{ ticket.title }}
              </RouterLink>
              <span v-if="ticket.source === 'automatic'" class="auto-tag" title="Created by a monitoring rule">auto</span>
            </td>
            <td><TicketBadges :ticket="ticket" :now="now" /></td>
            <td v-if="auth.isTech">
              <span v-if="ticket.requester" class="person">
                <span class="avatar avatar-sm" aria-hidden="true">{{ initials(personName(ticket.requester)) }}</span>
                {{ personName(ticket.requester) }}
              </span>
              <span v-else class="person muted">
                <span class="avatar avatar-sm avatar-bot" aria-hidden="true">⚙</span>Monitoring
              </span>
            </td>
            <td>
              <span v-if="ticket.device_hostname" class="device-chip">{{ ticket.device_hostname }}</span>
              <span v-else class="muted">—</span>
            </td>
            <td>
              <span v-if="ticket.assignee" class="person">
                <span class="avatar avatar-sm" aria-hidden="true">{{ initials(personName(ticket.assignee)) }}</span>
                {{ personName(ticket.assignee) }}
              </span>
              <span v-else class="muted">Unassigned</span>
            </td>
            <td class="muted" :title="ticket.created_at">{{ timeAgo(ticket.created_at, now) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <PagerBar v-if="!loading" :page="page" :count="count" @change="page = $event" />
  </section>
</template>
