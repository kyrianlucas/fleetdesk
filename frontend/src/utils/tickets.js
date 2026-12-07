/** Helpers for showing tickets. Plain functions, so they're easy to test. */

export const STATUS_LABEL = {
  new: 'New',
  open: 'Open',
  on_hold: 'On hold',
  resolved: 'Resolved',
  closed: 'Closed',
}

export const PRIORITY_LABEL = { p1: 'P1 Critical', p2: 'P2 High', p3: 'P3 Normal', p4: 'P4 Low' }

export const CATEGORY_LABEL = {
  hardware: 'Hardware',
  software: 'Software',
  network: 'Network',
  account: 'Account / login',
  security: 'Security',
  other: 'Other',
}

/** 7500 -> "2h 5m", 90000 -> "1d 1h", 45 -> "under 1m". */
export function formatDuration(totalSeconds) {
  const seconds = Math.abs(Math.round(totalSeconds))
  const days = Math.floor(seconds / 86400)
  const hours = Math.floor((seconds % 86400) / 3600)
  const minutes = Math.floor((seconds % 3600) / 60)
  if (days) return `${days}d ${hours}h`
  if (hours) return `${hours}h ${minutes}m`
  if (minutes) return `${minutes}m`
  return 'under 1m'
}

/**
 * The SLA badge: { text, tone }. tone is green / yellow / red / grey.
 * The time left is counted from `due_at` and the current time, so the badge
 * keeps counting down while the page is open (the server sends it once).
 */
export function slaInfo(sla, now = Date.now()) {
  if (!sla) return { text: '', tone: 'grey' }
  switch (sla.state) {
    case 'met':
      return { text: 'SLA met', tone: 'green' }
    case 'paused':
      return { text: `Paused · ${formatDuration(sla.seconds_remaining)} left`, tone: 'grey' }
    default: {
      const left = (new Date(sla.due_at).getTime() - now) / 1000
      if (left < 0) {
        return { text: `Breached ${formatDuration(left)} ago`, tone: 'red' }
      }
      const atRisk = left < sla.target_hours * 3600 * 0.25
      return { text: `${formatDuration(left)} left`, tone: atRisk ? 'yellow' : 'green' }
    }
  }
}

/** One line of ticket history, e.g. "sam changed status from Open to Resolved". */
export function eventText(event) {
  const who = event.actor || 'FleetDesk'
  if (event.field === 'created') return `${who} created the ticket`
  const from = event.old_value || 'nobody'
  const to = event.new_value || 'nobody'
  return `${who} changed ${event.field} from ${from} to ${to}`
}

/** Users that tickets can be assigned to: active technicians and admins. */
export function assignableUsers(users) {
  return users
    .filter((u) => u.is_active && (u.role === 'technician' || u.role === 'admin'))
    .sort((a, b) => a.username.localeCompare(b.username))
}

export function personName(user) {
  if (!user) return '—'
  return user.full_name || user.username
}
