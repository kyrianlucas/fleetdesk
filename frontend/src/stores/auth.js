/**
 * Who is logged in.
 *
 * Where the tokens live:
 *   access token   only in memory (gone when the page reloads)
 *   refresh token  in sessionStorage: survives a page reload, but is deleted
 *                  when the browser is closed. Good for shared school computers.
 *
 * Trade-off: anything JavaScript can read, a malicious script (XSS) could read
 * too. A stronger setup keeps the refresh token in an httpOnly cookie that
 * JavaScript can't touch. That's listed under "What I'd build next".
 */
import { defineStore } from 'pinia'
import { rawRequest } from '../api'

const REFRESH_KEY = 'fleetdesk.refresh'
const STAFF_ROLES = ['technician', 'admin']

// So restore() only runs once per store, however many times it's called.
// (Kept per store, not as one global value, so a fresh store starts fresh.)
const restoring = new WeakMap()

export const useAuthStore = defineStore('auth', {
  state: () => ({
    user: null,
    access: null,
    refresh: sessionStorage.getItem(REFRESH_KEY),
  }),

  getters: {
    isLoggedIn: (state) => state.user !== null,
    isTech: (state) => STAFF_ROLES.includes(state.user?.role),
    displayName: (state) =>
      [state.user?.first_name, state.user?.last_name].filter(Boolean).join(' ') ||
      state.user?.username ||
      '',
  },

  actions: {
    async login(username, password) {
      const tokens = await rawRequest('/api/auth/token/', {
        method: 'POST',
        body: { username, password },
      })
      this.setTokens(tokens)
      this.user = await rawRequest('/api/auth/me/', { token: this.access })
    },

    /** Get a new access token with the refresh token. Returns true if it worked. */
    async refreshAccess() {
      if (!this.refresh) return false
      try {
        const tokens = await rawRequest('/api/auth/token/refresh/', {
          method: 'POST',
          body: { refresh: this.refresh },
        })
        this.setTokens(tokens)
        return true
      } catch {
        this.logout()
        return false
      }
    },

    /** After a page reload: log back in silently if we still have a refresh token. */
    restore() {
      if (!restoring.has(this)) {
        restoring.set(this, (async () => {
          if (this.user || !this.refresh) return
          if (await this.refreshAccess()) {
            try {
              this.user = await rawRequest('/api/auth/me/', { token: this.access })
            } catch {
              this.logout()
            }
          }
        })())
      }
      return restoring.get(this)
    },

    logout() {
      this.user = null
      this.access = null
      this.refresh = null
      sessionStorage.removeItem(REFRESH_KEY)
      restoring.delete(this)
    },

    setTokens({ access, refresh }) {
      this.access = access
      if (refresh) {
        // The server sends a NEW refresh token each time (rotation): keep the latest.
        this.refresh = refresh
        sessionStorage.setItem(REFRESH_KEY, refresh)
      }
    },
  },
})
