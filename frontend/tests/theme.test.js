import { beforeEach, describe, expect, it } from 'vitest'

import { useTheme } from '../src/composables/useTheme'
import { initials } from '../src/utils/initials'

describe('initials', () => {
  it('takes the first letter of the first and last name', () => {
    expect(initials('Sam Rivera')).toBe('SR')
    expect(initials('Mary Ann de Vries')).toBe('MV')
  })

  it('splits usernames on dots, dashes and underscores', () => {
    expect(initials('dana.jones')).toBe('DJ')
    expect(initials('lab_tech-2')).toBe('L2')
  })

  it('copes with one word or nothing', () => {
    expect(initials('admin')).toBe('A')
    expect(initials('')).toBe('?')
    expect(initials(null)).toBe('?')
  })
})

describe('useTheme', () => {
  beforeEach(() => localStorage.clear())

  it('puts the theme on <html> and flips it', () => {
    const { theme, toggle } = useTheme()
    const first = theme.value
    expect(document.documentElement.dataset.theme).toBe(first)

    toggle()
    const second = first === 'dark' ? 'light' : 'dark'
    expect(theme.value).toBe(second)
    expect(document.documentElement.dataset.theme).toBe(second)
  })

  it('remembers the choice for next time', () => {
    const { theme, toggle } = useTheme()
    toggle()
    expect(localStorage.getItem('fleetdesk.theme')).toBe(theme.value)
  })
})
