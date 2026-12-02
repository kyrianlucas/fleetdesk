/**
 * Talking to the Django API.
 *
 *   rawRequest(path, options)  one plain HTTP request
 *   api(path, options)         the same, but logged in: adds the access token, and
 *                              if it has expired (HTTP 401), refreshes it once and retries
 */
import { useAuthStore } from './stores/auth'

export class ApiError extends Error {
  constructor(status, data) {
    super(messageFrom(data) || `Request failed (HTTP ${status})`)
    this.status = status
    this.data = data
  }
}

/** Turn DRF's error formats into one readable sentence. */
export function messageFrom(data) {
  if (!data) return ''
  if (typeof data === 'string') return data
  if (data.detail) return String(data.detail)
  const [field, problems] = Object.entries(data)[0] || []
  if (!field) return ''
  const text = Array.isArray(problems) ? problems[0] : problems
  return field === 'non_field_errors' ? String(text) : `${field}: ${text}`
}

/**
 * `as`: what to read from the answer. 'json' (default), 'text' (e.g. the HTML
 * label sheet) or 'blob' (e.g. the QR code image).
 */
export async function rawRequest(path, { method = 'GET', body, token, as = 'json' } = {}) {
  const headers = { Accept: as === 'json' ? 'application/json' : '*/*' }
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  if (token) headers.Authorization = `Bearer ${token}`

  const response = await fetch(path, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!response.ok) {
    const data = await response.json().catch(() => null)
    throw new ApiError(response.status, data)
  }
  if (response.status === 204) return null
  if (as === 'text') return response.text()
  if (as === 'blob') return response.blob()
  return response.json().catch(() => null)
}

export async function api(path, options = {}) {
  const auth = useAuthStore()
  try {
    return await rawRequest(path, { ...options, token: auth.access })
  } catch (error) {
    // Access tokens only live 15 minutes. Get a fresh one and try once more.
    if (error.status === 401 && (await auth.refreshAccess())) {
      return rawRequest(path, { ...options, token: auth.access })
    }
    throw error
  }
}
