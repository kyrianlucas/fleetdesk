import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import {
  MAX_RECONNECT_DELAY,
  dashboardUrl,
  reconnectDelay,
  useDashboardSocket,
} from '../src/composables/useDashboardSocket'
import { FakeSocket, device } from './helpers'

function start(authOverrides = {}) {
  const auth = { access: 'access-1', refreshAccess: vi.fn(async () => true), ...authOverrides }
  const live = useDashboardSocket({ WebSocketImpl: FakeSocket, url: 'ws://test/ws/dashboard/', auth })
  return { ...live, auth, socket: FakeSocket.latest() }
}

beforeEach(() => {
  FakeSocket.reset()
  vi.useFakeTimers()
})
afterEach(() => vi.useRealTimers())

describe('logging in over the WebSocket', () => {
  it('sends the token as the first message, not in the URL', () => {
    const { socket } = start()
    socket.open()

    expect(socket.url).toBe('ws://test/ws/dashboard/')
    expect(socket.sent[0]).toEqual({ type: 'auth', token: 'access-1' })
  })

  it('builds ws:// or wss:// from the page address', () => {
    expect(dashboardUrl({ protocol: 'http:', host: 'localhost:5173' })).toBe(
      'ws://localhost:5173/ws/dashboard/',
    )
    expect(dashboardUrl({ protocol: 'https:', host: 'fleetdesk.school.org' })).toBe(
      'wss://fleetdesk.school.org/ws/dashboard/',
    )
  })
})

describe('receiving devices', () => {
  it('loads the snapshot and goes live', () => {
    const { socket, devices, state } = start()
    expect(state.value).toBe('connecting')

    socket.receive({ type: 'snapshot', devices: [device({ id: 'a' }), device({ id: 'b' })] })

    expect(state.value).toBe('live')
    expect(Object.keys(devices.value)).toEqual(['a', 'b'])
  })

  it('applies live updates and adds new devices', () => {
    const { socket, devices } = start()
    socket.receive({ type: 'snapshot', devices: [device({ id: 'a', status: 'green' })] })

    socket.receive({ type: 'device.update', device: device({ id: 'a', status: 'red' }) })
    socket.receive({ type: 'device.update', device: device({ id: 'new' }) })

    expect(devices.value.a.status).toBe('red')
    expect(devices.value.new).toBeDefined()
  })

  it('removes a device when it is revoked', () => {
    const { socket, devices } = start()
    socket.receive({ type: 'snapshot', devices: [device({ id: 'a' })] })

    socket.receive({ type: 'device.update', device: device({ id: 'a', is_active: false }) })

    expect(devices.value.a).toBeUndefined()
  })

  it('pings every 25 seconds once live', () => {
    const { socket } = start()
    socket.receive({ type: 'snapshot', devices: [] })
    vi.advanceTimersByTime(25_000)
    expect(socket.sent.at(-1)).toEqual({ type: 'ping' })
  })
})

describe('when the connection drops', () => {
  it('reconnects, waiting longer after each failure', async () => {
    const { socket } = start()
    socket.serverClose(1006) // network blip
    await vi.runOnlyPendingTimersAsync()
    expect(FakeSocket.instances).toHaveLength(2) // reconnected after 1s

    FakeSocket.latest().serverClose(1006)
    await vi.advanceTimersByTimeAsync(1000)
    expect(FakeSocket.instances).toHaveLength(2) // not yet: now it waits 2s
    await vi.advanceTimersByTimeAsync(1000)
    expect(FakeSocket.instances).toHaveLength(3)
    expect(socket).not.toBe(FakeSocket.latest())
  })

  it('caps the wait at 30 seconds', () => {
    expect([1, 2, 3, 4].map(reconnectDelay)).toEqual([1000, 2000, 4000, 8000])
    expect(reconnectDelay(20)).toBe(MAX_RECONNECT_DELAY)
  })

  it('refreshes an expired token before reconnecting (close code 4001)', async () => {
    const { socket, auth } = start()
    auth.refreshAccess.mockImplementation(async () => {
      auth.access = 'access-2'
      return true
    })

    await socket.serverClose(4001)
    await vi.runOnlyPendingTimersAsync()
    FakeSocket.latest().open()

    expect(auth.refreshAccess).toHaveBeenCalled()
    expect(FakeSocket.latest().sent[0]).toEqual({ type: 'auth', token: 'access-2' })
  })

  it('stops with a message if the session cannot be refreshed', async () => {
    const { socket, state, error } = start({ refreshAccess: vi.fn(async () => false) })

    await socket.serverClose(4001)
    await vi.runOnlyPendingTimersAsync()

    expect(state.value).toBe('error')
    expect(error.value).toMatch(/log in again/)
    expect(FakeSocket.instances).toHaveLength(1)
  })

  it('does not retry when the account is not allowed (close code 4003)', async () => {
    const { socket, state } = start()
    await socket.serverClose(4003)
    await vi.runOnlyPendingTimersAsync()

    expect(state.value).toBe('error')
    expect(FakeSocket.instances).toHaveLength(1)
  })

  it('stop() closes the socket and never reconnects', async () => {
    const { socket, stop } = start()
    stop()
    socket.serverClose(1000)
    await vi.runOnlyPendingTimersAsync()

    expect(socket.closed).toBe(true)
    expect(FakeSocket.instances).toHaveLength(1)
  })
})
