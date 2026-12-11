import {isSupplemental} from '../shared/catalog/providers.js'
import {MetadataAction} from '../shared/catalog/contracts.js'
import {batchEditorResult,catalogSession,stagedEditorResult} from '../shared/catalog/editor-result.js'
import {Mount,SettingsAction} from '../../extension-contracts.js'

export const BATCH_CONFIRM_MOUNT='metadata-manager.batch.confirm'
// Translate catalog-specific source roles into the editor's generic option contract.
export async function loadSources(_, {call}){
  const data=await call(SettingsAction.GET,{})
  return (data.providerDetails||[]).map(p=>({value:p.id,label:p.sourceLabel||p.label,selectable:!isSupplemental(p)}))
}

export async function acquireBatch(context,{call,request}){
  const {albumId,scope,sourceLabels:labels={},editorSession,name,source}=context
  const pendingLinks={...catalogSession(editorSession).links},committedLinks={}
  let expectedIdentifiers=context.expectedIdentifiers,committedIdentifiers
  const params={albumId,scope,...(editorSession?{pendingLinks}:{})}
  const committed=()=>Object.keys(committedLinks).length?{committedLinks,...(committedIdentifiers!==undefined?{committedIdentifiers}:{})}:undefined
  try{
    let data=await call(MetadataAction.BATCH,params)
    while(data.missingProviders?.length){
      const missing=data.missingProviders
      const result=await request(Mount.ALBUM_META_IDENTIFIERS,{albumId,field:'identifiers',name,source,editorSession,pendingLinks,expectedIdentifiers,initialProvider:missing[0],preflightMissing:missing})
      if(!result?.committedLinks)return committed()
      const links=result.committedLinks
      Object.assign(committedLinks,links)
      if(result.committedIdentifiers!==undefined)expectedIdentifiers=committedIdentifiers=result.committedIdentifiers
      for(const id of Object.keys(links))delete pendingLinks[id]
      if(!missing.some(id=>links[id]))return committed()
      data=await call(MetadataAction.BATCH,params)
      // A confirmed link should resolve the preflight. Do not loop on an unchanged result.
      if(data.missingProviders?.every(id=>missing.includes(id))&&data.missingProviders.length===missing.length)return committed()
    }
    const conflicts=data.isrcConflicts||[]
    if(conflicts.length&&!await request(BATCH_CONFIRM_MOUNT,{conflicts:conflicts.map(t=>({...t,providerLabel:labels[t.provider]||t.provider}))}))return committed()
    return {...stagedEditorResult(batchEditorResult(scope,data,editorSession),editorSession,payload=>call(MetadataAction.SAVE,{albumId,...payload})),...committed()}
  }catch(e){if(Object.keys(committedLinks).length)return {...committed(),error:e.message};throw e}
}
