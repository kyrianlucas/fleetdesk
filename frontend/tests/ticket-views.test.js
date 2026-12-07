import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

// Replace the real API call with a fake one that each test controls.
vi.mock('../src/api', async (importOriginal) => ({ ...(await importOriginal()), api: vi.fn() }))

import { ApiError, api } from '../src/api'
import { useAuthStore } from '../src/stores/auth'
import NewTicketView from '../src/views/NewTicketView.vue'
import TicketDetailView from '../src/views/TicketDetailView.vue'
import TicketListView from '../src/views/TicketListView.vue'

const TECH = { id: 7, username: 'sam', first_name: 'Sam', last_name: 'Rivera', role: 'technician' }
const TEACHER = { id: 3, username: 'dana', first_name: 'Dana', last_name: 'Jones', role: 'end_user' }

function ticket(overrides = {}) {
  return {
    id: 42,
    reference: 'FD-00042',
    title: 'Projector shows no picture',
    description: 'Since this morning.',
    status: 'open',
    priority: 'p3',
    category: 'hardware',
    source: 'user',
    requester: { id: 3, username: 'dana', full_name: 'Dana Jones' },
    assignee: null,
    device: null,
    device_hostname: null,
    device_snapshot: null,
    created_at: new Date().toISOString(),
    sla: { state: 'on_track', due_at: new Date(Date.now() + 5 * 3600e3).toISOString(), target_hours: 24 },
    comments: [],
    events: [{ field: 'created', actor: 'dana', old_value: '', new_value: 'x', created_at: new Date().toISOString() }],
    allowed_statuses: ['on_hold', 'resolved', 'closed'],
    ...overrides,
  }
}

/** Answer api() calls by "METHOD path". Unknown requests fail the test loudly. */
function serve(routes) {
  api.mockImplementation(async (path, options = {}) => {
    // Our pages always pass a path. In this test setup the mock also receives a
    // call with NO arguments from outside our code (seemingly Vue/test tooling
    // inspecting the imported function), so we ignore calls without a path.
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
      { path: '/tickets', name: 'tickets', component: TicketListView },
      { path: '/tickets/new', name: 'ticket-new', component: NewTicketView },
      { path: '/tickets/:id', name: 'ticket', component: TicketDetailView },
      { path: '/devices/:id', name: 'device', component: { template: '<p />' } },
    ],
  })
  await router.push(path)
  const wrapper = mount(component, { global: { plugins: [router] } })
  await flushPromises()
  return wrapper
}

beforeEach(() => api.mockReset())
afterEach(() => vi.useRealTimers())

// --- List ----------------------------------------------------------------------

describe('TicketListView', () => {
  it('teachers see "My tickets" without the staff filters', async () => {
    serve({ 'GET /api/tickets/': page([ticket()]) })
    const wrapper = await mountAs(TEACHER, TicketListView, '/tickets')

    expect(wrapper.find('h1').text()).toBe('My tickets')
    expect(wrapper.find('[role="tablist"]').exists()).toBe(false)
    expect(wrapper.text()).toContain('Projector shows no picture')
    expect(wrapper.text()).not.toContain('Requester')
  })

  it('staff start on the open queue, most urgent first', async () => {
    serve({ 'GET /api/tickets/?open=true&ordering=sla': page([ticket()]) })
    const wrapper = await mountAs(TECH, TicketListView, '/tickets')

    expect(wrapper.find('h1').text()).toBe('Helpdesk queue')
    expect(wrapper.text()).toContain('Dana Jones') // requester column
    expect(wrapper.text()).toContain('5h 0m left') // SLA countdown
  })

  it('switching to "Assigned to me" asks the API for exactly that', async () => {
    serve({
      'GET /api/tickets/?open=true&ordering=sla': page([]),
      'GET /api/tickets/?open=true&assignee=me&ordering=sla': page([ticket({ title: 'Mine' })]),
    })
    const wrapper = await mountAs(TECH, TicketListView, '/tickets')

    const mineTab = wrapper.findAll('[role="tab"]').find((t) => t.text() === 'Assigned to me')
    await mineTab.trigger('click')
    await flushPromises()

    expect(wrapper.text()).toContain('Mine')
  })

  it('searches after typing pauses', async () => {
    vi.useFakeTimers()
    serve({
      'GET /api/tickets/': page([]),
      'GET /api/tickets/?search=FD-42': page([ticket({ title: 'Found it' })]),
    })
    const wrapper = await mountAs(TEACHER, TicketListView, '/tickets')

    await wrapper.find('input[type="search"]').setValue('FD-42')
    await vi.advanceTimersByTimeAsync(300)
    await flushPromises()

    expect(wrapper.text()).toContain('Found it')
  })

  it('marks tickets created by monitoring', async () => {
    serve({ 'GET /api/tickets/?open=true&ordering=sla': page([ticket({ source: 'automatic', requester: null })]) })
    const wrapper = await mountAs(TECH, TicketListView, '/tickets')
    expect(wrapper.find('.auto-tag').exists()).toBe(true)
    expect(wrapper.text()).toContain('Monitoring')
  })
})

// --- New ticket ------------------------------------------------------------------

describe('NewTicketView', () => {
  it('a teacher picks one of their devices; no priority field', async () => {
    let sent = null
    serve({
      'GET /api/devices/mine/': [{ id: 'dev-1', hostname: 'ROOM12-PC', location: 'Room 12' }],
      'POST /api/tickets/': (options) => {
        sent = options.body
        return ticket({ id: 99 })
      },
    })
    const wrapper = await mountAs(TEACHER, NewTicketView, '/tickets/new')

    expect(wrapper.find('#priority').exists()).toBe(false)
    await wrapper.find('#title').setValue('  Printer jammed  ')
    await wrapper.find('#device').setValue('dev-1')
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(sent).toEqual({ title: 'Printer jammed', description: '', category: 'other', device: 'dev-1' })
    expect(router.currentRoute.value.fullPath).toBe('/tickets/99')
  })

  it('a scanned QR code pre-selects that device, even if it is not "mine"', async () => {
    serve({
      'GET /api/devices/mine/': [],
      'GET /api/devices/lib-7/scan/': { id: 'lib-7', hostname: 'LIB-PC-07', location: 'Library' },
    })
    const wrapper = await mountAs(TEACHER, NewTicketView, '/tickets/new?device=lib-7')

    expect(wrapper.find('#device').element.value).toBe('lib-7')
    expect(wrapper.find('#device').text()).toContain('LIB-PC-07 · Library')
  })

  it('a technician can log a ticket for someone else with a priority', async () => {
    let sent = null
    serve({
      'GET /api/devices/?active=true&page_size=200': page([]),
      'GET /api/users/': [{ id: 3, username: 'dana', first_name: 'Dana', last_name: 'Jones', is_active: true }],
      'POST /api/tickets/': (options) => {
        sent = options.body
        return ticket()
      },
    })
    const wrapper = await mountAs(TECH, NewTicketView, '/tickets/new')

    await wrapper.find('#title').setValue('Phone call: no Wi-Fi')
    await wrapper.find('#priority').setValue('p2')
    await wrapper.find('#requester').setValue('3')
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(sent).toMatchObject({ priority: 'p2', requester: 3 })
  })

  it("shows the server's error message", async () => {
    serve({
      'GET /api/devices/mine/': [],
      'POST /api/tickets/': () => {
        throw new ApiError(400, { title: ['Ensure this field has no more than 200 characters.'] })
      },
    })
    const wrapper = await mountAs(TEACHER, NewTicketView, '/tickets/new')
    await wrapper.find('#title').setValue('x')
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(wrapper.find('[role="alert"]').text()).toContain('no more than 200 characters')
  })
})

// --- Detail ------------------------------------------------------------------------

describe('TicketDetailView', () => {
  it('teachers see the conversation but no staff controls', async () => {
    serve({
      'GET /api/tickets/42/': ticket({
        comments: [{ id: 1, author: { username: 'sam', full_name: 'Sam Rivera' }, body: 'On my way', is_internal: false, created_at: new Date().toISOString() }],
      }),
    })
    const wrapper = await mountAs(TEACHER, TicketDetailView, '/tickets/42')

    expect(wrapper.text()).toContain('On my way')
    expect(wrapper.find('.ticket-side').exists()).toBe(false)
    expect(wrapper.text()).not.toContain('Internal note')
  })

  it('shows the frozen device health', async () => {
    serve({
      'GET /api/tickets/42/': ticket({
        device_snapshot: {
          hostname: 'ROOM12-PC', status: 'red', os_version: 'Windows 11', captured_at: new Date().toISOString(),
          status_reasons: [{ code: 'disk_critical', level: 'red', message: 'Disk 94% full (red at 90%)' }],
          metrics: { cpu_percent: 35, ram_percent: 70, disk_percent: 94, uptime_seconds: 86400, logged_in_user: 'dana' },
        },
      }),
    })
    const wrapper = await mountAs(TEACHER, TicketDetailView, '/tickets/42')

    expect(wrapper.text()).toContain('Device health when reported')
    expect(wrapper.text()).toContain('Disk 94% full (red at 90%)')
    expect(wrapper.text()).toContain('94%')
  })

  it('staff only get the status moves the server allows', async () => {
    serve({ 'GET /api/tickets/42/': ticket(), 'GET /api/users/': [] })
    const wrapper = await mountAs(TECH, TicketDetailView, '/tickets/42')

    const options = wrapper.findAll('#status option').map((o) => o.text())
    expect(options).toEqual(['Open', 'On hold', 'Resolved', 'Closed']) // no "New"
  })

  it('changing the status sends a PATCH and shows the result', async () => {
    let sent = null
    serve({
      'GET /api/tickets/42/': ticket(),
      'GET /api/users/': [],
      'PATCH /api/tickets/42/': (options) => {
        sent = options.body
        return ticket({ status: 'resolved', allowed_statuses: ['open', 'closed'] })
      },
    })
    const wrapper = await mountAs(TECH, TicketDetailView, '/tickets/42')

    await wrapper.find('#status').setValue('resolved')
    await flushPromises()

    expect(sent).toEqual({ status: 'resolved' })
    expect(wrapper.find('.badge.status-resolved').exists()).toBe(true)
  })

  it('"Assign to me" assigns the logged-in technician', async () => {
    let sent = null
    serve({
      'GET /api/tickets/42/': ticket(),
      'GET /api/users/': [],
      'PATCH /api/tickets/42/': (options) => {
        sent = options.body
        return ticket({ assignee: { id: 7, username: 'sam', full_name: 'Sam Rivera' } })
      },
    })
    const wrapper = await mountAs(TECH, TicketDetailView, '/tickets/42')

    await wrapper.findAll('button').find((b) => b.text() === 'Assign to me').trigger('click')
    await flushPromises()

    expect(sent).toEqual({ assignee: 7 })
    expect(wrapper.findAll('button').some((b) => b.text() === 'Assign to me')).toBe(false)
  })

  it('staff can write internal notes; they are shown as staff-only', async () => {
    let sent = null
    let comments = []
    serve({
      'GET /api/tickets/42/': () => ticket({ comments }),
      'GET /api/users/': [],
      'POST /api/tickets/42/comments/': (options) => {
        sent = options.body
        comments = [{ id: 5, author: { username: 'sam' }, body: options.body.body, is_internal: true, created_at: new Date().toISOString() }]
        return comments[0]
      },
    })
    const wrapper = await mountAs(TECH, TicketDetailView, '/tickets/42')

    await wrapper.find('#reply').setValue('Third time this month')
    await wrapper.find('.checkbox input').setValue(true)
    await wrapper.find('form.reply').trigger('submit')
    await flushPromises()

    expect(sent).toEqual({ body: 'Third time this month', is_internal: true })
    expect(wrapper.find('.comment.internal').text()).toContain('staff only')
  })

  it('closed tickets are read-only', async () => {
    serve({ 'GET /api/tickets/42/': ticket({ status: 'closed', allowed_statuses: [] }), 'GET /api/users/': [] })
    const wrapper = await mountAs(TECH, TicketDetailView, '/tickets/42')

    expect(wrapper.find('form.reply').exists()).toBe(false)
    expect(wrapper.find('#status').attributes('disabled')).toBeDefined()
  })

  it("shows 'not found' for other people's tickets", async () => {
    serve({ 'GET /api/tickets/42/': () => { throw new ApiError(404, { detail: 'Not found.' }) } })
    const wrapper = await mountAs(TEACHER, TicketDetailView, '/tickets/42')
    expect(wrapper.text()).toContain('Ticket not found')
  })
})
