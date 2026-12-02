/** Small helpers for showing devices. Plain functions, so they're easy to test. */

export const STATUSES = ['red', 'yellow', 'green']
export const STATUS_LABEL = { red: 'Critical', yellow: 'Warning', green: 'Healthy' }
const STATUS_ORDER = { red: 0, yellow: 1, green: 2 }

/** Problems first (red, then yellow), then alphabetical. */
export function sortDevices(devices) {
  return [...devices].sort(
    (a, b) =>
      STATUS_ORDER[a.status] - STATUS_ORDER[b.status] || a.hostname.localeCompare(b.hostname),
  )
}

export function countByStatus(devices) {
  const counts = { red: 0, yellow: 0, green: 0, total: devices.length }
  for (const device of devices) counts[device.status] += 1
  return counts
}

/** Filter by colour and by text (hostname, location, asset tag or logged-in user). */
export function filterDevices(devices, { status = 'all', query = '' } = {}) {
  const text = query.trim().toLowerCase()
  return devices.filter((device) => {
    if (status !== 'all' && device.status !== status) return false
    if (!text) return true
    const haystack = [
      device.hostname,
      device.location,
      device.asset_tag,
      device.latest_snapshot?.logged_in_user,
    ]
    return haystack.some((value) => value && value.toLowerCase().includes(text))
  })
}

/** "just now", "45s ago", "3 min ago", "2 h ago", "4 days ago", "never". */
export function timeAgo(isoDate, now = Date.now()) {
  if (!isoDate) return 'never'
  const seconds = Math.max(0, Math.round((now - new Date(isoDate).getTime()) / 1000))
  if (seconds < 10) return 'just now'
  if (seconds < 60) return `${seconds}s ago`
  if (seconds < 3600) return `${Math.floor(seconds / 60)} min ago`
  if (seconds < 86400) return `${Math.floor(seconds / 3600)} h ago`
  const days = Math.floor(seconds / 86400)
  return `${days} day${days === 1 ? '' : 's'} ago`
}

/** 266400 -> "3d 2h". */
export function formatUptime(seconds) {
  if (seconds == null) return '–'
  const days = Math.floor(seconds / 86400)
  const hours = Math.floor((seconds % 86400) / 3600)
  const minutes = Math.floor((seconds % 3600) / 60)
  if (days) return `${days}d ${hours}h`
  if (hours) return `${hours}h ${minutes}m`
  return `${minutes}m`
}

/**
 * How worrying a metric is, according to the SERVER's reasons (so the colours
 * always agree with the server's thresholds): 'red', 'yellow' or ''.
 */
export function metricLevel(device, metric) {
  const reason = (device.status_reasons || []).find((r) => r.code.startsWith(metric))
  return reason ? reason.level : ''
}
