import {reactive} from 'vue'

export const albumFields = reactive([])
export const trackFields = reactive([])
export const ReleaseType = reactive({})
export const releaseTypes = reactive([])

export function setMetadataFields(catalog) {
  albumFields.splice(0, albumFields.length, ...(catalog?.album ?? []))
  trackFields.splice(0, trackFields.length, ...(catalog?.track ?? []))
  for (const key of Object.keys(ReleaseType)) delete ReleaseType[key]
  Object.assign(ReleaseType, catalog?.releaseTypes)
  releaseTypes.splice(0, releaseTypes.length, ...(catalog?.releaseTypeOptions ?? []))
}
