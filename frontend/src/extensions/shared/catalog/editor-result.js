import {albumFields,trackFields} from '../../../features/metadata/metadata-fields.js'
import {validTrackValue} from '../../../features/metadata/track-value.js'
import {validAlbumValue} from '../../../features/metadata/accepted-edits.js'
import {EditOperation} from '../../../features/metadata/metadata-editor.js'
import {FieldStatus} from './contracts.js'
import {defaultGenres} from './genre.js'

const sessions=new WeakMap()
export function catalogSession(session){
  if(!session)return {candidates:{},links:{},expected:{}}
  if(!sessions.has(session))sessions.set(session,{candidates:{},links:{},expected:{}})
  return sessions.get(session)
}
export function committedAssociation(session,links,identifiers){
  const state=catalogSession(session)
  for(const id of Object.keys(links)){delete state.candidates[id];delete state.links[id];delete state.expected[id]}
  state.lastAssociation=Object.keys(links).at(-1)
  return {committedLinks:links,...(identifiers!==undefined?{committedIdentifiers:identifiers}:{})}
}
// Stage only accepted edits; the editor receives an opaque transaction callback.
export function stagedEditorResult(result,session,save,snapshot={}){
  const state=catalogSession(session)
  return {...result,stage(){
    const links=result.links||{}
    if(!Object.keys(links).length)return
    Object.assign(state.links,links)
    for(const id of Object.keys(links)){
      if(Object.hasOwn(snapshot,id))state.expected[id]=snapshot[id]
      else delete state.expected[id]
    }
    return (payload,signal,saveStandard)=>Object.keys(state.links).length?save({...payload,links:{...state.links},expected_identifiers:{...state.expected}},signal):saveStandard(payload,signal)
  }}
}
export const clearableTrackField=key=>key!=='copyright'&&key!=='release_date'&&key!=='credits'
export const availableTrack=row=>row?.matched&&row.fieldResult?.status===FieldStatus.AVAILABLE
export const missingTrack=row=>row?.matched&&row.fieldResult?.status===FieldStatus.MISSING
const set=(scope,field,value,source,trackId)=>({operation:EditOperation.SET,scope,field,value,source,...(trackId!==undefined?{trackId}:{})})
const clear=(field,trackId)=>({operation:EditOperation.CLEAR,scope:'track',field,trackId})
const remember=(links,provider,ref)=>{if(provider&&ref)links[provider]=ref}
export function singleEditorResult(field,provider,ref,value,selected=[],missing=[],source=provider){
  const descriptor=trackFields.find(f=>f.action===field)
  const edits=descriptor?[...selected.map(row=>set('track',descriptor.key,row[descriptor.key],source,row.id)),...(clearableTrackField(descriptor.key)?missing.map(id=>clear(descriptor.key,id)):[])]:[set('album',field,value,source)]
  const links={};remember(links,provider,ref)
  return {edits,links}
}
export function defaultEditorValue(scope,field,raw){
  const valid=scope==='album'?validAlbumValue:validTrackValue
  if(!valid(field,raw))return
  if(field!=='genre')return raw
  const genres=defaultGenres(raw)
  if(genres.length)return genres
}
export function batchEditorResult(scope,data,session){
  const edits=[],links={},issues={}
  const state=catalogSession(session),results=data.results||{},failures=data.missing||{}
  for(const f of scope==='album'?albumFields:trackFields){
    const result=results[f.action],fallback=failures[f.action]||'暂无此信息'
    if(scope==='album'){
      const value=defaultEditorValue(scope,f.key,result?.meta?.[f.key])
      if(value!==undefined){
        const provider=result.source
        edits.push(set(scope,f.key,value,data.providerSources?.[provider]||provider))
        remember(links,provider,result.productRef);delete state.candidates[provider]
      }else issues[f.key]={message:fallback}
      continue
    }
    const rows={};issues[f.key]={message:result?'未匹配':fallback,tracks:rows}
    for(const row of result?.trackCredits||[]){
      const value=defaultEditorValue(scope,f.key,row[f.key])
      if(availableTrack(row)&&value!==undefined){
        const provider=row.source||result.source
        edits.push(set(scope,f.key,value,data.providerSources?.[provider]||provider,row.id))
        remember(links,provider,provider===result.source?(row.productRef??result.productRef):row.productRef);delete state.candidates[provider]
      }else{
        if(missingTrack(row)&&clearableTrackField(f.key))edits.push(clear(f.key,row.id))
        rows[row.id]=row.fieldResult?.message||(row.matched?'暂无此信息':'未匹配')
      }
    }
  }
  return {edits,links,issues}
}
