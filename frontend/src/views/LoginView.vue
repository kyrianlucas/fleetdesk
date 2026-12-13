<script setup>
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { homeFor } from '../navigation'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()

const username = ref('')
const password = ref('')
const error = ref('')
const busy = ref(false)

async function submit() {
  error.value = ''
  busy.value = true
  try {
    await auth.login(username.value.trim(), password.value)
    password.value = ''
    // Only follow `next` if it's a path inside this app (never an outside URL).
    const next = route.query.next
    const safeNext = typeof next === 'string' && next.startsWith('/') && !next.startsWith('//')
    await router.replace(safeNext ? next : homeFor(auth))
  } catch (e) {
    error.value =
      e.status === 401
        ? 'Wrong username or password.'
        : e.status === 429
          ? 'Too many attempts. Please wait a minute and try again.'
          : 'Could not reach FleetDesk. Is the server running?'
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <main class="login">
    <div class="login-shell">
      <!-- Left: what FleetDesk is. Hidden on small screens. -->
      <aside class="login-hero" aria-hidden="true">
        <div class="login-brand">
          <span class="logo-mark"><i class="g"></i><i class="y"></i><i class="r"></i></span>
          <strong>FleetDesk</strong>
        </div>
        <div>
          <p class="hero-title">Every school computer, one glance.</p>
          <ul class="hero-points">
            <li><i class="dot-green"></i>Live health for the whole fleet</li>
            <li><i class="dot-yellow"></i>Warnings before things break</li>
            <li><i class="dot-red"></i>Tickets opened automatically</li>
          </ul>
        </div>
        <p class="hero-foot">Built for small school IT teams</p>
      </aside>

      <form class="login-card" @submit.prevent="submit">
        <div class="login-brand login-brand-small">
          <span class="logo-dots" aria-hidden="true"><i class="g"></i><i class="y"></i><i class="r"></i></span>
          <strong>FleetDesk</strong>
        </div>
        <h1 class="login-title">Sign in</h1>
        <p class="muted login-sub">IT helpdesk and device monitoring</p>

        <label for="username">Username</label>
        <input id="username" v-model="username" autocomplete="username" required autofocus />

        <label for="password">Password</label>
        <input id="password" v-model="password" type="password" autocomplete="current-password" required />

        <p v-if="error" class="form-error" role="alert">{{ error }}</p>

        <button type="submit" class="btn btn-primary" :disabled="busy">
          {{ busy ? 'Signing inâ€¦' : 'Sign in' }}
        </button>
      </form>
    </div>
  </main>
</template>
