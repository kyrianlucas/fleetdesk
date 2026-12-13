import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

import DeviceTile from '../src/components/DeviceTile.vue'
import StatusSummary from '../src/components/StatusSummary.vue'
import { ApiError } from '../src/api'
import { useAuthStore } from '../src/stores/auth'
import LoginView from '../src/views/LoginView.vue'
import { device } from './helpers'

describe('DeviceTile', () => {
  it('shows colour, label, the main reason and metrics', () => {
    const wrapper = mount(DeviceTile, {
      props: {
        device: device({
          hostname: 'LAB2-PC-14',
          status: 'red',
          location: 'Lab 2',
          status_reasons: [
            { code: 'disk_critical', level: 'red', message: 'Disk 95% full (red at 90%)' },
            { code: 'cpu_high', level: 'yellow', message: 'CPU at 91%' },
          ],
          latest_snapshot: {
            cpu_percent: 91, ram_percent: 40, disk_percent: 95,
            uptime_seconds: 7200, logged_in_user: 'dana',
          },
        }),
      },
    })

    expect(wrapper.classes()).toContain('tile-red')
    expect(wrapper.text()).toContain('LAB2-PC-14')
    expect(wrapper.text()).toContain('Critical') // text as well as colour
    expect(wrapper.text()).toContain('Disk 95% full (red at 90%)')
    expect(wrapper.text()).toContain('(+1 more)')
    expect(wrapper.text()).toContain('Lab 2')
    const metrics = wrapper.findAll('.metric')
    expect(metrics[2].classes()).toContain('metric-red') // disk
    expect(metrics[0].classes()).toContain('metric-yellow') // cpu
  })

  it('handles a device that has never reported', () => {
    const wrapper = mount(DeviceTile, {
      props: { device: device({ latest_snapshot: null, last_seen_at: null }) },
    })
    expect(wrapper.text()).toContain('Seen never')
    expect(wrapper.text()).toContain('–')
  })
})

describe('StatusSummary', () => {
  it('shows counts and reports which filter was clicked', async () => {
    const wrapper = mount(StatusSummary, {
      props: { counts: { red: 2, yellow: 1, green: 7, total: 10 }, selected: 'all' },
    })
    expect(wrapper.text()).toContain('10')

    await wrapper.find('.summary-red').trigger('click')

    expect(wrapper.emitted('select')[0]).toEqual(['red'])
  })

  it('shows each colour as a share of the fleet in one bar', () => {
    const wrapper = mount(StatusSummary, {
      props: { counts: { red: 2, yellow: 0, green: 8, total: 10 } },
    })
    expect(wrapper.find('.summary-red').text()).toContain('20% of fleet')

    // Yellow is zero, so the bar only has red and green pieces.
    const segments = wrapper.findAll('.fleet-bar-seg')
    expect(segments.map((s) => s.attributes('style'))).toEqual(['width: 20%;', 'width: 80%;'])
    expect(wrapper.find('.fleet-bar-track').attributes('aria-label')).toBe('80% of devices healthy')
  })

  it('has no bar when there are no devices yet', () => {
    const wrapper = mount(StatusSummary, {
      props: { counts: { red: 0, yellow: 0, green: 0, total: 0 } },
    })
    expect(wrapper.find('.fleet-bar').exists()).toBe(false)
    expect(wrapper.find('.summary-green').text()).toContain('0% of fleet')
  })
})

describe('LoginView', () => {
  let router

  beforeEach(async () => {
    setActivePinia(createPinia())
    router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/login', name: 'login', component: LoginView },
        { path: '/', name: 'dashboard', component: { template: '<p>dash</p>' } },
        { path: '/tickets', name: 'tickets', component: { template: '<p>tickets</p>' } },
        { path: '/devices/:id', name: 'device', component: { template: '<p>device</p>' } },
      ],
    })
  })

  async function mountAt(path) {
    await router.push(path)
    return mount(LoginView, { global: { plugins: [router] } })
  }

  async function fillAndSubmit(wrapper) {
    await wrapper.find('#username').setValue('  sam ')
    await wrapper.find('#password').setValue('secret')
    await wrapper.find('form').trigger('submit')
    await flushPromises()
  }

  it('logs in and goes to the right home page', async () => {
    const wrapper = await mountAt('/login')
    const auth = useAuthStore()
    auth.login = vi.fn(async () => (auth.user = { role: 'technician' }))

    await fillAndSubmit(wrapper)

    expect(auth.login).toHaveBeenCalledWith('sam', 'secret') // username trimmed
    expect(router.currentRoute.value.name).toBe('dashboard')
  })

  it('returns to the page the user wanted (e.g. a scanned QR code)', async () => {
    const wrapper = await mountAt('/login?next=/devices/abc')
    const auth = useAuthStore()
    auth.login = vi.fn(async () => (auth.user = { role: 'end_user' }))

    await fillAndSubmit(wrapper)

    expect(router.currentRoute.value.fullPath).toBe('/devices/abc')
  })

  it('never follows a "next" link to another website', async () => {
    const wrapper = await mountAt('/login?next=//evil.example/steal')
    const auth = useAuthStore()
    auth.login = vi.fn(async () => (auth.user = { role: 'end_user' }))

    await fillAndSubmit(wrapper)

    expect(router.currentRoute.value.name).toBe('tickets')
  })

  it('shows a friendly error for a wrong password', async () => {
    const wrapper = await mountAt('/login')
    useAuthStore().login = vi.fn(async () => {
      throw new ApiError(401, { detail: 'No active account' })
    })

    await fillAndSubmit(wrapper)

    expect(wrapper.find('[role="alert"]').text()).toBe('Wrong username or password.')
  })

  it('tells the user when they are rate limited', async () => {
    const wrapper = await mountAt('/login')
    useAuthStore().login = vi.fn(async () => {
      throw new ApiError(429, {})
    })

    await fillAndSubmit(wrapper)

    expect(wrapper.find('[role="alert"]').text()).toMatch(/Too many attempts/)
  })
})
