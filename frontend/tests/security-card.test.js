import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import SecurityCard from '../src/components/SecurityCard.vue'

const GOOD = {
  antivirus_enabled: true,
  antivirus_up_to_date: true,
  firewall_enabled: true,
  disk_encrypted: true,
  reboot_pending: false,
  days_since_update: 4,
  update_max_days: 30,
  checked_at: new Date().toISOString(),
}

function rows(security) {
  const wrapper = mount(SecurityCard, { props: { security } })
  return Object.fromEntries(
    wrapper.findAll('.checklist li').map((li) => [
      li.find('.check-label').text(),
      { state: li.classes().find((c) => c.startsWith('check-')), text: li.find('.check-text').text() },
    ]),
  )
}

describe('SecurityCard', () => {
  it('explains when there is no report yet', () => {
    const wrapper = mount(SecurityCard, { props: { security: null } })
    expect(wrapper.text()).toContain('No security report yet')
  })

  it('shows six checks, all OK for a healthy device', () => {
    const result = rows(GOOD)
    expect(Object.keys(result)).toEqual([
      'Antivirus', 'Virus definitions', 'Firewall', 'Disk encryption', 'Restart', 'Updates',
    ])
    expect(Object.values(result).every((r) => r.state === 'check-ok')).toBe(true)
    expect(result.Updates.text).toContain('4 days ago')
  })

  it('marks problems, in words as well as colour', () => {
    const result = rows({ ...GOOD, antivirus_enabled: false, reboot_pending: true, days_since_update: 47 })
    expect(result.Antivirus).toEqual({ state: 'check-problem', text: 'Problem: Turned off' })
    expect(result.Restart.state).toBe('check-problem') // true = problem for this one
    expect(result.Updates.state).toBe('check-problem') // over the 30-day threshold
  })

  it('shows unknown checks as unknown, never as a problem', () => {
    const result = rows({ ...GOOD, antivirus_enabled: null, days_since_update: null })
    expect(result.Antivirus.state).toBe('check-unknown')
    expect(result.Antivirus.text).toContain("Can't check")
    expect(result.Updates.state).toBe('check-unknown')
  })
})
