/**
 * Light or dark theme.
 *
 * The first time, we follow the computer's setting (prefers-color-scheme).
 * When the user clicks the toggle, their choice is saved in localStorage and
 * wins from then on. The theme is a `data-theme` attribute on <html>; all the
 * colours in styles.css are CSS variables that change with it.
 *
 * index.html runs the same check before the app loads, so the page doesn't
 * flash white before turning dark.
 */
import { ref } from 'vue'

const STORAGE_KEY = 'fleetdesk.theme'

function systemTheme() {
  return window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
}

function savedTheme() {
  try {
    const value = localStorage.getItem(STORAGE_KEY)
    return value === 'dark' || value === 'light' ? value : null
  } catch {
    return null // storage can be blocked (private mode, strict settings)
  }
}

// One shared value for the whole app.
const theme = ref(savedTheme() ?? systemTheme())

function apply(value) {
  document.documentElement.dataset.theme = value
}

export function useTheme() {
  apply(theme.value)

  function toggle() {
    theme.value = theme.value === 'dark' ? 'light' : 'dark'
    apply(theme.value)
    try {
      localStorage.setItem(STORAGE_KEY, theme.value)
    } catch {
      // Not saved, but the theme still changes for this visit.
    }
  }

  return { theme, toggle }
}
