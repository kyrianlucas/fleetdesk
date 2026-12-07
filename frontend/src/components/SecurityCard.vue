<script setup>
/**
 * The device's security checklist: antivirus, firewall, encryption, updates, restart.
 * Each line shows OK / Problem / Unknown in words as well as with an icon,
 * so it doesn't rely on colour alone.
 */
import { computed } from 'vue'

import { timeAgo } from '../utils/devices'

const props = defineProps({
  security: { type: Object, default: null }, // device.security from the API
  now: { type: Number, default: () => Date.now() },
})

/** Each check: label, value -> 'ok' | 'problem' | 'unknown', and a detail text. */
const CHECKS = [
  { key: 'antivirus_enabled', label: 'Antivirus', ok: 'Real-time protection on', bad: 'Turned off' },
  { key: 'antivirus_up_to_date', label: 'Virus definitions', ok: 'Up to date', bad: 'Out of date' },
  { key: 'firewall_enabled', label: 'Firewall', ok: 'On', bad: 'Off' },
  { key: 'disk_encrypted', label: 'Disk encryption', ok: 'Encrypted', bad: 'Not encrypted' },
  { key: 'reboot_pending', label: 'Restart', ok: 'Not needed', bad: 'Needed to finish updates', invert: true },
]

const rows = computed(() => {
  const s = props.security
  if (!s) return []
  const list = CHECKS.map((check) => {
    const value = s[check.key]
    if (value === null || value === undefined) {
      return { label: check.label, state: 'unknown', text: "Can't check on this device" }
    }
    const good = check.invert ? !value : value
    return { label: check.label, state: good ? 'ok' : 'problem', text: good ? check.ok : check.bad }
  })
  const days = s.days_since_update
  list.push(
    days === null || days === undefined
      ? { label: 'Updates', state: 'unknown', text: "Can't check on this device" }
      : {
          label: 'Updates',
          state: days > s.update_max_days ? 'problem' : 'ok',
          text: `Last installed ${days === 0 ? 'today' : `${days} day${days === 1 ? '' : 's'} ago`}`,
        },
  )
  return list
})

const ICON = { ok: '✓', problem: '✕', unknown: '?' }
const WORD = { ok: 'OK', problem: 'Problem', unknown: 'Unknown' }
</script>

<template>
  <article class="card">
    <div class="card-head">
      <h2>Security</h2>
      <span v-if="security?.checked_at" class="muted small">checked {{ timeAgo(security.checked_at, now) }}</span>
    </div>
    <p v-if="!rows.length" class="muted">No security report yet. The agent checks once an hour.</p>
    <ul v-else class="checklist">
      <li v-for="row in rows" :key="row.label" :class="`check-${row.state}`">
        <span class="check-icon" aria-hidden="true">{{ ICON[row.state] }}</span>
        <span class="check-label">{{ row.label }}</span>
        <span class="check-text">
          <span class="sr-only">{{ WORD[row.state] }}: </span>{{ row.text }}
        </span>
      </li>
    </ul>
  </article>
</template>
