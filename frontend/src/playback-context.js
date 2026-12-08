// An inspected track is not necessarily the currently playing track.
export const playbackTabs = ['/now-playing', '/lyrics', '/credits', '/info', '/signal']
export function inspectedId(route) {
  const id = route.query?.id
  return playbackTabs.includes(route.path) && typeof id === 'string' && id ? id : null
}
export function playbackLink(route, path) {
  const id = inspectedId(route)
  return id && playbackTabs.includes(path) ? {path, query:{id}} : path
}
export function playbackTarget(route, current) {
  return inspectedId(route) || current?.id || null
}

// Replace only within the same playback context; entering or leaving a preview is a new visit.
export function replacePlaybackLink(from, to) {
  const target = typeof to === 'string' ? {path:to} : to
  return playbackTabs.includes(from.path) && playbackTabs.includes(target.path)
    && inspectedId(from) === inspectedId(target)
}
