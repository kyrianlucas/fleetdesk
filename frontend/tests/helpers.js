/** A pretend WebSocket: tests play the server's part. */
export class FakeSocket {
  static instances = []

  constructor(url) {
    this.url = url
    this.sent = []
    this.closed = false
    FakeSocket.instances.push(this)
  }

  send(text) {
    this.sent.push(JSON.parse(text))
  }

  close() {
    this.closed = true
  }

  // --- things the "server" does ---
  open() {
    this.onopen?.()
  }

  receive(message) {
    this.onmessage?.({ data: JSON.stringify(message) })
  }

  serverClose(code = 1006) {
    this.onclose?.({ code })
  }

  static latest() {
    return FakeSocket.instances[FakeSocket.instances.length - 1]
  }

  static reset() {
    FakeSocket.instances = []
  }
}

export function device(overrides = {}) {
  return {
    id: overrides.id ?? `id-${overrides.hostname ?? 'PC'}`,
    hostname: 'LIB-PC-01',
    status: 'green',
    status_reasons: [],
    is_active: true,
    location: '',
    asset_tag: '',
    last_seen_at: new Date().toISOString(),
    latest_snapshot: {
      cpu_percent: 12,
      ram_percent: 40,
      disk_percent: 55,
      uptime_seconds: 3600,
      logged_in_user: 'jdoe',
    },
    ...overrides,
  }
}

/** A fake fetch Response. */
export function jsonResponse(status, body) {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  }
}
