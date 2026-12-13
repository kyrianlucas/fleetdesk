/**
 * "Sam Rivera" -> "SR", "dana.jones" -> "DJ", "admin" -> "A".
 * Used for the small round avatars next to people's names.
 */
export function initials(name) {
  const parts = String(name ?? '')
    .trim()
    .split(/[\s._-]+/)
    .filter(Boolean)
  if (parts.length === 0) return '?'
  const letters = parts.length === 1 ? parts[0][0] : parts[0][0] + parts[parts.length - 1][0]
  return letters.toUpperCase()
}
