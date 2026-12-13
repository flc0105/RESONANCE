import {isSupplemental} from '../shared/catalog/providers.js'
import {MetadataAction} from '../shared/catalog/contracts.js'
import {batchEditorResult,catalogSession,stagedEditorResult} from '../shared/catalog/editor-result.js'
import {Mount,SettingsAction} from '../extension-contracts.js'
import {albumFields,trackFields} from '../../features/metadata/metadata-fields.js'

export const BATCH_CONFIRM_MOUNT='metadata-manager.batch.confirm'
// Translate catalog-specific source roles into the editor's generic option contract.
export async function loadSources(_, {call}){
  const data=await call(SettingsAction.GET,{})
  return (data.providerDetails||[]).map(p=>({value:p.id,label:p.sourceLabel||p.label,selectable:!isSupplemental(p)}))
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
      if(!applied.some(c=>c.field===f.key))missing.push(`${f.label}：${issue?.message||'未提供此字段'}`)
    }else{
      if(!trackLoaded){missing.push(`${f.label}：${trackError||'曲目加载失败'}`);continue}
      const filled=new Set(applied.filter(c=>c.field===f.key).map(c=>c.trackId))
      for(const t of tracks)if(!filled.has(t.id))missing.push(`${f.label} · ${t.title}：${issue?.tracks?.[t.id]||issue?.message||'未提供此字段'}`)
    }
  }
  const notice=scope==='album'?`已填充 ${applied.length}/${albumFields.length} 项专辑信息，未保存`:`已填充 ${applied.length}/${tracks.length*trackFields.length} 项曲目信息，未保存`
  return {notice,details:missing}
}
