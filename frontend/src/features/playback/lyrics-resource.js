const pendingOffsets = new Map()
const lyricsPath = id => '/lyrics/' + encodeURIComponent(id)

export async function readOnlineLyrics(id, api) {
  // A quick return to the view must not read ahead of its last adjustment.
  while (pendingOffsets.has(id)) await pendingOffsets.get(id).catch(() => {})
  return api(lyricsPath(id))
}

export function saveOnlineLyricOffset(id, offset_ms, api) {
  const previous = pendingOffsets.get(id) || Promise.resolve()
  const write = previous.catch(() => {}).then(() => api(lyricsPath(id) + '/offset', 'PUT', {offset_ms}))
  pendingOffsets.set(id, write)
  const cleanup = () => { if (pendingOffsets.get(id) === write) pendingOffsets.delete(id) }
  write.then(cleanup, cleanup)
  return write
}
