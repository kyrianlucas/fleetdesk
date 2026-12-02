/** Where someone lands after logging in: staff go to the dashboard, everyone else to tickets. */
export function homeFor(auth) {
  return auth.isTech ? { name: 'dashboard' } : { name: 'tickets' }
}
