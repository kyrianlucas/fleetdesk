import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { ApiError, api, messageFrom } from '../src/api'
import { guard } from '../src/router'
import { useAuthStore } from '../src/stores/auth'
import { jsonResponse } from './helpers'

const ME = { id: 1, username: 'sam', first_name: 'Sam', last_name: 'Lee', role: 'technician' }

let fetchMock

beforeEach(() => {
  sessionStorage.clear()
  setActivePinia(createPinia())
  fetchMock = vi.fn()
  vi.stubGlobal('fetch', fetchMock)
})

/** Answer fetch calls by URL: { '/api/auth/me/': [200, ME], ... } */
function serve(routes) {
  fetchMock.mockImplementation(async (url) => {
    const answer = routes[url]
    if (!answer) throw new Error(`unexpected request to ${url}`)
    const [status, body] = typeof answer === 'function' ? answer() : answer
    return jsonResponse(status, body)
  })
}

describe('login', () => {
  it('stores tokens and loads the user', async () => {
    serve({
      '/api/auth/token/': [200, { access: 'A1', refresh: 'R1' }],
      '/api/auth/me/': [200, ME],
    })
    const auth = useAuthStore()

    await auth.login('sam', 'secret')

    expect(auth.isLoggedIn).toBe(true)
    expect(auth.isTech).toBe(true)
    expect(auth.displayName).toBe('Sam Lee')
    expect(sessionStorage.getItem('fleetdesk.refresh')).toBe('R1')
    const [, meRequest] = fetchMock.mock.calls[1]
    expect(meRequest.headers.Authorization).toBe('Bearer A1')
  })

  it('wrong password raises a 401 ApiError', async () => {
    serve({ '/api/auth/token/': [401, { detail: 'No active account found' }] })
    const error = await useAuthStore().login('sam', 'wrong').catch((e) => e)
    expect(error).toBeInstanceOf(ApiError)
    expect(error.status).toBe(401)
  })

  it('logout forgets everything', async () => {
    serve({
      '/api/auth/token/': [200, { access: 'A1', refresh: 'R1' }],
      '/api/auth/me/': [200, ME],
    })
    const auth = useAuthStore()
    await auth.login('sam', 'secret')

    auth.logout()

    expect(auth.isLoggedIn).toBe(false)
    expect(auth.access).toBeNull()
    expect(sessionStorage.getItem('fleetdesk.refresh')).toBeNull()
  })
})

describe('api()', () => {
  it('refreshes an expired access token once and retries', async () => {
    let calls = 0
    serve({
      '/api/devices/': () => (++calls === 1 ? [401, { detail: 'expired' }] : [200, []]),
      '/api/auth/token/refresh/': [200, { access: 'A2', refresh: 'R2' }],
    })
    const auth = useAuthStore()
    auth.access = 'A1'
    auth.refresh = 'R1'

    const result = await api('/api/devices/')

    expect(result).toEqual([])
    expect(auth.access).toBe('A2')
    expect(fetchMock.mock.calls.at(-1)[1].headers.Authorization).toBe('Bearer A2')
  })

  it('logs out when the refresh token is also dead', async () => {
    serve({
      '/api/devices/': [401, { detail: 'expired' }],
      '/api/auth/token/refresh/': [401, { detail: 'Token is invalid' }],
    })
    const auth = useAuthStore()
    auth.user = ME
    auth.refresh = 'R1'

    await expect(api('/api/devices/')).rejects.toMatchObject({ status: 401 })
    expect(auth.isLoggedIn).toBe(false)
  })
})

describe('messageFrom', () => {
  it('reads the different DRF error shapes', () => {
    expect(messageFrom({ detail: 'Not found.' })).toBe('Not found.')
    expect(messageFrom({ title: ['This field is required.'] })).toBe(
      'title: This field is required.',
    )
    expect(messageFrom({ non_field_errors: ['Bad combo'] })).toBe('Bad combo')
    expect(messageFrom(null)).toBe('')
  })
})

describe('page access (router guard)', () => {
  it('sends logged-out visitors to login, remembering where they wanted to go', async () => {
    const result = await guard({ name: 'device', fullPath: '/devices/abc', meta: {} })
    expect(result).toEqual({ name: 'login', query: { next: '/devices/abc' } })
  })

  it('keeps end users away from the staff dashboard', async () => {
    useAuthStore().user = { ...ME, role: 'end_user' }
    const result = await guard({ name: 'dashboard', fullPath: '/', meta: { staff: true } })
    expect(result).toEqual({ name: 'tickets' })
  })

  it('lets technicians see the dashboard', async () => {
    useAuthStore().user = ME
    expect(await guard({ name: 'dashboard', fullPath: '/', meta: { staff: true } })).toBe(true)
  })

  it('restores the session after a page reload using the saved refresh token', async () => {
    sessionStorage.setItem('fleetdesk.refresh', 'R1')
    setActivePinia(createPinia()) // a fresh page load
    serve({
      '/api/auth/token/refresh/': [200, { access: 'A9', refresh: 'R9' }],
      '/api/auth/me/': [200, ME],
    })

    const result = await guard({ name: 'dashboard', fullPath: '/', meta: { staff: true } })

    expect(result).toBe(true)
    expect(useAuthStore().user.username).toBe('sam')
  })
})
