import { createRouter, createWebHistory } from 'vue-router'

import { homeFor } from './navigation'
import { useAuthStore } from './stores/auth'
import DashboardView from './views/DashboardView.vue'
import DeviceListView from './views/DeviceListView.vue'
import DeviceView from './views/DeviceView.vue'
import LoginView from './views/LoginView.vue'
import NewTicketView from './views/NewTicketView.vue'
import TicketDetailView from './views/TicketDetailView.vue'
import TicketListView from './views/TicketListView.vue'

export const routes = [
  { path: '/login', name: 'login', component: LoginView, meta: { public: true } },
  // `staff`: technicians and admins only.
  { path: '/', name: 'dashboard', component: DashboardView, meta: { staff: true } },
  { path: '/tickets', name: 'tickets', component: TicketListView },
  { path: '/tickets/new', name: 'ticket-new', component: NewTicketView },
  { path: '/tickets/:id(\\d+)', name: 'ticket', component: TicketDetailView },
  { path: '/devices', name: 'devices', component: DeviceListView, meta: { staff: true } },
  // QR code labels open this page. Everyone may open it; it shows less to non-staff.
  { path: '/devices/:id', name: 'device', component: DeviceView },
  { path: '/:pathMatch(.*)*', redirect: '/' },
]

/** Runs before every page change: are you allowed to see this page? */
export async function guard(to) {
  const auth = useAuthStore()
  await auth.restore()

  if (to.meta.public) {
    return auth.isLoggedIn && to.name === 'login' ? homeFor(auth) : true
  }
  if (!auth.isLoggedIn) {
    // Remember where they wanted to go (e.g. a scanned QR code) for after login.
    return { name: 'login', query: { next: to.fullPath } }
  }
  if (to.meta.staff && !auth.isTech) {
    return homeFor(auth)
  }
  return true
}

const router = createRouter({ history: createWebHistory(), routes })
router.beforeEach(guard)

export default router
