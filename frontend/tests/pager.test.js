import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

vi.mock('../src/api', async (importOriginal) => ({ ...(await importOriginal()), api: vi.fn() }))

import { api } from '../src/api'
import PagerBar from '../src/components/PagerBar.vue'
import { useAuthStore } from '../src/stores/auth'
import TicketListView from '../src/views/TicketListView.vue'

describe('PagerBar', () => {
  it('shows where you are and which way you can go', async () => {
    const wrapper = mount(PagerBar, { props: { page: 2, count: 133, pageSize: 50 } })

    expect(wrapper.text()).toContain('51–100 of 133')
    const [previous, next] = wrapper.findAll('button')
    expect(previous.attributes('disabled')).toBeUndefined()
    expect(next.attributes('disabled')).toBeUndefined()

    await next.trigger('click')
    expect(wrapper.emitted('change')[0]).toEqual([3])
  })

  it('disables Next on the last page', () => {
    const wrapper = mount(PagerBar, { props: { page: 3, count: 133, pageSize: 50 } })
    expect(wrapper.text()).toContain('101–133 of 133')
    expect(wrapper.findAll('button')[1].attributes('disabled')).toBeDefined()
  })

  it('is hidden when everything fits on one page', () => {
    const wrapper = mount(PagerBar, { props: { page: 1, count: 12 } })
    expect(wrapper.find('nav').exists()).toBe(false)
  })
})

describe('TicketListView paging', () => {
  beforeEach(() => api.mockReset())

  it('asks the server for the next page and shows it', async () => {
    const pageOf = (title, n) => ({
      count: 60,
      results: Array.from({ length: n }, (_, i) => ({
        id: i, reference: `FD-${i}`, title: `${title} ${i}`, status: 'open', priority: 'p3',
        source: 'user', requester: null, assignee: null, created_at: new Date().toISOString(),
        sla: { state: 'on_track', due_at: new Date(Date.now() + 3600e3).toISOString(), target_hours: 24 },
      })),
    })
    api.mockImplementation(async (path) => {
      if (path === undefined) return undefined
      if (path === '/api/tickets/?open=true&ordering=sla') return pageOf('first', 50)
      if (path === '/api/tickets/?open=true&ordering=sla&page=2') return pageOf('second', 10)
      throw new Error(`unexpected api call: ${path}`)
    })
    setActivePinia(createPinia())
    useAuthStore().user = { id: 1, username: 'sam', role: 'technician' }
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/tickets', name: 'tickets', component: TicketListView },
        { path: '/tickets/new', name: 'ticket-new', component: { template: '<p />' } },
        { path: '/tickets/:id', name: 'ticket', component: { template: '<p />' } },
      ],
    })
    await router.push('/tickets')
    const wrapper = mount(TicketListView, { global: { plugins: [router] } })
    await flushPromises()

    expect(wrapper.text()).toContain('1–50 of 60')
    await wrapper.findAll('.pager button')[1].trigger('click') // Next
    await flushPromises()

    expect(wrapper.text()).toContain('51–60 of 60')
    expect(wrapper.text()).toContain('second 0')
  })
})
