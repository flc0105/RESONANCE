<script setup>
import {ref,computed,onMounted,onBeforeUnmount,nextTick} from 'vue'
import {Search,Download,X} from 'lucide-vue-next'
import UiToast from '../../../shared/ui/UiToast.vue'
import UiCheckbox from '../../../shared/ui/UiCheckbox.vue'
import IsrcConfirmDialog from './IsrcConfirmDialog.vue'
import ProductFacts from './ProductFacts.vue'
import {useIsrcConfirmation} from './isrc-confirmation.js'
import {defaultGenres} from './genre.js'
import {hasTrackValue,formatTrackValue} from '../../../features/metadata/track-value.js'
import {albumFields,trackFields} from '../../../features/metadata/metadata-fields.js'
import {FieldStatus,MetadataAction} from './contracts.js'
import {catalogSession,committedAssociation,singleEditorResult,stagedEditorResult,availableTrack,missingTrack,clearableTrackField} from './editor-result.js'
const props=defineProps({context:{type:Object,required:true},request:{type:Function,required:true},selectYear:Boolean,headerActions:Object,footerActions:Object})
const emit=defineEmits(['close','year','busy','result'])
const field=props.context.field
const fieldLabels=Object.fromEntries([...albumFields.map(f=>[f.key,f.label]),...trackFields.map(f=>[f.action,f.label])])
const associationMode=field==='identifiers'
const fieldMode=associationMode||Object.hasOwn(fieldLabels,field)
const trackKey=trackFields.find(f=>f.action===field)?.key
// Only the ephemeral response cache is shared with the editing session; cancel never edits a field.
const session=catalogSession(props.context.editorSession)
const sessionCandidates=fieldMode&&!associationMode?session.candidates:{}
// Keep association selections local to this dialog, independently of field previews.
const associationCandidates=ref({})
const cancelledAssociations=new Set()
const associationChanges=computed(()=>Object.fromEntries(Object.entries(associationCandidates.value)
  .filter(([p,data])=>data.refreshed||data.productRef!==local.value?.links?.[p]||(pendingLinks&&Object.hasOwn(pendingLinks,p)))
  .map(([p,data])=>[p,data.productRef])))
const {editorSession,pendingLinks:preflightLinks,preflightMissing,...requestContext}=props.context
const pendingLinks=preflightLinks??session.links
const providerDetails=ref([])
const providerLabels=computed(()=>Object.fromEntries(providerDetails.value.map(p=>[p.id,p.id==='mora_lyrics'?p.label:(p.sourceLabel||p.label)])))
const providers=ref([]),provider=ref('')
const descriptor=computed(()=>providerDetails.value.find(p=>p.id===provider.value)||{})
const storedOnly=computed(()=>local.value?.storedOnlyProviders?.includes(provider.value)||false)
const storedDetails=computed(()=>local.value?.storedOnlyDetails?.[provider.value]||{})
const storedFields=computed(()=>albumFields.filter(f=>storedDetails.value.fields?.includes(f.key)).map(f=>f.label))
const local=ref(null),keyword=ref(''),url=ref(''),candidates=ref([]),metadata=ref(null),error=ref(''),busy=ref(false)
const copyStatus=ref('copy')
const selectedGenres=ref([]),selectedTracks=ref([]),selectedTrackGenres=ref({})
const top=ref(null),notice=ref(''),noticeError=ref(false),retryNotice=ref(null),retryCurrent=ref(null)
const tabStates=new Map(),loadedProviders=new Set(),pending=ref({}),globalBusy=ref(false),submittingProviders=ref([])
const expandedLongText=ref(new Set())
const longTextLimit=240
function longText(value){return Array.isArray(value)?value[0]||'':String(value||'')}
function collapsedLongText(value){const text=longText(value);return text.length>longTextLimit?Array.from(text).slice(0,longTextLimit).join('').trimEnd()+'…':text}
function toggleLongText(id){const next=new Set(expandedLongText.value);next.has(id)?next.delete(id):next.add(id);expandedLongText.value=next}
const anyBusy=computed(()=>globalBusy.value||Object.keys(pending.value).length>0)
const searchOptions=computed(()=>{
  const title=(local.value?.album||'').trim(),artist=(local.value?.artist||'').trim()
  return [{label:'专辑名',term:title},{label:'专辑艺人',term:artist},{label:'专辑艺人 + 专辑名',term:[artist,title].filter(Boolean).join(' ')}]
})
const lookupTimeoutSeconds=120
const controller=new AbortController();let noticeTimer=null,noticeVersion=0
const valid=()=>!controller.signal.aborted
// Capture the caller's request function: staged saves outlive this dialog.
const send=props.request
const call=(action,params={},signal=controller.signal)=>send(action,{...requestContext,...params},signal)
const providerName=computed(()=>descriptor.value.label||provider.value)
function nameOf(p){const d=providerDetails.value.find(d=>d.id===p);return d?.id==='mora_lyrics'?d.label:(d?.sourceLabel||d?.label||p)}
function dismissNotice(){noticeVersion++;clearTimeout(noticeTimer);notice.value='';retryNotice.value=null}
async function showNotice(message,isError=false,retry=null){
  if(retryNotice.value&&!retry)return
  dismissNotice();const version=noticeVersion;noticeError.value=isError;notice.value=message;retryNotice.value=retry
  await nextTick();if(version!==noticeVersion||!valid())return
  if(!retry){top.value?.closest('.ui-dialog-content')?.scrollTo({top:0});noticeTimer=setTimeout(()=>{if(version===noticeVersion)dismissNotice()},3000)}
}
// Each platform owns its request and draft. Only the visible tab updates the visible refs.
function patchTab(p,patch){
  if(provider.value===p){
    if(Object.hasOwn(patch,'metadata'))setMetadata(patch.metadata)
    if(Object.hasOwn(patch,'candidates'))candidates.value=patch.candidates
    if(Object.hasOwn(patch,'url'))url.value=patch.url
    if(Object.hasOwn(patch,'keyword'))keyword.value=patch.keyword
    if(Object.hasOwn(patch,'error'))error.value=patch.error
    if(Object.hasOwn(patch,'retry'))retryCurrent.value=patch.retry
  }else tabStates.set(p,{...tabStates.get(p),...patch})
}
// Lookups can be cancelled by closing the dialog; only a submitted association blocks closing.
const committing=computed(()=>associationMode&&globalBusy.value&&!!local.value)
function updateBusy(){busy.value=globalBusy.value||Object.hasOwn(pending.value,provider.value);emit('busy',committing.value)}
async function request(action,params,retry=null){
  const p=params.provider, lookup=action===MetadataAction.SEARCH||action===MetadataAction.FETCH
  if(!valid()||globalBusy.value||(lookup?Object.hasOwn(pending.value,p):anyBusy.value))return null
  if(lookup){pending.value={...pending.value,[p]:true};patchTab(p,{error:'',retry:null})}
  else {globalBusy.value=true;submittingProviders.value=action===MetadataAction.ASSOCIATE?Object.keys(params.links):[];error.value=''}
  updateBusy();dismissNotice()
  let timer,abort,child
  try{
    if(!lookup){
      const data=await call(action,params)
      if(!data||typeof data!=='object')throw new Error('未收到有效响应')
      return data
    }
    child=new AbortController()
    const deadline=new Promise((_,reject)=>{
      abort=()=>{child.abort();reject(new Error('请求已取消'))}
      controller.signal.addEventListener('abort',abort,{once:true})
      timer=setTimeout(()=>{reject(new Error(`请求超时（${lookupTimeoutSeconds} 秒）`));child.abort()},lookupTimeoutSeconds*1000)
    })
    const data=await Promise.race([call(action,params,child.signal),deadline])
    if(action===MetadataAction.SEARCH?!Array.isArray(data):!data||typeof data!=='object'||Array.isArray(data))throw new Error('未收到有效响应')
    return data
  }catch(e){
    if(valid()){
      if(lookup){patchTab(p,{error:e.message,retry});await showNotice(`${nameOf(p)}：${e.message}`,true,retry)}
      else {error.value=e.message;await showNotice(error.value,true)}
    }
    return null
  }finally{
    clearTimeout(timer);if(abort)controller.signal.removeEventListener('abort',abort)
    if(lookup){const next={...pending.value};delete next[p];pending.value=next}else {submittingProviders.value=[];globalBusy.value=false}
    if(valid())updateBusy()
  }
}
function retryLookup(p,action,params){return async()=>{
  if(!valid()||globalBusy.value||Object.hasOwn(pending.value,p))return
  if(provider.value!==p)await switchProvider(p)
  if(action===MetadataAction.SEARCH)await search(params.keyword)
  else await fetchMetadata(params.url,params.refresh===true)
}}
function genreOptions(data){return Array.isArray(data?.meta?.genre)?data.meta.genre:[]}
function trackValues(t){return t?.[trackKey]??[]}
// Album and track Genre share the same initial selection and checkbox semantics.
function chooseGenre(options,selected,value,checked){
  return options.filter(v=>v===value?checked:selected.includes(v))
}
const matchedGenreTracks=computed(()=>field==='track_genre'?(metadata.value?.trackCredits||[]).filter(t=>t.matched&&hasTrackValue(trackValues(t))):[])
const batchGenres=computed(()=>[...new Set(matchedGenreTracks.value.flatMap(trackValues))])
const multiDisc=computed(()=>(metadata.value?.trackCredits||[]).some(t=>Number(t.disc)>1))
function trackNumber(t){return multiDisc.value?`${t.disc||1}-${t.track||'—'}`:String(t.track||'—')}
function setMetadata(data){
  copyStatus.value='copy'
  metadata.value=data
  if(trackKey)selectedTracks.value=(data?.trackCredits||[]).filter(t=>t.matched&&hasTrackValue(trackValues(t))).map(t=>t.id)
  if(field==='genre')selectedGenres.value=defaultGenres(genreOptions(data))
  if(field==='track_genre')selectedTrackGenres.value=Object.fromEntries(matchedGenreTracks.value.map(t=>[t.id,defaultGenres(trackValues(t))]))
}
function toggleGenre(value,checked){
  selectedGenres.value=chooseGenre(genreOptions(metadata.value),selectedGenres.value,value,checked)
}
function trackGenreSelection(t){return selectedTrackGenres.value[t.id]||[]}
function toggleTrackGenre(t,value,checked){
  if(!t.matched)return
  selectedTrackGenres.value={...selectedTrackGenres.value,[t.id]:chooseGenre(trackValues(t),trackGenreSelection(t),value,checked)}
}
function batchGenreState(value){
  const eligible=matchedGenreTracks.value.filter(t=>trackValues(t).includes(value))
  const count=eligible.filter(t=>trackGenreSelection(t).includes(value)).length
  return {checked:eligible.length>0&&count===eligible.length,mixed:count>0&&count<eligible.length}
}
function toggleBatchGenre(value,checked){
  for(const t of matchedGenreTracks.value)if(trackValues(t).includes(value))toggleTrackGenre(t,value,checked)
}
async function useCached(value,ref){
  const data=fieldMode&&!associationMode?sessionCandidates[value]:null
  if(!data||(ref&&data.url!==ref&&data.requestedRef!==ref)||(pendingLinks&&Object.hasOwn(pendingLinks,value)&&!ref))return false
  url.value=data.url
  if(data.registrySignature!==local.value?.registrySignature){await fetchMetadata(data.url);return true}
  if(trackKey&&(data.trackField!==field||!Array.isArray(data.trackCredits))){await fetchMetadata(data.url);return true}
  if(fieldMode&&!associationMode&&data.requestedField!==field&&data.albumFieldResults?.[field]?.status===FieldStatus.UNAVAILABLE){await fetchMetadata(data.url);return true}
  setMetadata(data);return true
}
function savedLink(value){return pendingLinks&&Object.hasOwn(pendingLinks,value)?pendingLinks[value]:local.value?.links?.[value]|| (associationMode&&local.value?.identifiers?.[value]?Object.values(local.value.identifiers[value]).join(' / '):'')}
function linkedProduct(value){if(pendingLinks&&Object.hasOwn(pendingLinks,value))return pendingLinks[value]||'';return savedLink(value)||local.value?.native?.[providerDetails.value.find(p=>p.id===value)?.nativeLink]||''}
async function initial(){
  const data=await request(MetadataAction.CONTEXT,{})
  if(!valid()||!data)return
  local.value=data;keyword.value=associationMode?searchOptions.value[0].term:`${data.artist} ${data.album}`
  providerDetails.value=data.providerDetails||[]
  providers.value=[...new Set([...(data.providers||[]),...(associationMode?data.storedOnlyProviders||[]:[])])]
  if(fieldMode&&!associationMode){
    const supported=new Set(providerDetails.value.filter(p=>p.supportsField).map(p=>p.id))
    providers.value=providers.value.filter(id=>supported.has(id))
  }
  if(associationMode)for(const id of data.storedOnlyProviders||[])if(!providerDetails.value.some(p=>p.id===id))providerDetails.value.push({id,label:id})
  const source=String(props.context.source||'').toLowerCase()
  const native=providerDetails.value.find(p=>p.enabled&&p.nativeSources?.includes(source))?.id
  provider.value=associationMode
    ?providers.value.includes(props.context.initialProvider||session.lastAssociation)?(props.context.initialProvider||session.lastAssociation)
      :providers.value.includes(native)&&savedLink(native)?native
      :providers.value.find(p=>savedLink(p))||providers.value[0]||''
    :fieldMode?providers.value.includes(data.preferredProvider)?data.preferredProvider:''
    :providers.value.includes(native)?native:providers.value.find(p=>savedLink(p))||(!source?providerDetails.value.find(p=>p.enabled&&p.defaultForUnspecified)?.id:undefined)||providers.value[0]||''
  await loadProvider()
  if(associationMode&&preflightMissing?.length&&valid()&&!retryNotice.value){
    const eligible=[...new Set(preflightMissing)].filter(p=>providers.value.includes(p))
    if(eligible.length)await showNotice('按当前来源规范，先关联以下任一平台商品：'+eligible.map(p=>providerLabels.value[p]||p).join('、')+'。其他平台可在来源获取规范中设置。')
  }
}
async function loadProvider(){
  const current=provider.value
  if(!current)return
  loadedProviders.add(current)
  if(descriptor.value.localSource){const data=await request(MetadataAction.FETCH,{provider:current});if(valid()&&data)patchTab(current,{metadata:data});return}
  if(storedOnly.value){url.value=savedLink(current);return}
  if(associationMode&&cancelledAssociations.has(current)){url.value='';return}
  const selected=associationMode&&associationCandidates.value[current]
  if(selected){url.value=selected.url;setMetadata(selected);return}
  const ref=linkedProduct(current);url.value=ref
  if(!associationMode&&await useCached(current,ref))return
  if(ref&&provider.value===current){
    const searchError=associationMode?error.value:'',searchRetry=retryCurrent.value
    await fetchMetadata(ref)
    if(valid()&&searchError)patchTab(current,{error:searchError,retry:searchRetry})
  }
}
async function switchProvider(value){
  if(globalBusy.value||!valid()||!providers.value.includes(value)||provider.value===value)return
  if(provider.value)tabStates.set(provider.value,{metadata:metadata.value,url:url.value,keyword:keyword.value,candidates:candidates.value,error:error.value,retry:retryCurrent.value})
  provider.value=value;const saved=tabStates.get(value)
  setMetadata(saved?.metadata||null);keyword.value=saved?.keyword??(associationMode?searchOptions.value[0].term:keyword.value);url.value=saved?.url??linkedProduct(value);candidates.value=saved?.candidates||[];error.value=saved?.error||'';retryCurrent.value=saved?.retry||null;dismissNotice();updateBusy()
  if((!saved||(associationMode&&!loadedProviders.has(value)))&&!Object.hasOwn(pending.value,value))await loadProvider()
}
async function search(value=keyword.value){
  return searchProvider(provider.value,typeof value==='string'?value:keyword.value)
}
async function searchProvider(p,term){
  if(!valid()||globalBusy.value||Object.hasOwn(pending.value,p)||!local.value||!p||local.value.storedOnlyProviders?.includes(p)||!term.trim())return
  patchTab(p,{keyword:term,candidates:[]});if(!associationMode)setMetadata(null)
  const params={provider:p,keyword:term}
  const data=await request(MetadataAction.SEARCH,params,retryLookup(p,MetadataAction.SEARCH,params))
  if(!valid())return
  if(data){
    const message=data.length?'':'没有找到商品，请更换关键词或输入商品链接'
    patchTab(p,{candidates:data,error:message})
    if(provider.value===p)await showNotice(data.length?`找到 ${data.length} 个商品`:message,!data.length)
  }
  // A tab first opened during a batch search still needs its saved product preview.
  if(associationMode&&provider.value===p&&!loadedProviders.has(p)&&!Object.hasOwn(pending.value,p))await loadProvider()
}
async function searchAll(){
  if(!associationMode||anyBusy.value||!local.value||!keyword.value.trim())return
  const term=keyword.value
  await Promise.all(providers.value.filter(p=>!local.value.storedOnlyProviders?.includes(p)).map(p=>searchProvider(p,term)))
}
async function fetchMetadata(value,refresh=false){
  const p=provider.value
  if(busy.value||storedOnly.value||!local.value||!p||!value.trim())return
  if(!associationMode)setMetadata(null);url.value=value
  const params={provider:p,url:value,...(refresh?{refresh:true}:{})}
  const data=await request(MetadataAction.FETCH,params,retryLookup(p,MetadataAction.FETCH,params))
  if(valid()&&data){
    // A completed preview supersedes the existing search hint for this product.
    // Do not add a new hint to an unmarked candidate: search uniqueness is separate.
    const results=provider.value===p?candidates.value:tabStates.get(p)?.candidates||[]
    const revised=results.map(c=>{
      if(!c.match||(c.url!==value&&c.url!==data.url)||c.match===data.match)return c
      const {match,...rest}=c
      return data.match?{...rest,match:data.match}:rest
    })
    patchTab(p,{metadata:data,candidates:revised})
    if(associationMode){
      // A refreshed product invalidates field previews from the same editing session.
      if(refresh)delete session.candidates[p]
      // Explicit online refresh is a confirmable selection even when the product ID is unchanged.
      const previous=associationCandidates.value[p]
      const refreshed=(refresh&&data.cacheOrigin==='online')||(previous?.productRef===data.productRef&&previous?.refreshed===true)
      cancelledAssociations.delete(p);associationCandidates.value={...associationCandidates.value,[p]:{...data,refreshed}}
    }
    else if(fieldMode)sessionCandidates[p]={...data,requestedRef:value}
    if(provider.value===p)await showNotice(refresh&&data.cacheOrigin==='online'?`已刷新 ${nameOf(p)} 元数据`:`${data.cacheOrigin==='cache'?'已读取缓存的':data.cacheOrigin==='history'?'已读取历史':'已获取'} ${nameOf(p)} 元数据`)
  }
}
async function copyMetadata(){
  const data=metadata.value
  if(!data?.raw)return
  try{
    let copied=false
    if(globalThis.navigator?.clipboard?.writeText){
      try{await navigator.clipboard.writeText(data.raw);copied=true}catch{}
    }
    if(!copied){
      if(!valid()||metadata.value!==data)return
      const active=document.activeElement, input=document.createElement('textarea')
      input.value=data.raw;input.readOnly=true;input.style.cssText='position:fixed;left:-9999px;top:0;opacity:0'
      // Keep the selectable text inside the modal rather than the inert document body.
      ;(top.value||document.body).appendChild(input)
      try{input.select();input.setSelectionRange(0,input.value.length);if(!document.execCommand('copy'))throw new Error('Copy failed')}
      finally{input.remove();active?.focus?.({preventScroll:true})}
    }
    if(valid()&&metadata.value===data)copyStatus.value='copied'
  }catch{if(valid()&&metadata.value===data)copyStatus.value='copy failed'}
}
function downloadMetadata(){
  if(!metadata.value?.raw)return
  const objectUrl=URL.createObjectURL(new Blob([metadata.value.raw],{type:metadata.value.format==='json'?'application/json':'application/octet-stream'}))
  const link=document.createElement('a');link.href=objectUrl;link.download=metadata.value.filename;
  (top.value||document.body).appendChild(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(objectUrl),1000)
}
const candidateYear=computed(()=>{const value=String(metadata.value?.date||'');return /^\d{4}/.test(value)&&value.slice(0,4)!=='0000'?value.slice(0,4):''})
// Check the actual selection, including every changed platform in a multi-provider association.
const {conflicts:isrcConflicts,run:confirmIsrc,settle:finishIsrcConfirmation}=useIsrcConfirmation()
function confirmProducts(entries,apply){
  const conflicts=entries.flatMap(([p,data])=>(data?.isrcConflicts||[]).map(t=>({...t,provider:p,providerLabel:nameOf(p)})))
  return confirmIsrc(conflicts,()=>{if(valid())return apply()})
}
function acceptYear(){if(props.selectYear&&canAccept.value){const year=candidateYear.value;return confirmProducts([[provider.value,metadata.value]],()=>emit('year',year))}}
const selectedCredits=computed(()=>trackKey?(metadata.value?.trackCredits||[]).filter(t=>availableTrack(t)&&selectedTracks.value.includes(t.id)).map(t=>field==='track_genre'?{...t,genre:[...trackGenreSelection(t)]}:t).filter(t=>hasTrackValue(trackValues(t))):[])
// Credits, Genre and ISRC support explicit empty overlays when a matched field is missing.
const missingTrackIds=computed(()=>trackKey?(metadata.value?.trackCredits||[]).filter(missingTrack).map(t=>t.id):[])
function trackStatus(t){const state=t.fieldResult;return state?.status===FieldStatus.UNAVAILABLE?(state.message||'获取失败'):state?.status===FieldStatus.UNSUPPORTED?'该来源不支持此字段':(descriptor.value.localSource?'原始标签暂无此信息':'该商品暂无此信息')}
const fieldStatus=computed(()=>trackKey?metadata.value?.fieldResult||null:metadata.value?.albumFieldResults?.[field]||null)
const candidateField=computed(()=>associationMode?Object.keys(associationChanges.value).length>0:trackKey?(metadata.value?.trackFieldSupported===false?0:selectedCredits.value.length+(clearableTrackField(trackKey)?missingTrackIds.value.length:0)):field==='genre'?(selectedGenres.value.length?selectedGenres.value:''):fieldMode?metadata.value?.meta?.[field]||'':'')
// The footer and action handlers use the same eligibility state, across all tabs.
const canAccept=computed(()=>valid()&&!anyBusy.value&&!isrcConflicts.value.length&&!!(props.selectYear?candidateYear.value:candidateField.value))
const canUnlink=computed(()=>valid()&&associationMode&&!anyBusy.value&&!isrcConflicts.value.length&&!!savedLink(provider.value))
const actionStatus=computed(()=>{
  if(globalBusy.value)return local.value?'正在提交关联…':'正在加载…'
  if(anyBusy.value)return '正在获取元数据…'
  if(error.value)return error.value
  if(associationMode){
    const count=Object.keys(associationChanges.value).length
    if(count)return `${count} 个平台关联待保存`
    if(metadata.value&&savedLink(provider.value))return '商品已关联，无需再次保存。刷新元数据会直接更新缓存。'
    if(storedOnly.value)return '已有关联，可解除关联。'
    return '请选择需要关联的商品。'
  }
  if(props.selectYear)return candidateYear.value?'':metadata.value?'该商品暂无可用年份':'请选择商品。'
  if(!fieldMode||canAccept.value)return ''
  if(local.value&&!providers.value.length)return '暂无支持此字段的来源'
  if(fieldStatus.value?.status===FieldStatus.UNSUPPORTED)return '该来源不支持此字段'
  if(fieldStatus.value?.status===FieldStatus.UNAVAILABLE)return fieldStatus.value.message||'获取失败'
  if(!metadata.value)return '请选择商品。'
  return trackKey||field==='genre'?'暂无可采用的值，或尚未选择。':'该商品暂无此信息'
})
async function commitAssociation(links){
  const snapshot=local.value?.identifiers
  const data=await request(MetadataAction.ASSOCIATE,{links,...(snapshot!==undefined?{expectedIdentifiers:snapshot}:{})})
  if(!valid())return
  if(data?.association===true&&data.links&&typeof data.links==='object'&&Object.keys(links).every(p=>Object.hasOwn(data.links,p))){
    emit('result',{...committedAssociation(editorSession,data.links,data.identifiers),notice:Object.values(links).every(v=>v===null)?'已解除关联':'关联已保存'})
  }else if(!error.value){
    error.value='关联保存失败：未收到有效确认';await showNotice(error.value,true)
  }
}
// Discard this dialog's selection without unlinking the saved product or changing other tabs.
function cancelAssociationSelection(){
  if(!associationMode||busy.value||!valid()||!metadata.value)return
  const current=provider.value,next={...associationCandidates.value}
  delete next[current];associationCandidates.value=next
  cancelledAssociations.add(current)
  setMetadata(null);url.value='';error.value='';retryCurrent.value=null;dismissNotice()
}
function unlink(){if(canUnlink.value)return commitAssociation({[provider.value]:null})}
function acceptField(){
  if(!canAccept.value)return
  if(associationMode){
    const links={...associationChanges.value}
    return confirmProducts(Object.keys(links).map(p=>[p,associationCandidates.value[p]]),()=>commitAssociation(links))
  }
  const result=singleEditorResult(field,provider.value,metadata.value.url,candidateField.value,selectedCredits.value,missingTrackIds.value)
  return confirmProducts([[provider.value,metadata.value]],()=>emit('result',stagedEditorResult(result,editorSession,(payload,signal)=>send(MetadataAction.SAVE,{albumId:requestContext.albumId,...payload},signal),local.value?.identifiers)))
}
onMounted(initial);onBeforeUnmount(()=>{finishIsrcConfirmation(false);dismissNotice();controller.abort()})
</script>
<template>
  <div ref="top" class="organizer">
    <Teleport v-if="associationMode&&headerActions" :to="headerActions"><button type="button" class="icon-btn" title="一键搜索" aria-label="一键搜索" :disabled="anyBusy||!local?.providers?.length||!keyword.trim()" @click="searchAll"><Search class="ic" aria-hidden="true"/></button></Teleport>
    <div v-if="local" class="org-status"><strong>{{local.artist}} — {{local.album}}</strong><small v-if="providers.length===1" class="muted">{{providerLabels[provider]||provider}}</small></div>
    <div v-if="providers.length>1||(!provider&&providers.length)" class="org-inline org-provider-tabs"><button v-for="p in providers" :key="p" type="button" class="btn" :class="{primary:provider===p}" :aria-pressed="provider===p" :disabled="globalBusy" @click="switchProvider(p)">{{providerLabels[p]||p}}<small v-if="submittingProviders.includes(p)" class="muted"> · 保存中…</small><small v-else-if="Object.hasOwn(pending,p)" class="muted"> · 获取中…</small><small v-else-if="associationMode&&Object.hasOwn(associationChanges,p)" class="muted"> · 待保存</small><small v-else-if="associationMode&&(local?.links?.[p]||local?.identifiers?.[p])" class="muted"> · 已关联</small></button></div>
    <div v-if="storedOnly" class="org-card">
      <strong v-if="storedDetails.title||storedDetails.artist">{{[storedDetails.artist,storedDetails.title].filter(Boolean).join(' — ')}}</strong>
      <strong v-else>{{providerName}}<small class="muted"> · 商品资料不可用</small></strong>
      <small class="muted">商品标识：{{savedLink(provider)}}</small>
      <small class="muted">已采用的专辑字段：{{storedFields.join('、')||'无'}}</small>
    </div>
    <div v-if="metadata" class="org-card">
      <ProductFacts v-if="!descriptor.localSource" :item="metadata" :descriptor="descriptor" detail>
        <template #actions><div class="org-product-actions"><button v-if="metadata.raw" type="button" class="icon-btn" :title="`下载原始元数据 (${metadata.format.toUpperCase()})`" :aria-label="`下载原始元数据 (${metadata.format.toUpperCase()})`" @click="downloadMetadata"><Download class="ic"/></button><button v-if="associationMode" type="button" class="icon-btn" title="取消选择" aria-label="取消选择" :disabled="busy" @click="cancelAssociationSelection"><X class="ic"/></button></div></template>
      </ProductFacts>
      <small v-if="metadata.cacheOrigin&&metadata.cacheOrigin!=='online'" class="muted">{{metadata.cacheOrigin==='history'?'下载任务历史元数据':'已缓存元数据'}}</small>
      <template v-if="fieldMode&&!associationMode&&fieldStatus?.status!==FieldStatus.UNSUPPORTED">
        <div v-if="trackKey" class="org-meta-preview">
          <div class="org-track-preview-head org-track-preview-row">
            <small class="muted">{{fieldLabels[field]}} · {{selectedCredits.length}} / {{metadata.trackCredits?.length||0}} 首</small>
            <div v-if="field==='track_genre'&&batchGenres.length" class="org-genre-options org-track-genre-options" role="group" aria-label="批量选择 Genre">
              <UiCheckbox v-for="value in batchGenres" :key="value" :model-value="batchGenreState(value).checked" :indeterminate="batchGenreState(value).mixed" :disabled="busy" @update:model-value="checked=>toggleBatchGenre(value,checked)">{{value}}</UiCheckbox>
            </div>
            <small v-else class="muted org-track-preview-value">{{fieldLabels[field]}}</small>
          </div>
          <div v-for="t in metadata.trackCredits||[]" :key="t.id" class="org-track-preview-row" :class="{'org-track-preview-multi':multiDisc}">
            <UiCheckbox class="org-track-preview-title" :model-value="selectedTracks.includes(t.id)" :disabled="busy||!t.matched||!hasTrackValue(trackValues(t))" @update:model-value="v=>{selectedTracks=v?[...selectedTracks,t.id]:selectedTracks.filter(id=>id!==t.id)}"><span class="org-track-preview-number muted">{{trackNumber(t)}}</span><span class="org-track-preview-name" :title="t.title">{{t.title}}</span></UiCheckbox>
            <div v-if="field==='track_genre'&&t.matched&&hasTrackValue(trackValues(t))" class="org-genre-options org-track-genre-options">
              <UiCheckbox v-for="value in trackValues(t)" :key="value" :model-value="trackGenreSelection(t).includes(value)" :disabled="busy" @update:model-value="checked=>toggleTrackGenre(t,value,checked)">{{value}}</UiCheckbox>
            </div>
            <div v-else-if="field==='lyrics'&&hasTrackValue(trackValues(t))" class="org-track-preview-value org-long-text-preview" :class="{'expanded':expandedLongText.has(t.id)}"><span>{{expandedLongText.has(t.id)?longText(trackValues(t)):collapsedLongText(trackValues(t))}}</span><button v-if="longText(trackValues(t)).length>longTextLimit" type="button" class="org-long-text-toggle" :aria-expanded="expandedLongText.has(t.id)" @click="toggleLongText(t.id)">{{expandedLongText.has(t.id)?'收起':'显示更多'}}</button></div>
            <span v-else class="org-track-preview-value" :class="{'error-text':t.fieldResult?.status===FieldStatus.UNAVAILABLE,muted:t.fieldResult?.status!==FieldStatus.UNAVAILABLE&&(!t.matched||!hasTrackValue(trackValues(t)))}">{{formatTrackValue(trackValues(t))||trackStatus(t)}}</span>
          </div>
        </div>
        <div v-else-if="field==='genre'&&genreOptions(metadata).length" class="org-meta-preview"><small class="muted">{{fieldLabels[field]}}</small><div class="org-genre-options"><UiCheckbox v-for="value in genreOptions(metadata)" :key="value" :model-value="selectedGenres.includes(value)" :disabled="busy" @update:model-value="checked=>toggleGenre(value,checked)">{{value}}</UiCheckbox></div></div>
        <div v-else-if="candidateField" class="org-meta-preview"><small class="muted">{{fieldLabels[field]}}</small><p>{{candidateField}}</p></div><p v-else :class="fieldStatus?.status===FieldStatus.UNAVAILABLE?'error-text':'muted'">{{fieldStatus?.status===FieldStatus.UNAVAILABLE?(fieldStatus.message||'获取失败'):descriptor.localSource?'原始标签暂无此信息':'该商品暂无此信息'}}</p>
      </template><button v-if="!descriptor.localSource&&(fieldMode||descriptor.alwaysRefresh)" type="button" class="btn" :disabled="busy" @click="fetchMetadata(metadata.url,true)">刷新在线元数据</button>
      <details v-if="!descriptor.localSource">
        <summary>曲目列表</summary>
        <ol v-if="metadata.productTracks" class="org-product-tracks">
          <li v-for="(t,i) in metadata.productTracks" :key="i">
            <div class="org-product-track-row">
              <span class="org-product-track-title">{{t.title||'—'}}</span>
              <small class="muted org-product-track-isrc">ISRC：{{t.isrc||'—'}}</small>
            </div>
          </li>
        </ol>
        <ol v-else><li v-for="(title,i) in metadata.trackTitles" :key="i">{{title||'—'}}</li></ol>
      </details>
      <div v-if="!descriptor.localSource" class="org-raw-section"><details><summary>原始元数据</summary><pre class="org-raw">{{metadata.raw}}</pre></details><button v-if="metadata.raw" type="button" class="org-raw-copy" title="复制完整原始元数据" @click="copyMetadata"><span aria-live="polite">{{copyStatus}}</span></button></div>
    </div>
    <div v-if="!storedOnly&&!descriptor.localSource" class="org-keyword-field">
      <div v-if="associationMode&&local" class="org-search-caption">
        <label for="association-search-keyword">搜索关键词</label>
        <span class="org-search-shortcuts">
          <button v-for="(option,i) in searchOptions" :key="i" type="button" class="org-search-shortcut" :disabled="busy||!option.term" @click="keyword=option.term">{{option.label}}</button>
        </span>
      </div>
      <div class="org-search"><input :id="associationMode?'association-search-keyword':undefined" class="field" v-model="keyword" :disabled="busy" placeholder="艺人、专辑名称" @keydown.enter.prevent="search"/><button class="btn" :disabled="busy||storedOnly||!local||!provider||!keyword.trim()" @click="search"><Search class="ic"/>搜索</button></div>
    </div>
    <label v-if="!storedOnly&&!descriptor.localSource">{{descriptor.inputLabel||'专辑链接或 ID'}}<div class="org-search"><input v-model="url" class="field" :disabled="busy" :placeholder="descriptor.placeholder||''"/><button class="btn" :disabled="busy||!local||!provider||!url.trim()" @click="fetchMetadata(url)">获取</button></div></label>
    <p v-if="busy" class="muted" role="status">{{globalBusy&&local?'正在提交关联…':'正在查询…'}}</p><p v-if="error" class="error-text" role="alert">{{error}} <button v-if="retryCurrent" type="button" class="btn" :disabled="busy" @click="retryCurrent()">重试</button></p>
    <div v-for="c in candidates" :key="c.url" class="org-card"><ProductFacts :item="c" :descriptor="descriptor"/><div class="org-inline"><button class="btn" :disabled="busy" @click="fetchMetadata(c.url)">查看元数据</button><a v-if="/^https?:\/\//i.test(c.url)" :href="c.url" target="_blank" rel="noopener noreferrer">商品页</a></div></div>
    <Teleport v-if="footerActions" :to="footerActions">
      <div v-if="notice" class="org-toast"><UiToast :message="notice" :error="noticeError" :retry="!!retryNotice" @retry="retryNotice?.()" @dismiss="dismissNotice"/></div>
      <div class="org-actions-in-footer"><small v-if="actionStatus" class="org-action-status" :class="error&&!anyBusy?'error-text':'muted'" role="status">{{actionStatus}}</small><button v-if="associationMode&&savedLink(provider)" type="button" class="btn" :disabled="!canUnlink" @click="unlink">解除关联</button><button type="button" class="btn" :disabled="committing" @click="emit('close')">{{associationMode&&!candidateField?'关闭':selectYear||fieldMode?'取消':'关闭'}}</button><button v-if="selectYear" type="button" class="btn primary" :disabled="!canAccept" @click="acceptYear">使用 {{candidateYear||'年份'}}</button><button v-if="fieldMode" type="button" class="btn primary" :disabled="!canAccept" @click="acceptField">{{associationMode?(committing?'保存中…':'保存关联'):'使用'+(field==='release_date'?'发行日期':fieldLabels[field])}}</button></div>
    </Teleport>
    <IsrcConfirmDialog :conflicts="isrcConflicts" @decision="finishIsrcConfirmation"/>
  </div>
</template>
<style scoped src="./organizer.css"></style>
<style scoped>
:global(.organizer-dialog .ui-dialog-footer){position:relative}
.org-toast{position:absolute;bottom:calc(100% + 4px);right:0;max-width:100%;z-index:1}
.org-toast :deep(.ui-toast){position:static;min-width:0;max-width:min(420px,100%)}
.org-toast :deep(.toast-copy strong){max-height:calc(var(--dialog-height) * .2);overflow:auto}
.org-action-status{flex:1 1 100%;min-width:0;max-height:min(4.2em,var(--dialog-height) * .15);overflow:auto;overflow-wrap:anywhere;line-height:1.4}
.org-actions-in-footer{display:contents}.org-actions-in-footer>.btn{height:38px;min-height:38px;max-width:100%;white-space:nowrap}
.org-raw-section{position:relative;min-width:0}.org-raw-section summary{padding-right:78px}.org-raw-copy{position:absolute;top:0;right:0;padding:0 2px;border:0;background:transparent;color:var(--muted);font-size:11px;line-height:1.5;cursor:pointer}.org-raw-copy:hover,.org-raw-copy:focus-visible{color:var(--accent);text-decoration:underline}
.org-provider-tabs{flex-wrap:nowrap;overflow-x:auto;max-width:100%;padding-bottom:2px}.org-provider-tabs .btn{flex:none;white-space:nowrap}

.org-keyword-field{display:grid;gap:7px;min-width:0}
.org-search-caption{display:flex;align-items:center;gap:6px 10px;flex-wrap:wrap;font-size:13px}
.org-search-shortcuts{display:inline-flex;align-items:center;gap:4px;flex-wrap:wrap;min-width:0}
.org-search-shortcut{appearance:none;background:var(--surface2);border:1px solid var(--line);border-radius:6px;padding:3px 8px;font:inherit;font-size:12px;line-height:1.4;color:var(--muted);cursor:pointer;white-space:nowrap}
.org-search-shortcut:not(:disabled):hover{color:var(--accent);border-color:var(--accent)}
.org-search-shortcut:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.org-search-shortcut:disabled{opacity:.5;cursor:default}

.org-product-actions{display:flex;align-items:center;gap:4px;flex:none}
.org-card ol.org-product-tracks{margin:10px 0;padding-left:32px;line-height:1.5}
.org-product-tracks li+li{margin-top:6px}
.org-product-track-row{display:grid;grid-template-columns:minmax(0,1fr) max-content;align-items:baseline;column-gap:18px}
.org-product-track-title{min-width:0;overflow-wrap:anywhere}
.org-product-track-isrc{justify-self:end;text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums;font-size:11px}
@media(max-width:540px){
  .org-card ol.org-product-tracks{padding-left:26px}
  .org-product-track-row{column-gap:10px}
}
.org-meta-preview{min-width:0}
.org-meta-preview p{white-space:pre-wrap;overflow-wrap:anywhere;margin:5px 0 0}
.org-genre-options{display:flex;flex-wrap:wrap;gap:8px 16px;margin-top:6px}
.org-track-preview-row{display:grid;grid-template-columns:minmax(0,2fr) minmax(0,3fr);align-items:center;gap:12px;min-height:40px;padding:7px 0;border-bottom:1px solid var(--line);font-size:13px}
.org-track-preview-head{min-height:34px;padding-top:0;border-bottom-color:var(--line2)}
.org-track-preview-row:last-child{border-bottom:0}
.org-track-preview-title{width:100%;min-width:0}
.org-track-preview-title :deep(.ui-checkbox-label){display:grid;grid-template-columns:2.4ch minmax(0,1fr);align-items:center;gap:7px;flex:1;min-width:0}
.org-track-preview-multi .org-track-preview-title :deep(.ui-checkbox-label){grid-template-columns:5ch minmax(0,1fr)}
.org-track-preview-number{font-size:12px;font-variant-numeric:tabular-nums;text-align:right;white-space:nowrap}
.org-track-preview-name{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.org-track-genre-options{margin:0;min-width:0;gap:6px 14px;align-items:center}
.org-track-genre-options :deep(.ui-checkbox-label){min-width:0;overflow-wrap:anywhere}
.org-track-preview-value{min-width:0;overflow-wrap:anywhere;white-space:pre-wrap}.org-long-text-preview{display:block;min-width:0}.org-long-text-toggle{height:auto;min-height:0;margin-inline-start:.4em;padding:0;border:0;background:transparent;color:var(--accent);font:inherit;font-size:inherit;line-height:inherit;vertical-align:baseline;white-space:nowrap}.org-long-text-toggle:hover,.org-long-text-toggle:focus-visible{text-decoration:underline}
@media(max-width:540px){
  .org-track-preview-row{grid-template-columns:minmax(0,1fr) minmax(0,1.2fr);gap:8px}
  .org-track-preview-name{white-space:normal;overflow-wrap:anywhere}
  .org-track-genre-options{gap:6px 10px}
}
</style>
