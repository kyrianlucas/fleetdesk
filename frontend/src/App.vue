<script setup>
import { computed } from 'vue'
import { RouterLink, RouterView, useRoute, useRouter } from 'vue-router'

import { useTheme } from './composables/useTheme'
import { useAuthStore } from './stores/auth'
import { initials } from './utils/initials'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const { theme, toggle } = useTheme()

// Which top-bar link to highlight. The routes are flat (/tickets/12 is not a
// child of /tickets), so we work it out from the route name.
const section = computed(() => {
  const name = String(route.name ?? '')
  if (name.startsWith('ticket')) return 'tickets'
  if (name.startsWith('device')) return 'devices'
  return name
})

async function logout() {
  auth.logout()
  await router.replace({ name: 'login' })
}
</script>

<template>
  <header v-if="auth.isLoggedIn" class="topbar">
    <RouterLink to="/" class="brand">
      <span class="logo-mark" aria-hidden="true"><i class="g"></i><i class="y"></i><i class="r"></i></span>
      FleetDesk
    </RouterLink>
    <nav aria-label="Main">
      <RouterLink
        v-if="auth.isTech"
        :to="{ name: 'dashboard' }"
        :class="{ 'is-active': section === 'dashboard' }"
        >Dashboard</RouterLink
      >
      <RouterLink
        v-if="auth.isTech"
        :to="{ name: 'devices' }"
        :class="{ 'is-active': section === 'devices' }"
        >Devices</RouterLink
      >
      <RouterLink :to="{ name: 'tickets' }" :class="{ 'is-active': section === 'tickets' }"
        >Tickets</RouterLink
      >
    </nav>
    <div class="user">
      <button
        class="icon-btn"
        type="button"
        :aria-label="theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'"
        :title="theme === 'dark' ? 'Light theme' : 'Dark theme'"
        @click="toggle"
      >
        <!-- Sun in dark mode (click for light), moon in light mode. -->
        <svg v-if="theme === 'dark'" viewBox="0 0 24 24" aria-hidden="true">
          <circle cx="12" cy="12" r="4" />
          <path
            d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"
          />
        </svg>
        <svg v-else viewBox="0 0 24 24" aria-hidden="true">
          <path d="M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5Z" />
        </svg>
      </button>
      <span class="avatar" aria-hidden="true">{{ initials(auth.displayName) }}</span>
      <span class="user-text">
        <span class="user-name">{{ auth.displayName }}</span>
        <span class="role-badge">{{ auth.user.role.replace('_', ' ') }}</span>
      </span>
      <button class="btn btn-ghost" @click="logout">Log out</button>
    </div>
  </header>
  <RouterView />
</template>
