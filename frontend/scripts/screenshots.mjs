/**
 * Takes the README screenshots (and the dashboard GIF) with a real browser.
 *
 * Needs the app running with demo data (see "Demo" in the main README), then:
 *
 *   npx playwright install chromium          (once)
 *   $env:STAFF_USER="..."; $env:STAFF_PASSWORD="..."
 *   $env:TEACHER_USER="..."; $env:TEACHER_PASSWORD="..."
 *   npm run screenshots
 *
 * Files are written to docs/screenshots/. Optional: BASE_URL (default http://localhost:5173),
 * SCREENSHOT_DEVICE (hostname for the device page and scan page; default: the first red device).
 */
import { mkdirSync, writeFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

import gifenc from 'gifenc' // an older CommonJS package: import it whole, then pick
import { chromium } from 'playwright'
import { PNG } from 'pngjs'

const { applyPalette, GIFEncoder, quantize } = gifenc

const BASE = process.env.BASE_URL || 'http://localhost:5173'
const OUT_DIR = fileURLToPath(new URL('../../docs/screenshots/', import.meta.url))
const staff = { username: process.env.STAFF_USER, password: process.env.STAFF_PASSWORD }
const teacher = { username: process.env.TEACHER_USER, password: process.env.TEACHER_PASSWORD }

if (!staff.username || !staff.password || !teacher.username || !teacher.password) {
  console.error('Set STAFF_USER, STAFF_PASSWORD, TEACHER_USER and TEACHER_PASSWORD first.')
  process.exit(2)
}
mkdirSync(OUT_DIR, { recursive: true })

async function login(page, user, next = '/') {
  await page.goto(`${BASE}/login?next=${encodeURIComponent(next)}`)
  await page.fill('#username', user.username)
  await page.fill('#password', user.password)
  await Promise.all([
    page.waitForURL((url) => !url.pathname.startsWith('/login')),
    page.click('button[type="submit"]'),
  ])
}

async function shot(page, name, options = {}) {
  await page.screenshot({ path: OUT_DIR + name, ...options })
  console.log(`saved ${name}`)
}

/** Capture `frames` screenshots `everyMs` apart and save them as an animated GIF. */
async function recordGif(page, name, { frames, everyMs }) {
  const gif = GIFEncoder()
  let palette = null
  for (let i = 0; i < frames; i++) {
    const { width, height, data } = PNG.sync.read(await page.screenshot())
    // One palette (from the first frame) for the whole GIF: smaller file, no colour flicker.
    palette ??= quantize(data, 128)
    gif.writeFrame(applyPalette(data, palette), width, height, {
      palette: i === 0 ? palette : undefined,
      delay: everyMs,
    })
    await page.waitForTimeout(everyMs)
  }
  gif.finish()
  writeFileSync(OUT_DIR + name, gif.bytes())
  console.log(`saved ${name} (${frames} frames)`)
}

const browser = await chromium.launch()
try {
  // --- Staff views --------------------------------------------------------------
  const staffContext = await browser.newContext({
    viewport: { width: 1400, height: 900 },
    colorScheme: 'light',
  })
  const page = await staffContext.newPage()
  await page.goto(`${BASE}/login`)
  await page.locator('.login-card').waitFor()
  await page.waitForTimeout(300)
  await shot(page, 'login.png')

  await login(page, staff, '/')
  await page.locator('.connection-live').waitFor()
  await page.waitForTimeout(1500)
  await shot(page, 'dashboard.png')

  await page.setViewportSize({ width: 1200, height: 720 }) // a smaller GIF
  await page.waitForTimeout(500)
  await recordGif(page, 'dashboard.gif', { frames: 24, everyMs: 500 })
  await page.setViewportSize({ width: 1400, height: 900 })

  // The same dashboard in the dark theme (it follows the computer's setting).
  await page.emulateMedia({ colorScheme: 'dark' })
  await page.reload()
  await page.locator('.connection-live').waitFor()
  await page.waitForTimeout(1500)
  await shot(page, 'dashboard-dark.png')
  await page.emulateMedia({ colorScheme: 'light' })
  await page.reload()
  await page.locator('.connection-live').waitFor()

  // SCREENSHOT_DEVICE=OFFICE-PC-02 picks a device; otherwise the first red one.
  const wanted = process.env.SCREENSHOT_DEVICE
  const tile = wanted
    ? page.locator(`.tile-link[aria-label="Open ${wanted}"]`)
    : page.locator('.tile-link:has(.tile-red)').first()
  const redDevicePath = await tile.getAttribute('href')
  await page.goto(BASE + redDevicePath)
  await page.locator('.viz-line').first().waitFor()
  await page.waitForTimeout(1000)
  await shot(page, 'device.png', { fullPage: true })

  await page.goto(`${BASE}/tickets`)
  await page.locator('table.table').waitFor()
  await page.waitForTimeout(500)
  await shot(page, 'queue.png')

  await page.getByRole('link', { name: 'Laptop very slow since Monday' }).click()
  await page.locator('.comment').first().waitFor()
  await page.waitForTimeout(500)
  await shot(page, 'ticket.png', { fullPage: true })

  // The label sheet needs the login token, so fetch it from inside the logged-in page.
  await page.goto(`${BASE}/devices`)
  await page.locator('table.table').waitFor()
  await page.evaluate(async () => {
    const refresh = sessionStorage.getItem('fleetdesk.refresh')
    const tokens = await fetch('/api/auth/token/refresh/', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh }),
    }).then((r) => r.json())
    sessionStorage.setItem('fleetdesk.refresh', tokens.refresh)
    const auth = { Authorization: `Bearer ${tokens.access}` }
    const page = await fetch('/api/devices/?active=true&page_size=12', { headers: auth })
      .then((r) => r.json())
    const ids = page.results.map((d) => d.id).join(',')
    const html = await fetch(`/api/devices/labels/?ids=${ids}`, { headers: auth }).then((r) => r.text())
    document.open()
    document.write(html)
    document.close()
  })
  await page.locator('.label').first().waitFor()
  await shot(page, 'labels.png', { clip: { x: 0, y: 0, width: 760, height: 520 } })
  await staffContext.close()

  // --- Teacher on a phone, after scanning a QR label -----------------------------
  const phone = await browser.newContext({
    viewport: { width: 390, height: 760 },
    deviceScaleFactor: 2,
    isMobile: true,
    hasTouch: true,
    colorScheme: 'light',
  })
  const phonePage = await phone.newPage()
  await login(phonePage, teacher, redDevicePath)
  await phonePage.locator('.scan-card').waitFor()
  await phonePage.waitForTimeout(500)
  await shot(phonePage, 'scan.png')
  await phone.close()
} finally {
  await browser.close()
}
