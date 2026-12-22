import {MetadataAction} from '../shared/catalog/contracts.js'
import {batchEditorResult,catalogSession,defaultEditorValue,stagedEditorResult} from '../shared/catalog/editor-result.js'
import {Mount,SettingsAction} from '../extension-contracts.js'
import {albumFields,trackFields} from '../../features/metadata/metadata-fields.js'

export const BATCH_CONFIRM_MOUNT='metadata-manager.batch.confirm'
async function loadFieldCandidates({albumId,scope,field,editorSession},call,sourceOf){
  const result=await call(MetadataAction.FIELD_CANDIDATES,{
    albumId,scope,field,...(editorSession?{pendingLinks:catalogSession(editorSession).links}:{})
  })
  if(result?.scope!==scope||result.field!==field)throw new Error('未收到有效响应')
  const candidates={}
  for(const [provider,raw] of Object.entries(result.candidates)){
    const source=sourceOf(provider)
    if(provider==='tag'){candidates[source]=raw;continue}
    if(scope==='album'){
      const value=defaultEditorValue(scope,field,raw)
      if(value!==undefined)candidates[source]=value
    }else{
      const rows={}
      for(const [id,item] of Object.entries(raw)){
        const value=defaultEditorValue(scope,field,item)
        if(value!==undefined)rows[id]=value
      }
      if(Object.keys(rows).length)candidates[source]=rows
    }
  }
  return {...result,candidates,failures:Object.fromEntries(Object.entries(result.failures||{}).map(([provider,message])=>[sourceOf(provider),message]))}
}
export async function loadSources(context={}, {call}){
  const data=await call(SettingsAction.GET,{})
  const providers=new Map(),sources=new Map()
  for(const p of data.providerDetails||[]){
    const value=p.source||p.id
    sources.set(p.id,value)
    const label=p.sourceLabel||(value===p.id?p.label:value)
    if(!providers.has(value)||value===p.id)providers.set(value,{value,label,sourceLabel:p.sourceLabel})
  }
  const sourceOf=id=>sources.get(id)||id
  const fieldCandidates=context.albumId&&context.field?await loadFieldCandidates(context,call,sourceOf):undefined
  return {providers:[...providers.values()],fieldProviders:data.fieldProviders||{},fieldCandidates}
}

export async function acquireBatch(context,{call,request}){
  const {albumId,scope,editorSession,name,source}=context
  const pendingLinks={...catalogSession(editorSession).links},committedLinks={}
  let committedIdentifiers
  const params={albumId,scope,...(editorSession?{pendingLinks}:{})}
  const committed=()=>Object.keys(committedLinks).length?{committedLinks,...(committedIdentifiers!==undefined?{committedIdentifiers}:{})}:undefined
  try{
    let data=await call(MetadataAction.BATCH,params)
    while(data.missingProviders?.length){
      const missing=data.missingProviders
      const result=await request(Mount.ALBUM_META_IDENTIFIERS,{albumId,field:'identifiers',name,source,editorSession,pendingLinks,initialProvider:missing[0],preflightMissing:missing})
      if(!result?.committedLinks)return committed()
      const links=result.committedLinks
      Object.assign(committedLinks,links)
      if(result.committedIdentifiers!==undefined)committedIdentifiers=result.committedIdentifiers
      for(const id of Object.keys(links))delete pendingLinks[id]
      if(!missing.some(id=>links[id]))return committed()
      data=await call(MetadataAction.BATCH,params)
      // A confirmed link should resolve the preflight. Do not loop on an unchanged result.
      if(data.missingProviders?.every(id=>missing.includes(id))&&data.missingProviders.length===missing.length)return committed()
    }
    const conflicts=data.isrcConflicts||[],labels=data.providerLabels||{}
    if(conflicts.length&&!await request(BATCH_CONFIRM_MOUNT,{conflicts:conflicts.map(t=>({...t,providerLabel:labels[t.provider]||t.provider}))}))return committed()
    const result=batchEditorResult(scope,data,editorSession)
    // A batch reusing a staged link must retain that link's original concurrency baseline.
    const snapshot={...data.identifiers},expected=catalogSession(editorSession).expected
    for(const id of Object.keys(pendingLinks)){
      if(Object.hasOwn(expected,id))snapshot[id]=expected[id]
      else delete snapshot[id]
    }
    return {...stagedEditorResult(result,editorSession,payload=>call(MetadataAction.SAVE,{albumId,...payload}),snapshot),feedback:state=>batchFeedback(scope,result.issues,state),...committed()}
  }catch(e){if(Object.keys(committedLinks).length)return {...committed(),error:e.message};throw e}
}

// Catalog results are explained here; the standard editor only renders feedback.
function batchFeedback(scope,issues,{applied,tracks,trackLoaded,trackError}){
  const missing=[]
  for(const f of scope==='album'?albumFields:trackFields){
    const issue=issues?.[f.key]
    if(scope==='album'){
      if(!applied.some(c=>c.field===f.key))missing.push(`${f.label}：${issue?.message||'暂无此信息'}`)
    }else{
      if(!trackLoaded){missing.push(`${f.label}：${trackError||'曲目加载失败'}`);continue}
      const filled=new Set(applied.filter(c=>c.field===f.key).map(c=>c.trackId))
      for(const t of tracks)if(!filled.has(t.id))missing.push(`${f.label} · ${t.title}：${issue?.tracks?.[t.id]||issue?.message||'暂无此信息'}`)
    }
  }
  const notice=scope==='album'?`已填充 ${applied.length}/${albumFields.length} 项专辑信息，未保存`:`已填充 ${applied.length}/${tracks.length*trackFields.length} 项曲目信息，未保存`
  return {notice,details:missing}
}
