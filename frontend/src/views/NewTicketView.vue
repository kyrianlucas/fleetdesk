<script setup>
/**
 * /tickets/new   (optionally ?device=<id>, used by the QR scan page)
 *
 * End users describe the problem and pick one of THEIR devices.
 * Technicians can also log a ticket for someone else (a phone call) and set priority.
 */
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { api } from '../api'
import { useAuthStore } from '../stores/auth'
import { CATEGORY_LABEL, PRIORITY_LABEL } from '../utils/tickets'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()

const form = reactive({
  title: '',
  description: '',
  category: 'other',
  device: typeof route.query.device === 'string' ? route.query.device : '',
  priority: 'p3',
  requester: '',
})
const devices = ref([]) // [{ id, hostname, location }]
const people = ref([]) // staff only: who the ticket is for
const error = ref('')
const busy = ref(false)

// A device given in the URL (from a QR scan) that isn't in the list yet,
// e.g. a shared library PC: load its name so the form can show it.
const prefilled = ref(null)

onMounted(async () => {
  try {
    if (auth.isTech) {
      const [activeDevices, users] = await Promise.all([
        // The list is paged; 200 (the maximum page) is plenty for a drop-down.
        api('/api/devices/?active=true&page_size=200'),
        api('/api/users/'),
      ])
      devices.value = activeDevices.results
      people.value = users.filter((u) => u.is_active)
    } else {
      devices.value = await api('/api/devices/mine/')
    }
    if (form.device && !devices.value.some((d) => d.id === form.device)) {
      prefilled.value = await api(`/api/devices/${form.device}/scan/`)
    }
  } catch {
    // The form still works without the lists; a bad ?device= is simply dropped.
    if (!prefilled.value) form.device = ''
  }
})

const deviceOptions = computed(() =>
  prefilled.value ? [prefilled.value, ...devices.value] : devices.value,
)

async function submit() {
  error.value = ''
  busy.value = true
  const body = {
    title: form.title.trim(),
    description: form.description.trim(),
    category: form.category,
    device: form.device || null,
  }
  if (auth.isTech) {
    body.priority = form.priority
    if (form.requester) body.requester = Number(form.requester)
  }
  try {
    const ticket = await api('/api/tickets/', { method: 'POST', body })
    await router.push({ name: 'ticket', params: { id: ticket.id } })
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <section class="page page-narrow">
    <h1>Report a problem</h1>
    <form class="card form" @submit.prevent="submit">
      <label for="title">What's wrong? <span class="muted">(short summary)</span></label>
      <input id="title" v-model="form.title" maxlength="200" required
             placeholder="e.g. Projector in room 12 shows no picture" />

      <label for="description">Details</label>
      <textarea id="description" v-model="form.description" rows="5"
                placeholder="What happened? Any error message? When did it start?"></textarea>

      <div class="form-row">
        <div>
          <label for="category">Category</label>
          <select id="category" v-model="form.category">
            <option v-for="(label, value) in CATEGORY_LABEL" :key="value" :value="value">{{ label }}</option>
          </select>
        </div>
        <div>
          <label for="device">Device <span class="muted">(optional)</span></label>
          <select id="device" v-model="form.device">
            <option value="">No specific device</option>
            <option v-for="d in deviceOptions" :key="d.id" :value="d.id">
              {{ d.hostname }}{{ d.location ? ` · ${d.location}` : '' }}
            </option>
          </select>
        </div>
      </div>

      <div v-if="auth.isTech" class="form-row">
        <div>
          <label for="priority">Priority</label>
          <select id="priority" v-model="form.priority">
            <option v-for="(label, value) in PRIORITY_LABEL" :key="value" :value="value">{{ label }}</option>
          </select>
        </div>
        <div>
          <label for="requester">On behalf of <span class="muted">(e.g. a phone call)</span></label>
          <select id="requester" v-model="form.requester">
            <option value="">Myself</option>
            <option v-for="p in people" :key="p.id" :value="String(p.id)">
              {{ [p.first_name, p.last_name].filter(Boolean).join(' ') || p.username }} ({{ p.username }})
            </option>
          </select>
        </div>
      </div>

      <p v-if="error" class="form-error" role="alert">{{ error }}</p>

      <div class="form-actions">
        <button type="button" class="btn btn-secondary" @click="router.back()">Cancel</button>
        <button type="submit" class="btn btn-primary" :disabled="busy || !form.title.trim()">
          {{ busy ? 'Sending…' : 'Submit ticket' }}
        </button>
      </div>
      <p v-if="!auth.isTech" class="muted small">
        IT will set the priority when they review your ticket.
      </p>
    </form>
  </section>
</template>
