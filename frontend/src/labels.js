import { api } from './api'

/**
 * Open the printable QR label sheet for some devices in a new tab.
 *
 * The sheet needs our login token, so a plain link won't do. We open the new
 * tab FIRST (browsers only allow pop-ups right after a click), then fetch the
 * HTML with the token and write it into that tab.
 */
export async function openLabelSheet(deviceIds) {
  const tab = window.open('', '_blank')
  if (!tab) throw new Error('Your browser blocked the new tab. Allow pop-ups for FleetDesk.')
  tab.document.title = 'Preparing labels…'
  try {
    const query = new URLSearchParams({ ids: deviceIds.join(',') })
    const html = await api(`/api/devices/labels/?${query}`, { as: 'text' })
    tab.document.open()
    tab.document.write(html)
    tab.document.close()
  } catch (error) {
    tab.close()
    throw error
  }
}
