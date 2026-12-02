<script setup>
/**
 * /tickets/:id
 *   Everyone:     the ticket, the device health snapshot, the conversation
 *   Technicians:  plus a side panel to change status / priority / assignee,
 *                 internal notes, and the change history
 */
import { computed, onUnmounted, ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'

import { api } from '../api'
import TicketBadges from '../components/TicketBadges.vue'
import { useAuthStore } from '../stores/auth'
import { STATUS_LABEL as DEVICE_STATUS_LABEL, formatUptime, timeAgo } from '../utils/devices'
import {
  CATEGORY_LABEL,
  PRIORITY_LABEL,
  STATUS_LABEL,
  assignableUsers,
  eventText,
  personName,
} from '../utils/tickets'

const auth = useAuthStore()
const route = useRoute()

const ticket = ref(null)
const staff = ref([]) // who tickets can be assigned to
const notFound = ref(false)
const error = ref('')
const saving = ref(false)

const reply = ref('')
const internal = ref(false)
const sending = ref(false)

const now = ref(Date.now())
const clock = setInterval(() => (now.value = Date.now()), 15_000)
onUnmounted(() => clearInterval(clock))

async function load() {
  try {
    ticket.value = await api(`/api/tickets/${route.params.id}/`)
  } catch (e) {
    if (e.status === 404) notFound.value = true
    else error.value = e.message
  }
}

async function loadStaff() {
  if (!auth.isTech) return
  try {
    staff.value = assignableUsers(await api('/api/users/'))
  } catch {
    staff.value = [] // the page still works; only the assignee list is missing
  }
}

watch(() => route.params.id, load, { immediate: true })
loadStaff()

const isClosed = computed(() => ticket.value?.status === 'closed')

/** PATCH the ticket (staff only) and show the server's answer. */
async function change(fields) {
  saving.value = true
  error.value = ''
  try {
    ticket.value = await api(`/api/tickets/${ticket.value.id}/`, { method: 'PATCH', body: fields })
  } catch (e) {
    error.value = e.message
    await load() // put the dropdowns back to what's really saved
  } finally {
    saving.value = false
  }
}

async function sendReply() {
  if (!reply.value.trim()) return
  sending.value = true
  error.value = ''
  try {
    await api(`/api/tickets/${ticket.value.id}/comments/`, {
      method: 'POST',
      body: { body: reply.value.trim(), is_internal: internal.value },
    })
    reply.value = ''
    internal.value = false
    await load() // the reply may also have changed the status (e.g. off hold)
  } catch (e) {
    error.value = e.message
  } finally {
    sending.value = false
  }
}

const snapshot = computed(() => ticket.value?.device_snapshot)
</script>

<template>
  <section class="page">
    <RouterLink :to="{ name: 'tickets' }" class="back">← All tickets</RouterLink>

    <div v-if="notFound" class="empty-state">
      <p><strong>Ticket not found.</strong></p>
      <p class="muted">It doesn't exist, or it belongs to someone else.</p>
    </div>
    <div v-else-if="!ticket" class="empty-state">{{ error || 'Loading ticket…' }}</div>

    <template v-else>
      <header class="ticket-head">
        <p class="ref">
          {{ ticket.reference }} · {{ CATEGORY_LABEL[ticket.category] }}
          <span v-if="ticket.source === 'automatic'" class="auto-tag">created by monitoring</span>
        </p>
        <h1>{{ ticket.title }}</h1>
        <TicketBadges :ticket="ticket" :now="now" />
      </header>

      <p v-if="error" class="banner banner-error" role="alert">{{ error }}</p>

      <div class="ticket-layout">
        <div class="ticket-main">
          <article class="card">
            <p class="meta">
              Reported by <strong>{{ ticket.requester ? personName(ticket.requester) : 'FleetDesk monitoring' }}</strong>
              · {{ timeAgo(ticket.created_at, now) }}
            </p>
            <p class="description">{{ ticket.description || 'No description given.' }}</p>
          </article>

          <article v-if="snapshot" class="card snapshot">
            <h2>
              Device health when reported
              <span class="muted small">· {{ snapshot.hostname }}, captured {{ timeAgo(snapshot.captured_at, now) }}</span>
            </h2>
            <p>
              <span class="status-pill" :class="`pill-${snapshot.status}`">{{ DEVICE_STATUS_LABEL[snapshot.status] }}</span>
              <span v-for="r in snapshot.status_reasons" :key="r.code" class="reason-chip">{{ r.message }}</span>
            </p>
            <dl v-if="snapshot.metrics" class="facts">
              <div><dt>CPU</dt><dd>{{ Math.round(snapshot.metrics.cpu_percent) }}%</dd></div>
              <div><dt>RAM</dt><dd>{{ Math.round(snapshot.metrics.ram_percent) }}%</dd></div>
              <div><dt>Disk</dt><dd>{{ Math.round(snapshot.metrics.disk_percent) }}%</dd></div>
              <div><dt>Uptime</dt><dd>{{ formatUptime(snapshot.metrics.uptime_seconds) }}</dd></div>
              <div><dt>User</dt><dd>{{ snapshot.metrics.logged_in_user || '—' }}</dd></div>
              <div><dt>OS</dt><dd>{{ snapshot.os_version || '—' }}</dd></div>
            </dl>
            <p v-else class="muted">The device had not reported any health data yet.</p>
          </article>

          <h2 class="section-title">Conversation</h2>
          <ol class="thread">
            <li v-if="ticket.comments.length === 0" class="muted">No replies yet.</li>
            <li v-for="c in ticket.comments" :key="c.id" class="comment" :class="{ internal: c.is_internal }">
              <p class="meta">
                <strong>{{ c.author ? personName(c.author) : 'FleetDesk' }}</strong>
                · {{ timeAgo(c.created_at, now) }}
                <span v-if="c.is_internal" class="internal-tag">Internal note: staff only</span>
              </p>
              <p class="body">{{ c.body }}</p>
            </li>
          </ol>

          <form v-if="!isClosed" class="card reply" @submit.prevent="sendReply">
            <label for="reply" class="sr-only">Your reply</label>
            <textarea id="reply" v-model="reply" rows="3"
                      :placeholder="internal ? 'Internal note (only IT staff will see this)…' : 'Write a reply…'"></textarea>
            <div class="form-actions">
              <label v-if="auth.isTech" class="checkbox">
                <input v-model="internal" type="checkbox" /> Internal note
              </label>
              <button type="submit" class="btn btn-primary" :disabled="sending || !reply.trim()">
                {{ sending ? 'Sending…' : internal ? 'Add note' : 'Send reply' }}
              </button>
            </div>
          </form>
          <p v-else class="muted">This ticket is closed, so it can't get new replies.</p>
        </div>

        <aside v-if="auth.isTech" class="ticket-side">
          <div class="card side-panel">
            <h2>Manage</h2>

            <label for="status">Status</label>
            <select id="status" :value="ticket.status" :disabled="saving || isClosed"
                    @change="change({ status: $event.target.value })">
              <option :value="ticket.status">{{ STATUS_LABEL[ticket.status] }}</option>
              <!-- Only the moves the server allows from here. -->
              <option v-for="s in ticket.allowed_statuses" :key="s" :value="s">{{ STATUS_LABEL[s] }}</option>
            </select>

            <label for="priority">Priority</label>
            <select id="priority" :value="ticket.priority" :disabled="saving || isClosed"
                    @change="change({ priority: $event.target.value })">
              <option v-for="(label, value) in PRIORITY_LABEL" :key="value" :value="value">{{ label }}</option>
            </select>

            <label for="assignee">Assigned to</label>
            <select id="assignee" :value="ticket.assignee?.id ?? ''" :disabled="saving || isClosed"
                    @change="change({ assignee: $event.target.value ? Number($event.target.value) : null })">
              <option value="">Nobody</option>
              <option v-for="u in staff" :key="u.id" :value="u.id">
                {{ [u.first_name, u.last_name].filter(Boolean).join(' ') || u.username }}
              </option>
            </select>
            <button
              v-if="!isClosed && ticket.assignee?.id !== auth.user.id"
              type="button" class="btn btn-secondary btn-block" :disabled="saving"
              @click="change({ assignee: auth.user.id })"
            >
              Assign to me
            </button>

            <dl class="facts compact">
              <div><dt>SLA due</dt><dd>{{ new Date(ticket.sla.due_at).toLocaleString() }}</dd></div>
              <div><dt>Target</dt><dd>{{ ticket.sla.target_hours }} h</dd></div>
              <div v-if="ticket.device_hostname"><dt>Device</dt>
                <dd><RouterLink :to="{ name: 'device', params: { id: ticket.device } }">{{ ticket.device_hostname }}</RouterLink></dd>
              </div>
            </dl>
          </div>

          <div class="card side-panel">
            <h2>History</h2>
            <ol class="history">
              <li v-for="(e, i) in ticket.events" :key="i">
                <span>{{ eventText(e) }}</span>
                <span class="muted small">{{ timeAgo(e.created_at, now) }}</span>
              </li>
            </ol>
          </div>
        </aside>
      </div>
    </template>
  </section>
</template>
