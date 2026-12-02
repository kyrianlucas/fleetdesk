import { describe, expect, it } from 'vitest'

import {
  countByStatus,
  filterDevices,
  formatUptime,
  metricLevel,
  sortDevices,
  timeAgo,
} from '../src/utils/devices'
import { device } from './helpers'

describe('sortDevices', () => {
  it('puts problems first, then sorts by name', () => {
    const list = [
      device({ hostname: 'B', status: 'green' }),
      device({ hostname: 'Z', status: 'red' }),
      device({ hostname: 'A', status: 'green' }),
      device({ hostname: 'M', status: 'yellow' }),
    ]
    expect(sortDevices(list).map((d) => d.hostname)).toEqual(['Z', 'M', 'A', 'B'])
  })

  it('does not change the original list', () => {
    const list = [device({ hostname: 'B' }), device({ hostname: 'A' })]
    sortDevices(list)
    expect(list[0].hostname).toBe('B')
  })
})

describe('countByStatus', () => {
  it('counts each colour', () => {
    const list = ['red', 'green', 'green', 'yellow'].map((status, i) =>
      device({ id: String(i), status }),
    )
    expect(countByStatus(list)).toEqual({ red: 1, yellow: 1, green: 2, total: 4 })
  })
})

describe('filterDevices', () => {
  const list = [
    device({ hostname: 'LIB-PC-01', status: 'red', location: 'Library' }),
    device({ hostname: 'GYM-PC-01', status: 'green', asset_tag: 'SD-777' }),
    device({
      hostname: 'OFFICE-1',
      status: 'green',
      latest_snapshot: { logged_in_user: 'dana.jones' },
    }),
  ]
  const names = (filters) => filterDevices(list, filters).map((d) => d.hostname)

  it('filters by colour', () => {
    expect(names({ status: 'red' })).toEqual(['LIB-PC-01'])
  })

  it('searches hostname, location, asset tag and user, ignoring case', () => {
    expect(names({ query: 'library' })).toEqual(['LIB-PC-01'])
    expect(names({ query: 'sd-7' })).toEqual(['GYM-PC-01'])
    expect(names({ query: 'DANA' })).toEqual(['OFFICE-1'])
  })

  it('combines both', () => {
    expect(names({ status: 'green', query: 'pc' })).toEqual(['GYM-PC-01'])
  })
})

describe('timeAgo', () => {
  const now = new Date('2026-12-01T12:00:00Z').getTime()
  const ago = (seconds) => new Date(now - seconds * 1000).toISOString()

  it.each([
    [3, 'just now'],
    [45, '45s ago'],
    [180, '3 min ago'],
    [7200, '2 h ago'],
    [86400, '1 day ago'],
    [5 * 86400, '5 days ago'],
  ])('%i seconds -> %s', (seconds, text) => {
    expect(timeAgo(ago(seconds), now)).toBe(text)
  })

  it('says never when there is no date', () => {
    expect(timeAgo(null, now)).toBe('never')
  })
})

describe('formatUptime', () => {
  it.each([
    [59 * 60, '59m'],
    [3 * 3600 + 5 * 60, '3h 5m'],
    [3 * 86400 + 2 * 3600, '3d 2h'],
    [null, '–'],
  ])('%s -> %s', (seconds, text) => {
    expect(formatUptime(seconds)).toBe(text)
  })
})

describe('metricLevel', () => {
  it("uses the server's reasons, so colours match the server's thresholds", () => {
    const d = device({
      status_reasons: [
        { code: 'disk_critical', level: 'red', message: '' },
        { code: 'cpu_high', level: 'yellow', message: '' },
      ],
    })
    expect(metricLevel(d, 'disk')).toBe('red')
    expect(metricLevel(d, 'cpu')).toBe('yellow')
    expect(metricLevel(d, 'ram')).toBe('')
  })
})
