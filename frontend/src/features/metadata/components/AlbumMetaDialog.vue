<script setup>
import {ref,computed,onMounted,onBeforeUnmount} from 'vue'
import {CloudDownload,Link2,RotateCcw,Trash2,Pencil,Check} from 'lucide-vue-next'
import UiDialog from '../../../shared/ui/UiDialog.vue'
import UiTabs from '../../../shared/ui/UiTabs.vue'
import {metadataSourceLabel,normalizeMetadataSources} from '../metadata-source-labels.js'
import UiTokenInput from '../../../shared/ui/UiTokenInput.vue'
import CreditsEditor from './CreditsEditor.vue'
import UiSelect from '../../../shared/ui/UiSelect.vue'
import {useExtensions} from '../../../extensions/host.js'
import {api} from '../../../core/http/api.js'
import {albumFields as fields,trackFields,releaseTypes} from '../metadata-fields.js'
import {Mount} from '../../../extensions/extension-contracts.js'
import {EditOperation} from '../metadata-editor.js'
import {metadataChanges} from '../metadata-changes.js'
import {useTrackMetadataDraft} from '../track-metadata-draft.js'
import {copyTrackValue,formatTrackValue} from '../track-value.js'
import {acceptedMetadataEdits} from '../accepted-edits.js'
import {sourceValue,trackValues,trackSource,editTrack,editCredits,clearTrackValue,resetTrack} from '../track-draft.js'
const props=defineProps({album:{type:Object,required:true}})
const emit=defineEmits(['close','saved'])
const extensions=useExtensions()
const initial=props.album.album_meta||{}
const draft=ref({...initial.meta}),sources=ref({...initial.sources}),busy=ref(false),error=ref('')
const actions=computed(()=>Object.fromEntries(fields.map(f=>[f.key,extensions?.actions(Mount.ALBUM_META_FIELD)||[]])))
const clearTracks=ref(false)
const fetchingAll=ref(false),allNotice=ref(''),allMissing=ref([])
const batchActions=computed(()=>extensions?.actions(Mount.ALBUM_META_BATCH)||[])
const associationActions=computed(()=>extensions?.actions(Mount.ALBUM_META_IDENTIFIERS)||[])
const albumId=props.album.album_id
const tab=ref('album'),batchNotice=ref('')
let alive=true
const controller=new AbortController()
const {trackRows,trackLoading,trackLoaded,trackError,trackField,currentField,trackChanges,loadTracks,multiDisc}=useTrackMetadataDraft({clearTracks,load:()=>api('/albums/'+encodeURIComponent(albumId)+'/track-meta','GET',undefined,controller.signal),isAlive:()=>alive})
const trackActions=computed(()=>currentField.value?extensions?.actions(Mount.ALBUM_META_FIELD)||[]:[])
const tokenEditors=new Map(),editingCredits=ref(null)
function setTokenEditor(id,editor){if(editor)tokenEditors.set(id,editor);else tokenEditors.delete(id)}
function commitTokens(){for(const editor of tokenEditors.values())if(editor.commit()===false)return false;return true}
function finishCreditsEdit(){if(!commitTokens())return false;editingCredits.value=null;return true}
function toggleCreditsEdit(t){
  const wasEditing=editingCredits.value===t.id
  if(!finishCreditsEdit())return
  if(!wasEditing)editingCredits.value=t.id
}
function resetTrackField(t){
  if(editingCredits.value===t.id)editingCredits.value=null
  resetTrack(t,trackField.value)
}
function switchTab(value){if(!finishCreditsEdit())return;tab.value=value;allNotice.value='';allMissing.value=[];if(value==='tracks')loadTracks()}
const tabs=[{id:'album',label:'专辑'},{id:'tracks',label:'曲目'}]
function switchTrackField(value){if(!finishCreditsEdit())return;trackField.value=value;batchNotice.value=''}
function selectTrackSource(t,key,value){
  if(value==='custom'){
    if(Object.hasOwn(t.meta,key)){t.sources[key]=value;t.dirty=true}
    return
  }
  applySourceCandidate('track',key,value,t.id)
}
const editorSession={}
let commitDraft
function editorContext(){return {albumId,name:props.album.album,source:props.album.source,editorSession}}
function applyEdits(result,scope,onlyField){
  const applied=[],rows=new Map(trackRows.value.map(t=>[t.id,t]))
  const accepted=acceptedMetadataEdits(result,scope,onlyField,rows)
  if(accepted.length&&result.stage){
    try{commitDraft=result.stage()||commitDraft}catch(e){error.value=e.message;return []}
    if(Object.keys(result.links||{}).length)invalidateCandidates()
  }
  for(const change of accepted){
    const {field,operation,value,source,trackId}=change
    if(scope==='album'){
      draft.value[field]=Array.isArray(value)?[...value]:value;sources.value[field]=source;applied.push(change)
    }else{
      const t=rows.get(trackId)
      if(operation===EditOperation.CLEAR)clearTrackValue(t,field)
      else{t.meta[field]=copyTrackValue(value);t.sources[field]=source;t.dirty=true;applied.push(change)}
    }
  }
  return applied
}
function fetchTrackField(action){
  if(!finishCreditsEdit())return
  const f=currentField.value
  if(!f)return
  extensions.open(action,{...editorContext(),field:f.action},result=>{
    if(!alive||busy.value||!result)return
    const filled=applyEdits(result,'track',f.key).length
    batchNotice.value=`${f.label}：已更新 ${filled} 首`
  })
}
function editAssociation(action){
  extensions.open(action,editorContext(),result=>{
    if(!alive)return
    if(result?.committedLinks)invalidateCandidates()
    if(result?.notice){allNotice.value=result.notice;allMissing.value=[]}
  })
}
const suppliedSources=ref({providers:[],fieldProviders:{}}),sourceCandidates=ref({}),sourceCandidateErrors=ref({})
const candidateRequests=new Map()
function invalidateCandidates(){
  candidateRequests.clear()
  sourceCandidates.value={}
  sourceCandidateErrors.value={}
}
const sourceOptions=computed(()=>{
  const values=new Map(suppliedSources.value.providers.map(p=>[p.value,p.label]))
  const saved=[...Object.values(sources.value),...trackRows.value.flatMap(t=>Object.values(t.sources))]
  for(const value of saved)if(value&&value!=='tag'&&value!=='custom'&&!values.has(value))values.set(value,metadataSourceLabel(value))
  return [...values].map(([value,label])=>({value,label})).concat({value:'custom',label:'自定义'})
})
function sourceLabel(value){return metadataSourceLabel(value,suppliedSources.value.providers)}
function hasTagFields(scope,field){
  return !!(scope==='album'?fields:trackFields).find(f=>f.key===field)?.tagFields?.length
}
function sourceCandidateValue(scope,field,source,trackId){
  const values=sourceCandidates.value[scope]?.[field]?.[source]
  if(source==='tag'&&!hasTagFields(scope,field))return
  if(source!=='tag'||values)return scope==='track'?values?.[trackId]:values
  if(scope==='track')return trackRows.value.find(row=>row.id===trackId)?.tag_meta?.[field]
  return [...new Set(trackRows.value.flatMap(row=>row.tag_meta?.[field]||[]))]
}
function applySourceCandidate(scope,field,source,trackId){
  const value=sourceCandidateValue(scope,field,source,trackId)
  applyEdits({edits:[{operation:EditOperation.SET,scope,field,source,trackId,value}]},scope,field)
}
function sourceSelectionId(value,scope,field,trackId){
  if(!value||value==='custom'||value==='tag')return value||'custom'
  const candidates=sourceCandidates.value[scope]?.[field]||{}
  const mapped=Object.keys(candidates).filter(source=>{
    const provider=suppliedSources.value.providers.find(item=>item.value===source)
    return provider?.sourceLabel===value&&(scope!=='track'||Object.hasOwn(candidates[source]||{},trackId))
  })
  return mapped.length===1?mapped[0]:value
}
function fieldSourceOptions(value,scope,field,trackId){
  const candidates=sourceCandidates.value[scope]?.[field]||{}
  const options=Object.keys(candidates).filter(source=>source!=='tag'&&(scope!=='track'||Object.hasOwn(candidates[source]||{},trackId)))
    .map(source=>({value:source,label:sourceLabel(source)}))
  const tagValue=sourceCandidateValue(scope,field,'tag',trackId)
  if(tagValue?.length)options.push({value:'tag',label:sourceLabel('tag')})
  const selected=sourceSelectionId(value,scope,field,trackId)
  if(selected&&selected!=='custom'&&!options.some(p=>p.value===selected))options.push({value:selected,label:sourceLabel(value),disabled:selected==='tag'})
  return options.concat({value:'custom',label:'自定义'})
}
async function loadFieldCandidates(scope,field){
  const id=`${scope}.${field}`
  if((sourceCandidates.value[scope]?.[field]&&!sourceCandidateErrors.value[id]?.length)||candidateRequests.has(id))return
  if(scope==='album'&&hasTagFields(scope,field)&&!trackLoaded.value)loadTracks()
  const action=extensions?.actions(Mount.ALBUM_META_SOURCES)[0]
  if(!action)return
  const request=Symbol()
  candidateRequests.set(id,request)
  try{
    const data=await extensions.invoke(action,{...editorContext(),scope,field},controller.signal)
    if(!alive||!data||candidateRequests.get(id)!==request)return
    const result=data.fieldCandidates||{candidates:{},failures:{}}
    sourceCandidates.value={...sourceCandidates.value,[scope]:{...sourceCandidates.value[scope],[field]:result.candidates||{}}}
    sourceCandidateErrors.value={...sourceCandidateErrors.value,[id]:Object.entries(result.failures||{}).map(([provider,message])=>`${sourceLabel(provider)}：${message}`)}
    if(data.providers)suppliedSources.value=normalizeMetadataSources(data)
  }catch(e){if(alive&&candidateRequests.get(id)===request)sourceCandidateErrors.value={...sourceCandidateErrors.value,[id]:[e.message]}}
  finally{if(candidateRequests.get(id)===request)candidateRequests.delete(id)}
}
function selectAlbumSource(field,value){
  if(value==='custom'){
    if(Object.hasOwn(draft.value,field))sources.value[field]=value
    return
  }
  applySourceCandidate('album',field,value)
}
onMounted(async()=>{const action=extensions?.actions(Mount.ALBUM_META_SOURCES)[0];if(!action)return;try{const data=await extensions.invoke(action,{},controller.signal);if(alive&&data)suppliedSources.value=normalizeMetadataSources(data)}catch(e){/* Saved source identities remain available even if the extension is unavailable. */}})
function edit(key,value){draft.value[key]=key==='genre'?[...value]:value;sources.value[key]=sourceValue(sources.value[key])}
function fetchField(field,action){
  if(!commitTokens())return
  extensions.open(action,{...editorContext(),field},result=>{
    if(!alive||busy.value)return
    const applied=applyEdits(result,'album',field)
    if(applied.length){allNotice.value=`${fields.find(f=>f.key===field).label}：已采用，未保存`;allMissing.value=[]}
  })
}
async function fetchAll(scope=tab.value==='tracks'?'track':'album'){
  const action=batchActions.value[0]
  if(!action||busy.value||trackLoading.value)return
  if(!finishCreditsEdit())return;busy.value=true;fetchingAll.value=true;error.value='';allNotice.value='';allMissing.value=[]
  try{
    const data=await extensions.invoke(action,{...editorContext(),scope},controller.signal)
    if(!alive||!data)return
    if(data.committedLinks)invalidateCandidates()
    if(data.error){error.value=data.error;return}
    if(!data.edits)return
    if(scope==='track')await loadTracks()
    if(!alive)return
    const applied=applyEdits(data,scope)
    const feedback=data.feedback?.({applied,tracks:trackRows.value.map(t=>({id:t.id,title:t.title})),trackLoaded:trackLoaded.value,trackError:trackError.value})
    allNotice.value=feedback?.notice||'';allMissing.value=feedback?.details||[]
  }catch(e){if(alive)error.value=e.message}
  finally{if(alive){busy.value=false;fetchingAll.value=false}}
}
function clearAll(){
  if(busy.value||trackLoading.value||(tab.value==='tracks'&&!trackLoaded.value))return
  if(editingCredits.value!==null)editingCredits.value=null
  else if(!finishCreditsEdit())return
  if(tab.value==='album'){
    draft.value={};sources.value={};allNotice.value='已清空专辑元数据，未保存'
  }else{
    clearTracks.value=true
    for(const t of trackRows.value){t.meta={};t.sources={};t.dirty=false}
    allNotice.value='已清空曲目元数据，未保存';batchNotice.value=''
  }
  allMissing.value=[];error.value=''
}
async function save(){
  if(busy.value||trackLoading.value)return
  if(!commitTokens())return;busy.value=true;error.value=''
  try{
    const albumChanges=metadataChanges(initial,{meta:draft.value,sources:sources.value},fields)
    const payload={...albumChanges,...(clearTracks.value?{clear_tracks:trackFields.map(f=>f.key)}:{}),...(trackChanges.value.length?{track_changes:trackChanges.value}:{})}
    const saveStandard=(body,signal)=>api('/albums/'+encodeURIComponent(albumId)+'/meta','PUT',body,signal)
    const data=await (commitDraft?commitDraft(payload,controller.signal,saveStandard):saveStandard(payload,controller.signal))
    if(alive)emit('saved',{meta:data.meta,sources:data.sources},clearTracks.value||trackChanges.value.length>0)
  }catch(e){if(alive)error.value=e.message}
  finally{if(alive)busy.value=false}
}
onBeforeUnmount(()=>{alive=false;controller.abort();if(extensions?.active?.value?.context?.editorSession===editorSession)extensions.close()})
</script>
<template>
  <UiDialog :model-value="true" title="编辑专辑元数据" dialog-class="album-meta-dialog" :description="album.album+' · '+(album.albumartist||album.artist||'')" :busy="busy" @update:model-value="v=>{if(!v)emit('close')}">
    <div class="album-meta-toolbar">
      <UiTabs :items="tabs" :model-value="tab" id-prefix="album-meta" label="元数据范围" :disabled="busy" @update:model-value="switchTab"/>
      <div class="album-meta-bulk-actions"><button v-for="a in associationActions" :key="a.key" type="button" class="btn album-meta-action" :disabled="busy" @click="editAssociation(a)"><Link2 class="ic"/>{{a.label}}</button><button v-if="batchActions.length&&(tab==='album'?fields.length:trackFields.length)" type="button" class="btn album-meta-action" :disabled="busy||trackLoading" @click="fetchAll()"><CloudDownload class="ic"/>{{fetchingAll?'获取中…':'获取本页'}}</button><button type="button" class="btn album-meta-action album-meta-clear" :disabled="busy||trackLoading||(tab==='tracks'?(!trackLoaded||!trackFields.length):!fields.length)" @click="clearAll"><Trash2 class="ic"/>清空本页</button></div>
    </div>
    <div v-if="allNotice" class="album-meta-batch" role="status"><span>{{allNotice}}</span><details v-if="allMissing.length"><summary>未获取 {{allMissing.length}} 项</summary><ul><li v-for="(item,i) in allMissing" :key="i">{{item}}</li></ul></details></div>
    <section v-show="tab==='album'" id="album-meta-panel-album" role="tabpanel" aria-labelledby="album-meta-tab-album">
    <template v-if="tab==='album'">
      <div v-for="f in fields" :key="f.key" class="album-meta-field">
        <div class="album-meta-label">
          <label v-if="f.type!=='genre'" :for="'album-meta-'+f.key">{{f.label}}</label><span v-else>{{f.label}}</span>
          <div class="album-meta-actions">
            <UiSelect compact class="album-source-select" :model-value="sourceSelectionId(sources[f.key],'album',f.key)" :options="fieldSourceOptions(sources[f.key],'album',f.key)" :disabled="busy" :aria-label="f.label+' 来源'" @click="loadFieldCandidates('album',f.key)" @update:model-value="v=>selectAlbumSource(f.key,v)"/>
            <button v-for="a in actions[f.key]" :key="a.key" type="button" class="btn album-meta-fetch" :aria-label="f.label+' · '+a.label" :title="a.label" :disabled="busy" @click="fetchField(f.key,a)"><CloudDownload class="ic"/>获取</button>
          </div>
        </div>
        <p v-for="message in sourceCandidateErrors['album.'+f.key]||[]" :key="message" class="error-text" role="status">{{message}}</p>
        <textarea v-if="f.type==='long_text'" :id="'album-meta-'+f.key" class="field album-meta-value album-meta-description" rows="5" :value="draft[f.key]||''" :disabled="busy" :placeholder="'输入'+f.label" @input="edit(f.key,$event.target.value)"/>
        <UiTokenInput v-else-if="f.type==='genre'" :ref="editor=>setTokenEditor('album-genre',editor)" :model-value="draft[f.key]??[]" :label="f.label" :placeholder="'输入'+f.label" :disabled="busy" @update:model-value="edit(f.key,$event)"/>
        <UiSelect v-else-if="f.type==='release_type'" :id="'album-meta-'+f.key" :model-value="draft[f.key]||''" :options="[{value:'',label:'—'},...releaseTypes.map(value=>({value,label:value}))]" :disabled="busy" @update:model-value="edit(f.key,$event)"/>
        <input v-else :id="'album-meta-'+f.key" class="field album-meta-value" :value="draft[f.key]||''" :disabled="busy" :placeholder="'输入'+f.label" @input="edit(f.key,$event.target.value)"/>
      </div>
    </template>
    </section>
    <section v-show="tab==='tracks'" id="album-meta-panel-tracks" role="tabpanel" aria-labelledby="album-meta-tab-tracks">
    <template v-if="tab==='tracks'&&currentField">
      <div class="track-meta-toolbar"><div class="track-meta-fields" role="group" aria-label="曲目元数据字段"><button v-for="f in trackFields" :key="f.key" type="button" class="btn" :class="{primary:trackField===f.key}" :aria-pressed="trackField===f.key" :disabled="busy" @click="switchTrackField(f.key)">{{f.label}}</button></div></div>
      <div class="track-meta-field-actions"><strong>{{currentField.label}}</strong><button v-for="a in trackActions" :key="a.key" type="button" class="btn album-meta-fetch" :disabled="busy||!trackLoaded" @click="fetchTrackField(a)"><CloudDownload class="ic"/>获取此字段</button></div>
      <p v-if="batchNotice" class="muted" role="status">{{batchNotice}}</p>
      <p v-if="trackLoading" class="muted">正在加载…</p><p v-if="trackError" class="error-text">{{trackError}} <button class="btn" @click="loadTracks">重试</button></p>
      <p v-for="message in sourceCandidateErrors['track.'+trackField]||[]" :key="message" class="error-text" role="status">{{message}}</p>
      <div v-if="trackLoaded" class="track-meta-scroll"><div class="track-meta-list" :class="{'track-meta-credits':currentField.type==='credits'}">
        <div class="track-meta-row track-meta-head"><span>#</span><span>曲目</span><span>{{currentField.label}}</span><span>来源</span><span></span></div>
        <div v-for="t in trackRows" :key="t.id" class="track-meta-row">
          <span class="track-meta-number muted">{{multiDisc?(t.disc||1)+'-':''}}{{t.track||'—'}}</span>
          <span class="track-meta-title" :title="t.title">{{t.title}}</span>
          <div v-if="currentField.type==='credits'" class="track-credit-value">{{editingCredits===t.id?'':formatTrackValue(trackValues(t,trackField))||'—'}}</div>
          <textarea v-else-if="currentField.type==='long_text'" class="field track-meta-long-text" rows="4" :placeholder="'输入'+currentField.label" :value="trackValues(t,trackField)[0]||''" :aria-label="t.title+' '+currentField.label" :disabled="busy" @input="editTrack(t,trackField,$event.target.value?[$event.target.value]:[])"/>
          <input v-else-if="['text','isrc','date'].includes(currentField.type)" class="field" :placeholder="'输入'+currentField.label" :value="trackValues(t,trackField)[0]||''" :aria-label="t.title+' '+currentField.label" :disabled="busy" @input="editTrack(t,trackField,$event.target.value?[$event.target.value]:[])"/>
          <UiTokenInput v-else :key="trackField" :ref="editor=>setTokenEditor(t.id,editor)" :model-value="trackValues(t,trackField)" :label="t.title+' '+currentField.label" :placeholder="'输入'+currentField.label" :disabled="busy" @update:model-value="editTrack(t,trackField,$event)"/>
          <UiSelect compact class="track-meta-source source-select" :model-value="sourceSelectionId(trackSource(t,trackField)||sourceValue(t.sources[trackField]),'track',trackField,t.id)" :options="fieldSourceOptions(t.sources[trackField],'track',trackField,t.id)" :disabled="busy" :aria-label="t.title+' 来源'" @click="loadFieldCandidates('track',trackField)" @update:model-value="v=>selectTrackSource(t,trackField,v)"/>
          <div class="track-meta-row-actions">
            <button v-if="currentField.type==='credits'" type="button" class="icon-btn track-meta-reset" :disabled="busy" :aria-expanded="editingCredits===t.id" :title="editingCredits===t.id?'完成编辑':'编辑制作人员'" :aria-label="t.title+' · '+(editingCredits===t.id?'完成编辑':'编辑制作人员')" @click="toggleCreditsEdit(t)"><Check v-if="editingCredits===t.id" class="ic"/><Pencil v-else class="ic"/></button>
            <button v-if="Object.hasOwn(t.meta,trackField)" type="button" class="icon-btn track-meta-reset" :disabled="busy" title="移除元数据" aria-label="移除元数据" @click="resetTrackField(t)"><RotateCcw class="ic"/></button>
          </div>
          <CreditsEditor v-if="currentField.type==='credits'&&editingCredits===t.id" :key="t.id" :ref="editor=>setTokenEditor(t.id,editor)" class="track-credit-editor" :model-value="trackValues(t,trackField)" :label="t.title" :disabled="busy" @update:model-value="value=>editCredits(t,value)"/>
        </div>
      </div></div>
    </template>
    </section>
    <p v-if="error" class="error-text" role="alert">{{error}}</p>
    <template #footer><button class="btn" :disabled="busy" @click="emit('close')">取消</button><button class="btn primary" :disabled="busy||trackLoading" @click="save">{{busy&&!fetchingAll?'保存中…':'保存'}}</button></template>
  </UiDialog>
</template>
<style scoped>
:global(.ui-dialog.album-meta-dialog){width:min(720px,calc(100vw - 32px));overflow:hidden}:global(.album-meta-dialog .ui-dialog-inner){display:flex;flex-direction:column;box-sizing:border-box;max-height:calc(100dvh - 34px)}:global(.album-meta-dialog .ui-dialog-head),:global(.album-meta-dialog .ui-dialog-footer){flex:none}:global(.album-meta-dialog .ui-dialog-content){min-height:0;overflow:auto}
.album-meta-toolbar{display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap;border-bottom:1px solid var(--line);margin-bottom:14px}.track-meta-row-actions{display:flex;align-items:center;justify-content:flex-end;gap:2px}.track-meta-credits .track-meta-row-actions{display:grid;grid-template-columns:26px 26px;justify-content:end}.track-meta-credits .track-meta-row{grid-template-columns:36px minmax(100px,.9fr) minmax(150px,1.5fr) 80px 54px}.track-credit-editor{grid-column:2/-1;min-width:0;margin:0 0 5px}.track-credit-value{font-size:12px;white-space:pre-wrap;overflow-wrap:anywhere;min-width:0}.track-meta-toolbar{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:10px}.track-meta-fields{display:flex;gap:5px;margin-right:auto;flex-wrap:wrap}.track-meta-toolbar label{display:flex;align-items:center;gap:5px}.track-meta-scroll{overflow-x:auto}.track-meta-list{min-width:500px}.track-meta-row{display:grid;grid-template-columns:36px minmax(100px,1fr) minmax(150px,1.4fr) 104px 26px;align-items:center;gap:8px;padding:5px 0;min-height:44px}.track-meta-head{min-height:26px;padding:0 0 5px;font-size:11px;color:var(--muted);border-bottom:1px solid var(--line)}.track-meta-row:not(.track-meta-head):hover{background:color-mix(in srgb,var(--text) 3%,transparent)}.track-meta-title{font-size:13px;min-width:0;white-space:nowrap;text-overflow:ellipsis;overflow:hidden}.track-meta-number{font-size:12px;font-variant-numeric:tabular-nums}.track-meta-source{font-size:11px;white-space:nowrap;text-overflow:ellipsis;overflow:hidden}.track-meta-reset.icon-btn{width:26px;height:26px;color:var(--muted)}.track-meta-reset .ic{width:14px;height:14px}.track-meta-reset:hover{color:var(--accent)}


.track-meta-long-text{width:100%;min-height:86px;resize:vertical;line-height:1.45;white-space:pre-wrap}
.album-meta-field+.album-meta-field{margin-top:12px}
.album-meta-label{display:flex;align-items:center;justify-content:space-between;gap:8px;min-height:var(--control-height);margin-bottom:5px;font-size:13px;font-weight:500}
.album-meta-actions{display:flex;align-items:center;justify-content:flex-end;gap:8px;min-width:0;flex-wrap:wrap}
.album-meta-fetch.btn{height:28px;padding:0 8px;gap:5px;font-size:12px}.album-meta-fetch .ic{width:13px;height:13px}
.album-meta-value.field{display:block;box-sizing:border-box;width:100%;min-width:0;min-height:34px}.album-meta-description.field{height:auto;min-height:104px;padding:8px 10px;resize:vertical;line-height:1.5}
.source-select.ui-select,.album-source-select.ui-select{min-width:0;min-height:var(--control-height);height:var(--control-height);color:var(--muted);font-size:11px;font-weight:400;background:transparent;border-color:transparent;padding:2px 4px;gap:4px}.album-source-select.ui-select{max-width:150px}.source-select.ui-select{width:100%;max-width:100%}.source-select.ui-select .ic,.album-source-select.ui-select .ic{width:12px;height:12px}.source-select.ui-select:hover,.album-source-select.ui-select:hover,.source-select.ui-select-open,.album-source-select.ui-select-open{color:var(--text);background:var(--surface2);border-color:var(--line2)}
.album-meta-batch{font-size:12px;color:var(--muted);margin-bottom:12px;line-height:1.5}.album-meta-batch details{margin-top:4px}.album-meta-batch ul{max-height:160px;overflow:auto;margin:5px 0;padding-left:20px}.album-meta-bulk-actions{display:flex;gap:4px;flex-wrap:wrap;margin-left:auto}.album-meta-action.btn,.album-meta-fetch.btn{background:transparent;border-color:transparent;color:var(--muted)}.album-meta-action.btn{height:30px;padding:0 6px;gap:5px}.album-meta-action.btn .ic{width:14px;height:14px}.album-meta-action.btn:hover:not(:disabled),.album-meta-fetch.btn:hover:not(:disabled){color:var(--text);background:var(--surface2)}.album-meta-clear.btn:hover:not(:disabled){color:#dc5252}.track-meta-field-actions{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:6px;font-size:13px}@media(max-width:480px){.album-meta-action.btn{padding-inline:4px;font-size:11px}.album-meta-bulk-actions{gap:2px}}
@media(max-width:560px){.track-meta-list.track-meta-credits{min-width:0}.track-meta-credits .track-meta-row{grid-template-columns:20px minmax(65px,.85fr) minmax(85px,1.15fr) 44px 54px;gap:4px}}
</style>
