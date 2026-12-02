/**
 * The live connection to /ws/dashboard/.
 *
 *   connect -> send {"type":"auth","token":...} -> get "snapshot" (all devices)
 *           -> then "device.update" messages, one per check-in, forever
 *
 * If the connection drops (Wi-Fi blip, server restart), we reconnect by
 * ourselves, waiting a bit longer each time (1s, 2s, 4s ... max 30s): the
 * same "exponential backoff" idea the agent uses.
 *
 * Close codes from the server:
 *   4001 = token invalid/expired -> refresh the token, then reconnect
 *   4003 = this account isn't allowed -> stop, show a message
 */
import { getCurrentScope, onScopeDispose, ref } from 'vue'

import { useAuthStore } from '../stores/auth'

export const MAX_RECONNECT_DELAY = 30_000
const PING_EVERY = 25_000 // keeps proxies from closing a "quiet" connection

export function dashboardUrl(location = window.location) {
  const scheme = location.protocol === 'https:' ? 'wss' : 'ws'
  return `${scheme}://${location.host}/ws/dashboard/`
}

export function reconnectDelay(attempt) {
  return Math.min(1000 * 2 ** (attempt - 1), MAX_RECONNECT_DELAY)
}

export function useDashboardSocket({
  WebSocketImpl = globalThis.WebSocket,
  url = dashboardUrl(),
  auth = useAuthStore(),
} = {}) {
  const devices = ref({}) // { [device id]: device }
  const state = ref('connecting') // connecting | live | reconnecting | error
  const error = ref('')

  let socket = null
  let attempts = 0
  let reconnectTimer = null
  let pingTimer = null
  let stopped = false

  function connect() {
    state.value = attempts === 0 ? 'connecting' : 'reconnecting'
    socket = new WebSocketImpl(url)
    socket.onopen = () => socket.send(JSON.stringify({ type: 'auth', token: auth.access }))
    socket.onmessage = (event) => handle(JSON.parse(event.data))
    socket.onclose = (event) => onClose(event.code)
  }

  function handle(message) {
    if (message.type === 'snapshot') {
      devices.value = Object.fromEntries(message.devices.map((d) => [d.id, d]))
      state.value = 'live'
      error.value = ''
      attempts = 0
      clearInterval(pingTimer)
      pingTimer = setInterval(() => socket.send(JSON.stringify({ type: 'ping' })), PING_EVERY)
    } else if (message.type === 'device.update') {
      const device = message.device
      if (device.is_active) {
        devices.value[device.id] = device
      } else {
        delete devices.value[device.id] // revoked: no longer monitored
      }
    } else if (message.type === 'error') {
      error.value = message.message
    }
  }

  async function onClose(code) {
    clearInterval(pingTimer)
    if (stopped) return
    if (code === 4003) {
      state.value = 'error'
      error.value = 'Your account is not allowed to view the dashboard.'
      return
    }
    if (code === 4001 && !(await auth.refreshAccess())) {
      state.value = 'error'
      error.value = 'Your session has expired. Please log in again.'
      return
    }
    attempts += 1
    state.value = 'reconnecting'
    reconnectTimer = setTimeout(connect, reconnectDelay(attempts))
  }

  function stop() {
    stopped = true
    clearTimeout(reconnectTimer)
    clearInterval(pingTimer)
    socket?.close()
  }

  // Close the connection automatically when the page using it goes away.
  if (getCurrentScope()) onScopeDispose(stop)

  connect()
  return { devices, state, error, stop }
}
