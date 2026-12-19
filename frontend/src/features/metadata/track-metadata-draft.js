import {ref,computed} from 'vue'
import {trackFields} from './metadata-fields.js'
import {metadataChanges} from './metadata-changes.js'

// Track drafts live only as long as the album editor session. The caller owns
// transport cancellation and supplies the album-specific loader.
export function useTrackMetadataDraft({clearTracks,load,isAlive}){
const trackRows=ref([]),trackLoading=ref(false),trackLoaded=ref(false),trackError=ref('')
const selectedField=ref('')
const currentField=computed(()=>trackFields.find(f=>f.key===selectedField.value)||trackFields[0])
const trackField=computed({get:()=>currentField.value?.key,set:key=>{selectedField.value=key}})
const trackChanges=computed(()=>trackRows.value.filter(t=>t.dirty).flatMap(t=>{
  const edit=metadataChanges(clearTracks.value?{}:t.saved_track_meta??{},t,trackFields)
  return Object.keys(edit.meta).length||edit.remove.length?[{id:t.id,...edit}]:[]
}))
async function loadTracks(){
  if(trackLoaded.value||trackLoading.value)return
  trackLoading.value=true;trackError.value=''
  try{
    const rows=await load()
    if(isAlive()){trackRows.value=rows.map(t=>{
      const sources={...t.saved_track_meta?.sources},meta={...t.saved_track_meta?.meta}
      return {...t,meta,sources,dirty:false,removedFields:new Set()}
    });trackLoaded.value=true}
  }catch(e){if(isAlive())trackError.value=e.message}finally{if(isAlive())trackLoading.value=false}
}
const multiDisc=computed(()=>trackRows.value.some(t=>Number(t.disc)>1))
return {trackRows,trackLoading,trackLoaded,trackError,trackField,currentField,trackChanges,loadTracks,multiDisc}
}
