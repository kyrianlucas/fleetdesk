import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

vi.mock('../src/api', async (importOriginal) => ({ ...(await importOriginal()), api: vi.fn() }))

import { ApiError, api } from '../src/api'
import HealthChart from '../src/components/HealthChart.vue'
import { useAuthStore } from '../src/stores/auth'
import DeviceListView from '../src/views/DeviceListView.vue'
import DeviceView from '../src/views/DeviceView.vue'
import { device } from './helpers'

const TECH = { id: 7, username: 'sam', role: 'technician' }
const ADMIN = { id: 1, username: 'boss', role: 'admin' }
const TEACHER = { id: 3, username: 'dana', role: 'end_user' }
const ID = 'aaaaaaaa-1111-2222-3333-444444444444'

/** Answer api() calls by "METHOD path" (ignores the stray no-argument call; see ticket-views). */
function serve(routes) {
  api.mockImplementation(async (path, options = {}) => {
    if (path === undefined) return undefined
    const key = `${options.method || 'GET'} ${path}`
    const handler = routes[key]
    if (!handler) throw new Error(`unexpected api call: ${key}`)
    return typeof handler === 'function' ? handler(options) : handler
  })
}

/** A paged list answer, the way the API returns lists now. */
function page(results) {
  return { count: results.length, next: null, previous: null, results }
}

let router
async function mountAs(user, component, path) {
  setActivePinia(createPinia())
  useAuthStore().user = user
  router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/devices', name: 'devices', component: DeviceListView },
      { path: '/devices/:id', name: 'device', component: DeviceView },
      { path: '/tickets/new', name: 'ticket-new', component: { template: '<p />' } },
      { path: '/tickets/:id', name: 'ticket', component: { template: '<p />' } },
    ],
  })
  await router.push(path)
  const wrapper = mount(component, { global: { plugins: [router] } })
  await flushPromises()
  return wrapper
}

function staffRoutes(overrides = {}) {
  return {
    [`GET /api/devices/${ID}/`]: device({
      id: ID, hostname: 'LIB-PC-07', status: 'red', location: 'Library', asset_tag: 'SD-00123',
      serial_number: 'SN-1', manufacturer: 'HP', hardware_model: 'EliteBook', warranty_expires: '2020-01-01',
      assigned_to: null, enrolled_at: '2025-01-01T00:00:00Z', platform: 'windows',
      status_reasons: [{ code: 'disk_critical', level: 'red', message: 'Disk 95% full (red at 90%)' }],
    }),
    [`GET /api/devices/${ID}/snapshots/?hours=1`]: [],
    [`GET /api/tickets/?device=${ID}`]: page([
      { id: 5, reference: 'FD-00005', title: 'Disk almost full: LIB-PC-07', status: 'new', priority: 'p2',
        sla: { state: 'on_track', due_at: new Date(Date.now() + 3600e3).toISOString(), target_hours: 8 } },
    ]),
    [`GET /api/devices/${ID}/qr/`]: new Blob(['<svg/>'], { type: 'image/svg+xml' }),
    'GET /api/users/': [{ id: 3, username: 'dana', first_name: 'Dana', last_name: 'Jones', is_active: true }],
    ...overrides,
  }
}

beforeEach(() => {
  api.mockReset()
  globalThis.URL.createObjectURL = vi.fn(() => 'blob:qr')
  globalThis.URL.revokeObjectURL = vi.fn()
})
afterEach(() => vi.restoreAllMocks())

// --- Chart -----------------------------------------------------------------------

describe('HealthChart', () => {
  const points = [0, 1, 2].map((i) => ({
    received_at: new Date(Date.UTC(2026, 11, 1, 10, i)).toISOString(),
    cpu_percent: 10 + i, ram_percent: 50, disk_percent: 90,
  }))

  it('draws one line per metric with a legend, end labels and a table version', () => {
    const wrapper = mount(HealthChart, { props: { points } })

    expect(wrapper.findAll('path.viz-line')).toHaveLength(3)
    expect(wrapper.find('.viz-legend').text()).toBe('CPURAMDisk')
    expect(wrapper.findAll('.viz-end-labels text').map((t) => t.text()).sort()).toEqual(['CPU', 'Disk', 'RAM'])
    expect(wrapper.findAll('table tbody tr')).toHaveLength(3) // screen-reader table
  })

  it('hides the screen-reader table inside a wrapper, so it cannot stretch the page', () => {
    // A <table> ignores "height: 1px", so the hiding class must sit on a wrapper div.
    const wrapper = mount(HealthChart, { props: { points } })
    const table = wrapper.find('table')
    expect(table.classes()).not.toContain('sr-only')
    expect(table.element.parentElement.classList.contains('sr-only')).toBe(true)
  })

  it('shows a tooltip with all three values on hover', async () => {
    const wrapper = mount(HealthChart, { props: { points } })
    const svg = wrapper.find('svg')
    svg.element.getBoundingClientRect = () => ({ left: 0, width: 640 })

    await svg.trigger('mousemove', { clientX: 640 }) // far right = newest point

    const tip = wrapper.find('.viz-tooltip').text()
    expect(tip).toContain('CPU 12%')
    expect(tip).toContain('Disk 90%')
  })

  it('says so when there is not enough data', () => {
    const wrapper = mount(HealthChart, { props: { points: points.slice(0, 1) } })
    expect(wrapper.text()).toContain('Not enough health reports')
    expect(wrapper.find('svg').exists()).toBe(false)
  })
})

// --- Device page: staff ---------------------------------------------------------

describe('DeviceView for technicians', () => {
  it('shows health, tickets, asset details and the QR code', async () => {
    serve(staffRoutes())
    const wrapper = await mountAs(TECH, DeviceView, `/devices/${ID}`)

    expect(wrapper.find('h1').text()).toContain('LIB-PC-07')
    expect(wrapper.text()).toContain('Disk 95% full (red at 90%)')
    expect(wrapper.text()).toContain('FD-00005')
    expect(wrapper.text()).toContain('SD-00123')
    expect(wrapper.text()).toContain('(ended)') // warranty in the past
    expect(wrapper.find('.qr-card img').attributes('src')).toBe('blob:qr')
    expect(wrapper.text()).not.toContain('Revoke') // technicians can't revoke
  })

  it('switching the chart range asks for that many hours', async () => {
    serve(staffRoutes({ [`GET /api/devices/${ID}/snapshots/?hours=24`]: [] }))
    const wrapper = await mountAs(TECH, DeviceView, `/devices/${ID}`)

    await wrapper.findAll('[role="tab"]').find((t) => t.text() === '24 hours').trigger('click')
    await flushPromises()

    expect(api).toHaveBeenCalledWith(`/api/devices/${ID}/snapshots/?hours=24`)
  })

  it('edits asset details, sending empty dates and "nobody" as null', async () => {
    let sent = null
    serve(staffRoutes({
      [`PATCH /api/devices/${ID}/`]: (options) => {
        sent = options.body
        return device({ id: ID, hostname: 'LIB-PC-07', location: 'Room 4', status_reasons: [], enrolled_at: '2025-01-01' })
      },
    }))
    const wrapper = await mountAs(TECH, DeviceView, `/devices/${ID}`)

    await wrapper.findAll('button').find((b) => b.text() === 'Edit').trigger('click')
    await wrapper.find('#f-location').setValue('Room 4')
    await wrapper.find('#f-purchase_date').setValue('')
    await wrapper.find('form.asset-form').trigger('submit')
    await flushPromises()

    expect(sent).toMatchObject({ location: 'Room 4', assigned_to: null, purchase_date: null })
    expect(wrapper.find('form.asset-form').exists()).toBe(false) // back to read-only view
  })

  it('shows validation errors next to the field', async () => {
    serve(staffRoutes({
      [`PATCH /api/devices/${ID}/`]: () => {
        throw new ApiError(400, { serial_number: ['Already used by LIB-PC-02.'] })
      },
    }))
    const wrapper = await mountAs(TECH, DeviceView, `/devices/${ID}`)

    await wrapper.findAll('button').find((b) => b.text() === 'Edit').trigger('click')
    await wrapper.find('form.asset-form').trigger('submit')
    await flushPromises()

    expect(wrapper.find('.field-error').text()).toBe('Already used by LIB-PC-02.')
    expect(wrapper.find('#f-serial_number').attributes('aria-invalid')).toBe('true')
  })

  it('admins can revoke, but only after confirming', async () => {
    const revoked = vi.fn(() => device({ id: ID, hostname: 'LIB-PC-07', is_active: false, status_reasons: [], enrolled_at: '2025-01-01' }))
    serve(staffRoutes({ [`POST /api/devices/${ID}/revoke/`]: revoked }))
    const wrapper = await mountAs(ADMIN, DeviceView, `/devices/${ID}`)
    const revokeButton = () => wrapper.findAll('button').find((b) => b.text() === 'Revoke')

    vi.spyOn(window, 'confirm').mockReturnValueOnce(false)
    await revokeButton().trigger('click')
    expect(revoked).not.toHaveBeenCalled()

    vi.spyOn(window, 'confirm').mockReturnValueOnce(true)
    await revokeButton().trigger('click')
    await flushPromises()
    expect(revoked).toHaveBeenCalled()
    expect(wrapper.text()).toContain('Revoked')
  })

  it('prints a label: opens a tab first, then writes the sheet into it', async () => {
    serve(staffRoutes({ [`GET /api/devices/labels/?ids=${ID}`]: '<html>LABELS</html>' }))
    const fakeTab = { document: { title: '', open: vi.fn(), write: vi.fn(), close: vi.fn() }, close: vi.fn() }
    vi.spyOn(window, 'open').mockReturnValue(fakeTab)
    const wrapper = await mountAs(TECH, DeviceView, `/devices/${ID}`)

    await wrapper.findAll('button').find((b) => b.text() === 'Print QR label').trigger('click')
    await flushPromises()

    expect(window.open).toHaveBeenCalledWith('', '_blank')
    expect(api).toHaveBeenCalledWith(`/api/devices/labels/?ids=${ID}`, { as: 'text' })
    expect(fakeTab.document.write).toHaveBeenCalledWith('<html>LABELS</html>')
  })
})

// --- Device page: QR scan by a teacher -------------------------------------------

describe('DeviceView for teachers (QR scan)', () => {
  it('shows the device and a big "report a problem" button with the device filled in', async () => {
    serve({
      [`GET /api/devices/${ID}/scan/`]: { id: ID, hostname: 'LIB-PC-07', location: 'Library', asset_tag: 'SD-00123' },
      [`GET /api/tickets/?device=${ID}&open=true`]: page([{ id: 9, reference: 'FD-00009', title: 'Slow' }]),
    })
    const wrapper = await mountAs(TEACHER, DeviceView, `/devices/${ID}`)

    expect(wrapper.find('h1').text()).toBe('LIB-PC-07')
    const report = wrapper.find('a.btn-big')
    expect(report.text()).toBe('Report a problem with this device')
    expect(report.attributes('href')).toBe(`/tickets/new?device=${ID}`)
    expect(wrapper.text()).toContain('FD-00009 · Slow')
    expect(wrapper.text()).not.toContain('Asset details') // no staff page
  })

  it('explains when the device does not exist', async () => {
    serve({ [`GET /api/devices/${ID}/scan/`]: () => { throw new ApiError(404, {}) } })
    const wrapper = await mountAs(TEACHER, DeviceView, `/devices/${ID}`)
    expect(wrapper.text()).toContain('Device not found')
  })
})

// --- Device list ---------------------------------------------------------------------

describe('DeviceListView', () => {
  const rows = [
    device({ id: 'a', hostname: 'LIB-PC-01', warranty_expires: '2020-01-01', manufacturer: 'HP', hardware_model: 'ProDesk', assigned_to: null }),
    device({ id: 'b', hostname: 'LIB-PC-02', assigned_to: { full_name: 'Dana Jones' } }),
    device({ id: 'c', hostname: 'OLD-PC', is_active: false, assigned_to: null }),
  ]
  const active = rows.filter((d) => d.is_active)

  it('lists active devices; revoked ones only when asked', async () => {
    serve({ 'GET /api/devices/?active=true': page(active), 'GET /api/devices/': page(rows) })
    const wrapper = await mountAs(TECH, DeviceListView, '/devices')

    expect(wrapper.text()).toContain('LIB-PC-01')
    expect(wrapper.text()).toContain('HP ProDesk')
    expect(wrapper.text()).toContain('(ended)')
    expect(wrapper.text()).toContain('Dana Jones')
    expect(wrapper.text()).not.toContain('OLD-PC')

    await wrapper.findAll('.toolbar input[type="checkbox"]')[1].setValue(true)
    expect(wrapper.text()).toContain('OLD-PC')
  })

  it('select all + print sends exactly the active devices', async () => {
    serve({ 'GET /api/devices/?active=true': page(active), 'GET /api/devices/labels/?ids=a%2Cb': '<html/>' })
    const fakeTab = { document: { open: vi.fn(), write: vi.fn(), close: vi.fn() }, close: vi.fn() }
    vi.spyOn(window, 'open').mockReturnValue(fakeTab)
    const wrapper = await mountAs(TECH, DeviceListView, '/devices')

    const printButton = wrapper.find('.page-head button')
    expect(printButton.attributes('disabled')).toBeDefined() // nothing selected yet

    await wrapper.find('thead input[type="checkbox"]').setValue(true)
    expect(printButton.text()).toBe('Print QR labels (2)')
    await printButton.trigger('click')
    await flushPromises()

    expect(fakeTab.document.write).toHaveBeenCalledWith('<html/>')
  })

  it('tells the user when the browser blocks the new tab', async () => {
    serve({ 'GET /api/devices/?active=true': page(active), 'GET /api/devices/': page(rows) })
    vi.spyOn(window, 'open').mockReturnValue(null)
    const wrapper = await mountAs(TECH, DeviceListView, '/devices')

    await wrapper.findAll('tbody input[type="checkbox"]')[0].setValue(true)
    await wrapper.find('.page-head button').trigger('click')
    await flushPromises()

    expect(wrapper.find('[role="alert"]').text()).toMatch(/blocked the new tab/)
  })
})
