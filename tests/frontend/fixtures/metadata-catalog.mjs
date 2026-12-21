import contract from '../../../contracts/metadata.json' with {type:'json'}
import {setMetadataFields} from '../../../frontend/src/features/metadata/metadata-fields.js'

const releaseTypes = {SINGLE:'Single', EP:'EP', ALBUM:'Album', COMPILATION:'Compilation'}
const descriptors = scope => Object.entries(contract[scope]).map(([key,{label,type,action=key,tagFields}])=>({key,label,type,action,...(tagFields?.length?{tagFields:[...tagFields]}:{})}))
export const metadataCatalog = {
  releaseTypes,
  releaseTypeOptions: Object.values(releaseTypes),
  album: descriptors('album'),
  track: descriptors('track')
}
setMetadataFields(metadataCatalog)
