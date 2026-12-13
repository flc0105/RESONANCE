import {ref,computed} from 'vue'
import {trackFields} from './metadata-fields.js'
import {adoptTag} from './track-draft.js'

// Track drafts live only as long as the album editor session. The caller owns
// transport cancellation and supplies the album-specific loader.
export function useTrackMetadataDraft({tab,clearTracks,load,isAlive}){
const trackRows=ref([]),trackLoading=ref(false),trackLoaded=ref(false),trackError=ref('')
const trackField=ref(trackFields[0].key)
const tagRecommendations=new Set(['composer','isrc'])
const viewedTagFields=new Set()
function rememberTagField(){
  if(tab.value==='tracks'&&trackLoaded.value&&tagRecommendations.has(trackField.value))viewedTagFields.add(trackField.value)
}
const currentField=computed(()=>trackFields.find(f=>f.key===trackField.value))
const trackChanges=computed(()=>trackRows.value.filter(t=>t.dirty).map(t=>({id:t.id,meta:{...t.meta},sources:{...t.sources}})))
async function loadTracks(){
  if(trackLoaded.value||trackLoading.value)return
  trackLoading.value=true;trackError.value=''
  try{
    const rows=await load()
    if(isAlive()){trackRows.value=rows.map(t=>{
      const sources={...t.saved_track_meta?.sources},meta={...t.saved_track_meta?.meta}
      return {...t,meta,sources,dirty:false,removedFields:new Set()}
    });trackLoaded.value=true;rememberTagField()}
  }catch(e){if(isAlive())trackError.value=e.message}finally{if(isAlive())trackLoading.value=false}
}
// Adopt recommendations viewed during this editing session on save; explicit edits and removals take precedence.
function adoptViewedTags(){
  if(clearTracks.value)return
  for(const key of viewedTagFields)
    for(const t of trackRows.value)if(!Object.hasOwn(t.meta,key)&&!t.removedFields.has(key))adoptTag(t,key)
}
const multiDisc=computed(()=>trackRows.value.some(t=>Number(t.disc)>1))
return {trackRows,trackLoading,trackLoaded,trackError,trackField,currentField,trackChanges,loadTracks,rememberTagField,adoptViewedTags,multiDisc}
}
