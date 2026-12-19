// Derive an explicit edit from the displayed snapshot and draft.
export function metadataChanges(before, after, fields) {
  const meta = {}, sources = {}, remove = []
  for (const {key} of fields) {
    if (!Object.hasOwn(after.meta, key)) {
      if (Object.hasOwn(before.meta ?? {}, key)) remove.push(key)
      continue
    }
    const value = after.meta[key]
    const source = after.sources[key]
    if (JSON.stringify(before.meta?.[key]) !== JSON.stringify(value) || before.sources?.[key] !== source) {
      meta[key] = value
      sources[key] = source
    }
  }
  return {meta, sources, remove}
}
