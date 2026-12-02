<script setup>
import { RouterLink, RouterView, useRouter } from 'vue-router'

import { useAuthStore } from './stores/auth'

const auth = useAuthStore()
const router = useRouter()

async function logout() {
  auth.logout()
  await router.replace({ name: 'login' })
}
</script>

<template>
  <header v-if="auth.isLoggedIn" class="topbar">
    <RouterLink to="/" class="brand">
      <span class="logo-dots" aria-hidden="true"><i class="g"></i><i class="y"></i><i class="r"></i></span>
      FleetDesk
    </RouterLink>
    <nav>
      <RouterLink v-if="auth.isTech" :to="{ name: 'dashboard' }">Dashboard</RouterLink>
      <RouterLink v-if="auth.isTech" :to="{ name: 'devices' }">Devices</RouterLink>
      <RouterLink :to="{ name: 'tickets' }">Tickets</RouterLink>
    </nav>
    <div class="user">
      <span>{{ auth.displayName }}</span>
      <span class="role-badge">{{ auth.user.role.replace('_', ' ') }}</span>
      <button class="btn btn-ghost" @click="logout">Log out</button>
    </div>
  </header>
  <RouterView />
</template>
