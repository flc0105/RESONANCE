import {isSupplemental} from '../shared/catalog/providers.js'
import {defaultGenres} from '../shared/catalog/genre.js'

// Translate catalog-specific source roles into the editor's generic option contract.
export async function loadSources(_, {call}){
  const data=await call('settings.get',{})
  return (data.providerDetails||[]).map(p=>({value:p.id,label:p.sourceLabel||p.label,selectable:!isSupplemental(p)}))
}

export async function acquireBatch(context,{call,request}){
  const {sourceLabels:labels={},...params}=context
  const data=await call('metadata.batch',params)
  if(data.missingProviders?.length)return data
  const conflicts=data.isrcConflicts||[]
  if(conflicts.length){
    if(!await request('metadata-manager.batch.confirm',{conflicts:conflicts.map(t=>({...t,providerLabel:labels[t.provider]||t.provider}))}))return
  }
  // Normalize online genre candidates before returning editable values.
  const results={...data.results}
  if(results.genre){const r=results.genre;results.genre={...r,meta:{...r.meta,genre:defaultGenres(Array.isArray(r.meta?.genre)?r.meta.genre:[])}}}
  if(results.track_genre){const r=results.track_genre;results.track_genre={...r,trackCredits:(r.trackCredits||[]).map(t=>({...t,genre:defaultGenres(Array.isArray(t.genre)?t.genre:[]) }))}}
  return {results,missing:data.missing}
}
