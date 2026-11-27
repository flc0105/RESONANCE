// Display units only; edits and integrity checks always use exact byte counts.
export function humanSize(bytes) {
  if (!Number.isFinite(bytes) || bytes < 0) return '—'
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  let value = bytes, unit = 0
  while (value >= 1000 && unit < units.length - 1) { value /= 1000; unit++ }
  return `${unit ? value.toFixed(2).replace(/\.?0+$/, '') : value} ${units[unit]}`
}
export function exactSize(bytes) {
  return Number.isFinite(bytes) && bytes >= 0 ? `${bytes.toLocaleString()} bytes` : ''
}
