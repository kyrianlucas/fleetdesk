import { describe, expect, it } from 'vitest'

import {
  assignableUsers,
  eventText,
  formatDuration,
  personName,
  slaInfo,
} from '../src/utils/tickets'

const NOW = new Date('2026-12-01T12:00:00Z').getTime()
const inHours = (h) => new Date(NOW + h * 3600 * 1000).toISOString()

describe('formatDuration', () => {
  it.each([
    [30, 'under 1m'],
    [5 * 60, '5m'],
    [2 * 3600 + 5 * 60, '2h 5m'],
    [26 * 3600, '1d 2h'],
    [-90 * 60, '1h 30m'], // negative (overdue) shows the size only
  ])('%i seconds -> %s', (seconds, text) => {
    expect(formatDuration(seconds)).toBe(text)
  })
})

describe('slaInfo', () => {
  it('counts down from the due time while the page is open', () => {
    const sla = { state: 'on_track', due_at: inHours(3), target_hours: 8 }
    expect(slaInfo(sla, NOW)).toEqual({ text: '3h 0m left', tone: 'green' })
    expect(slaInfo(sla, NOW + 3600 * 1000).text).toBe('2h 0m left')
  })

  it('turns yellow in the last quarter of the time', () => {
    const sla = { state: 'on_track', due_at: inHours(1.5), target_hours: 8 } // 25% = 2h
    expect(slaInfo(sla, NOW).tone).toBe('yellow')
  })

  it('shows how long ago it was breached', () => {
    const sla = { state: 'on_track', due_at: inHours(-2), target_hours: 4 }
    expect(slaInfo(sla, NOW)).toEqual({ text: 'Breached 2h 0m ago', tone: 'red' })
  })

  it('handles paused and met', () => {
    expect(slaInfo({ state: 'paused', seconds_remaining: 5400 }, NOW)).toEqual({
      text: 'Paused · 1h 30m left',
      tone: 'grey',
    })
    expect(slaInfo({ state: 'met' }, NOW)).toEqual({ text: 'SLA met', tone: 'green' })
  })
})

describe('eventText', () => {
  it('describes history in plain words', () => {
    expect(eventText({ field: 'created', actor: 'ms.jones' })).toBe('ms.jones created the ticket')
    expect(
      eventText({ field: 'status', actor: 'sam', old_value: 'Open', new_value: 'Resolved' }),
    ).toBe('sam changed status from Open to Resolved')
    expect(eventText({ field: 'assignee', actor: null, old_value: '', new_value: 'sam' })).toBe(
      'FleetDesk changed assignee from nobody to sam',
    )
  })
})

describe('assignableUsers', () => {
  it('keeps only active technicians and admins, sorted', () => {
    const users = [
      { username: 'zed', role: 'technician', is_active: true },
      { username: 'teacher', role: 'end_user', is_active: true },
      { username: 'gone', role: 'technician', is_active: false },
      { username: 'amy', role: 'admin', is_active: true },
    ]
    expect(assignableUsers(users).map((u) => u.username)).toEqual(['amy', 'zed'])
  })
})

describe('personName', () => {
  it('prefers the full name', () => {
    expect(personName({ username: 'dj', full_name: 'Dana Jones' })).toBe('Dana Jones')
    expect(personName(null)).toBe('—')
  })
})
