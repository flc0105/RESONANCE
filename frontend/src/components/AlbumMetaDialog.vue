<script setup>
import {ref,computed,onMounted,onBeforeUnmount} from 'vue'
import {Puzzle,RotateCcw,Trash2} from 'lucide-vue-next'
import UiDialog from './ui/UiDialog.vue'
import SavedIdentifiersDialog from './SavedIdentifiersDialog.vue'
import {metadataSourceLabel} from '../metadata-source-labels.js'
import UiTokenInput from './ui/UiTokenInput.vue'
import UiSelect from './ui/UiSelect.vue'
import {useExtensions} from '../extensions/host.js'
import {api} from '../api.js'
import {albumFields as fields,trackFields,releaseTypes} from '../metadata-fields.js'
import {Mount} from '../extension-contracts.js'
import {EditOperation} from '../metadata-editor.js'
const props=defineProps({album:{type:Object,required:true}})
const emit=defineEmits(['close','saved','association-changed'])
const extensions=useExtensions()
const initial=props.album.album_meta||{}
const draft=ref({...initial.meta}),sources=ref({...initial.sources}),busy=ref(false),error=ref('')
const actions=computed(()=>Object.fromEntries(fields.map(f=>[f.key,extensions?.actions(f.mount)||[]])))
const clearTracks=ref(false)
const fetchingAll=ref(false),allNotice=ref(''),allMissing=ref([])
const batchActions=computed(()=>extensions?.actions(Mount.ALBUM_META_BATCH)||[])
const associationActions=computed(()=>extensions?.actions(Mount.ALBUM_META_IDENTIFIERS)||[])
const albumId=props.album.album_id
const tab=ref('album'),trackRows=ref([]),trackLoading=ref(false),trackLoaded=ref(false),trackError=ref(''),batchNotice=ref('')
const trackField=ref(trackFields[0].key)
const tagRecommendations=new Set(['composer','isrc'])
const currentField=computed(()=>trackFields.find(f=>f.key===trackField.value))
const trackActions=computed(()=>extensions?.actions(currentField.value.mount)||[])
const trackChanges=computed(()=>trackRows.value.filter(t=>t.dirty).map(t=>({id:t.id,meta:{...t.meta},sources:{...t.sources}})))
async function loadTracks(){
  if(trackLoaded.value||trackLoading.value)return
  trackLoading.value=true;trackError.value=''
  try{
    const rows=await api('/albums/'+encodeURIComponent(albumId)+'/track-meta','GET',undefined,controller.signal)
    if(alive){trackRows.value=rows.map(t=>{
      const sources={...t.saved_track_meta?.sources},meta={...t.saved_track_meta?.meta}
      return {...t,meta,sources,dirty:false,removedFields:new Set()}
    });trackLoaded.value=true}
  }catch(e){if(alive)trackError.value=e.message}finally{if(alive)trackLoading.value=false}
}
const tokenEditors=new Map()
function setTokenEditor(id,editor){if(editor)tokenEditors.set(id,editor);else tokenEditors.delete(id)}
function commitTokens(){for(const editor of tokenEditors.values())editor.commit()}
function switchTab(value){commitTokens();tab.value=value;allNotice.value='';allMissing.value=[];if(value==='tracks')loadTracks()}
function switchTrackField(value){commitTokens();trackField.value=value;batchNotice.value=''}
// Preview tags for all track fields until an explicit overlay (including empty) exists.
function trackValues(t,key){return t.meta[key]??(t.tag_meta?.[key]||[])}
function trackSource(t,key){return t.sources[key]||(t.tag_meta?.[key]?.length?'tag':'')}
function editTrack(t,key,value){t.meta[key]=[...value];t.sources[key]=sourceValue(t.sources[key]);t.dirty=true}
function clearTrackValue(t,key){t.meta[key]=[];t.sources[key]='custom';t.dirty=true}
function resetTrack(t,key){delete t.meta[key];delete t.sources[key];t.removedFields.add(key);t.dirty=true}
function hasTagRecommendation(t,key){return tagRecommendations.has(key)&&!!t.tag_meta?.[key]?.length}
function adoptTag(t,key){
  if(!hasTagRecommendation(t,key))return
  t.meta[key]=[...t.tag_meta[key]];t.sources[key]='tag';t.removedFields.delete(key);t.dirty=true
}
function trackFieldSourceOptions(t,key){
  const options=Object.hasOwn(t.meta,key)?fieldSourceOptions(t.sources[key]):[]
  return hasTagRecommendation(t,key)||t.sources[key]==='tag'?[{value:'tag',label:sourceLabel('tag'),disabled:!hasTagRecommendation(t,key)},...options]:options
}
function selectTrackSource(t,key,value){
  if(value==='tag')adoptTag(t,key)
  else if(Object.hasOwn(t.meta,key)){t.sources[key]=value;t.dirty=true}
}
// Saving the displayed recommendation adopts it; an explicit removal or clear still wins.
function adoptDisplayedTags(){
  if(tab.value!=='tracks'||clearTracks.value)return
  const key=trackField.value
  for(const t of trackRows.value)if(!Object.hasOwn(t.meta,key)&&!t.removedFields.has(key))adoptTag(t,key)
}
let alive=true
const editorSession={},links={}
let expectedIdentifiers=props.album.album_identifiers
const savedAssociationOpen=ref(false),pendingUnlinks=ref({})
function stageUnlinks(expected){pendingUnlinks.value=expected;savedAssociationOpen.value=false;error.value=''}
function canAcquire(){if(!Object.keys(pendingUnlinks.value).length)return true;error.value='请先保存或撤销待解除的商品关联';return false}
function openSavedAssociations(){if(Object.keys(links).length){error.value='请先保存当前元数据草稿';return}savedAssociationOpen.value=true}
function editorContext(){return {albumId,name:props.album.album,source:props.album.source,editorSession,pendingLinks:links,expectedIdentifiers}}
function applyCommittedLinks(result){
  // Retain draft field evidence even when its association was committed separately.
  if(result?.committedIdentifiers!==undefined){expectedIdentifiers=result.committedIdentifiers;emit('association-changed',expectedIdentifiers)}
}
function applyEdits(result,scope,onlyField){
  applyCommittedLinks(result)
  if(Object.entries(result?.links||{}).some(([p,ref])=>Object.hasOwn(links,p)&&links[p]!==ref)){
    error.value='草稿包含不同商品的来源，请先保存当前元数据草稿';return []
  }
  const applied=[]
  let changed=false
  const allowed=scope==='album'?fields:trackFields
  const rows=new Map(trackRows.value.map(t=>[t.id,t]))
  for(const change of result?.edits||[]){
    const {field,operation,value,source,trackId}=change
    if(change.scope!==scope||!allowed.some(f=>f.key===field)||(onlyField&&field!==onlyField))continue
    if(operation===EditOperation.SET&&(typeof source!=='string'||!source.trim()))continue
    if(scope==='album'){
      if(operation!==EditOperation.SET||(field==='genre'?(!Array.isArray(value)||!value.length||value.some(v=>typeof v!=='string'||!v.trim())):(typeof value!=='string'||!value.trim())))continue
      draft.value[field]=Array.isArray(value)?[...value]:value;sources.value[field]=source;applied.push(change);changed=true
    }else{
      const t=rows.get(trackId);if(!t)continue
      if(operation===EditOperation.CLEAR){clearTrackValue(t,field);changed=true}
      else if(operation===EditOperation.SET&&Array.isArray(value)&&value.length&&value.every(v=>typeof v==='string'&&v.trim())){t.meta[field]=[...value];t.sources[field]=source;t.dirty=true;applied.push(change);changed=true}
    }
  }
  if(changed)Object.assign(links,result.links||{})
  return applied
}
function fetchTrackField(action){
  if(!canAcquire())return
  commitTokens()
  const f=currentField.value
  extensions.open(action,{...editorContext(),field:f.action},result=>{
    if(!alive||busy.value||!result)return
    const filled=applyEdits(result,'track',f.key).length
    batchNotice.value=`${f.label}：已更新 ${filled} 首`
  })
}
function editAssociation(action){
  if(!canAcquire())return
  extensions.open(action,{...editorContext(),field:'identifiers'},result=>{
    if(!alive||busy.value)return
    applyCommittedLinks(result)
  })
}
const multiDisc=computed(()=>trackRows.value.some(t=>Number(t.disc)>1))
const controller=new AbortController()
const suppliedSources=ref([])
const sourceOptions=computed(()=>{
  const saved=[...Object.values(sources.value),...trackRows.value.flatMap(t=>Object.values(t.sources))]
  const restricted=new Set(suppliedSources.value.filter(p=>!p.selectable).map(p=>p.value))
  const values=new Map(suppliedSources.value.filter(p=>p.selectable).map(p=>[p.value,p.label]))
  for(const value of saved)if(value&&value!=='tag'&&value!=='custom'&&!values.has(value)&&!restricted.has(value))values.set(value,metadataSourceLabel(value))
  return [...values].map(([value,label])=>({value,label})).concat({value:'custom',label:'自定义'})
})
function sourceValue(value){return value&&value!=='tag'?value:'custom'}
function sourceLabel(value){return metadataSourceLabel(value,suppliedSources.value)}
// A source may be visible only for its already adopted field.
function fieldSourceOptions(value){return suppliedSources.value.some(p=>p.value===value&&!p.selectable)?[{value,label:sourceLabel(value)},...sourceOptions.value]:sourceOptions.value}
onMounted(async()=>{const action=extensions?.actions(Mount.ALBUM_META_SOURCES)[0];if(!action)return;try{const data=await extensions.invoke(action,{},controller.signal);if(alive&&data)suppliedSources.value=data}catch(e){/* Saved source identities remain available even if the extension is unavailable. */}})
function edit(key,value){draft.value[key]=key==='genre'?[...value]:value;sources.value[key]=sourceValue(sources.value[key])}
function fetchField(field,action){
  if(!canAcquire())return
  commitTokens()
  extensions.open(action,{...editorContext(),field},result=>{
    if(!alive||busy.value)return
    applyEdits(result,'album',field)
  })
}
async function fetchAll(scope=tab.value==='tracks'?'track':'album'){
  if(!canAcquire())return
  const action=batchActions.value[0]
  if(!action||busy.value||trackLoading.value)return
  commitTokens();busy.value=true;fetchingAll.value=true;error.value='';allNotice.value='';allMissing.value=[]
  try{
    const data=await extensions.invoke(action,{...editorContext(),scope,sourceLabels:Object.fromEntries(suppliedSources.value.map(p=>[p.value,p.label]))},controller.signal)
    if(!alive||!data)return
    applyCommittedLinks(data)
    if(data.error){error.value=data.error;return}
    if(!data.edits)return
    if(scope==='track')await loadTracks()
    if(!alive)return
    const applied=applyEdits(data,scope),missing=[]
    for(const f of scope==='album'?fields:trackFields){
      const issue=data.issues?.[f.key]
      if(scope==='album'){
        if(!applied.some(c=>c.field===f.key))missing.push(`${f.label}：${issue?.message||'未提供此字段'}`)
      }else{
        if(!trackLoaded.value){missing.push(`${f.label}：${trackError.value||'曲目加载失败'}`);continue}
        const filled=new Set(applied.filter(c=>c.field===f.key).map(c=>c.trackId))
        for(const t of trackRows.value)if(!filled.has(t.id))missing.push(`${f.label} · ${t.title}：${issue?.tracks?.[t.id]||issue?.message||'未提供此字段'}`)
      }
    }
    allNotice.value=scope==='album'?`已填充 ${applied.length}/${fields.length} 项专辑信息，未保存`:`已填充 ${applied.length}/${trackRows.value.length*trackFields.length} 项曲目信息，未保存`
    allMissing.value=missing
  }catch(e){if(alive)error.value=e.message}
  finally{if(alive){busy.value=false;fetchingAll.value=false}}
}
function clearAll(){
  if(busy.value||trackLoading.value||(tab.value==='tracks'&&!trackLoaded.value))return
  commitTokens()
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
  commitTokens();adoptDisplayedTags();busy.value=true;error.value=''
  try{
    const data=await api('/albums/'+encodeURIComponent(albumId)+'/meta','PUT',{meta:draft.value,sources:sources.value,...(clearTracks.value?{clear_tracks:true}:{}),...(Object.keys(links).length?{links}:{}),...(Object.keys(pendingUnlinks.value).length?{unlink_expected:pendingUnlinks.value}:{}),...(expectedIdentifiers!==undefined?{expected_identifiers:expectedIdentifiers}:{}),...(trackChanges.value.length?{track_changes:trackChanges.value}:{})},controller.signal)
    if(alive)emit('saved',data,clearTracks.value||trackChanges.value.length>0)
  }catch(e){if(alive)error.value=e.message}
  finally{if(alive)busy.value=false}
}
onBeforeUnmount(()=>{alive=false;controller.abort();if(extensions?.active?.value?.context?.editorSession===editorSession)extensions.close()})
</script>
<template>
  <UiDialog :model-value="true" title="编辑专辑元数据" dialog-class="album-meta-dialog" :description="album.album+' · '+(album.albumartist||album.artist||'')" :busy="busy" @update:model-value="v=>{if(!v)emit('close')}">
    <div class="album-meta-toolbar">
      <div class="album-meta-tabs" role="group" aria-label="元数据范围"><button class="btn" :class="{primary:tab==='album'}" :aria-pressed="tab==='album'" :disabled="busy" @click="switchTab('album')">专辑</button><button class="btn" :class="{primary:tab==='tracks'}" :aria-pressed="tab==='tracks'" :disabled="busy" @click="switchTab('tracks')">曲目</button></div>
      <div class="album-associations"><button type="button" class="btn" :disabled="busy" @click="openSavedAssociations">{{associationActions.length?'已保存关联':'平台商品关联'}}<small v-if="Object.keys(pendingUnlinks).length" class="muted"> · 待解除 {{Object.keys(pendingUnlinks).length}}</small></button><button v-for="a in associationActions" :key="a.key" type="button" class="btn" :disabled="busy" @click="editAssociation(a)">{{a.label}}</button><div class="album-meta-bulk-actions"><button v-if="batchActions.length" type="button" class="btn" :disabled="busy||trackLoading" @click="fetchAll()"><Puzzle class="ic"/>{{fetchingAll?'获取中…':'一键获取'}}</button><button type="button" class="btn" :disabled="busy||trackLoading||(tab==='tracks'&&!trackLoaded)" @click="clearAll"><Trash2 class="ic"/>一键清空</button></div></div>
    </div>
    <div v-if="allNotice" class="album-meta-batch" role="status"><span>{{allNotice}}</span><details v-if="allMissing.length"><summary>未获取 {{allMissing.length}} 项</summary><ul><li v-for="(item,i) in allMissing" :key="i">{{item}}</li></ul></details></div>
    <template v-if="tab==='album'">
      <div v-for="f in fields" :key="f.key" class="album-meta-field">
        <div class="album-meta-label">
          <label v-if="f.key!=='genre'" :for="'album-meta-'+f.key">{{f.label}}</label><span v-else>{{f.label}}</span>
          <div class="album-meta-actions">
            <UiSelect v-if="draft[f.key]" compact class="album-source-select" :model-value="sourceValue(sources[f.key])" :options="fieldSourceOptions(sources[f.key])" :disabled="busy" :aria-label="f.label+' 来源'" @update:model-value="v=>sources[f.key]=v"/>
            <button v-for="a in actions[f.key]" :key="a.key" type="button" class="btn album-meta-fetch" :aria-label="f.label+' · '+a.label" :title="a.label" :disabled="busy" @click="fetchField(f.key,a)"><Puzzle class="ic"/>获取</button>
          </div>
        </div>
        <textarea v-if="f.key==='description'" :id="'album-meta-'+f.key" class="field album-meta-value album-meta-description" rows="5" :value="draft[f.key]||''" :disabled="busy" placeholder="输入专辑介绍" @input="edit(f.key,$event.target.value)"/>
        <UiTokenInput v-else-if="f.key==='genre'" :ref="editor=>setTokenEditor('album-genre',editor)" :model-value="draft.genre??[]" label="流派" :disabled="busy" @update:model-value="edit(f.key,$event)"/>
        <UiSelect v-else-if="f.key==='release_type'" :id="'album-meta-'+f.key" :model-value="draft.release_type||''" :options="[{value:'',label:'—'},...releaseTypes.map(value=>({value,label:value}))]" :disabled="busy" @update:model-value="edit(f.key,$event)"/>
        <input v-else :id="'album-meta-'+f.key" class="field album-meta-value" :value="draft[f.key]||''" :disabled="busy" :placeholder="f.key==='release_date'?'YYYY-MM-DD':f.key==='record_label'?'输入唱片公司':'输入版权信息'" @input="edit(f.key,$event.target.value)"/>
      </div>
    </template>
    <template v-else>
      <div class="track-meta-toolbar"><div class="track-meta-fields" role="group" aria-label="曲目元数据字段"><button v-for="f in trackFields" :key="f.key" type="button" class="btn" :class="{primary:trackField===f.key}" :aria-pressed="trackField===f.key" :disabled="busy" @click="switchTrackField(f.key)">{{f.label}}</button></div><button v-for="a in trackActions" :key="a.key" class="btn" :disabled="busy||!trackLoaded" @click="fetchTrackField(a)"><Puzzle class="ic"/>获取</button></div>
      <p v-if="batchNotice" class="muted" role="status">{{batchNotice}}</p>
      <p v-if="trackLoading" class="muted">正在加载…</p><p v-if="trackError" class="error-text">{{trackError}} <button class="btn" @click="loadTracks">重试</button></p>
      <div v-if="trackLoaded" class="track-meta-scroll"><div class="track-meta-list">
        <div class="track-meta-row track-meta-head"><span>#</span><span>曲目</span><span>{{currentField.label}}</span><span>来源</span><span></span></div>
        <div v-for="t in trackRows" :key="t.id" class="track-meta-row">
          <span class="track-meta-number muted">{{multiDisc?(t.disc||1)+'-':''}}{{t.track||'—'}}</span>
          <span class="track-meta-title" :title="t.title">{{t.title}}</span>
          <input v-if="trackField==='copyright'||trackField==='isrc'||trackField==='release_date'" class="field" :placeholder="trackField==='release_date'?'YYYY-MM-DD':undefined" :value="trackValues(t,trackField)[0]||''" :aria-label="t.title+' '+currentField.label" :disabled="busy" @input="editTrack(t,trackField,$event.target.value?[$event.target.value]:[])"/>
          <UiTokenInput v-else :key="trackField" :ref="editor=>setTokenEditor(t.id,editor)" :model-value="trackValues(t,trackField)" :label="t.title+' '+currentField.label" :disabled="busy" @update:model-value="editTrack(t,trackField,$event)"/>
          <UiSelect v-if="Object.hasOwn(t.meta,trackField)||hasTagRecommendation(t,trackField)" compact class="track-meta-source source-select" :model-value="trackSource(t,trackField)||sourceValue(t.sources[trackField])" :options="trackFieldSourceOptions(t,trackField)" :disabled="busy" :aria-label="t.title+' 来源'" @update:model-value="v=>selectTrackSource(t,trackField,v)"/><span v-else class="track-meta-source muted">{{sourceLabel(trackSource(t,trackField))||'—'}}</span>
          <button v-if="Object.hasOwn(t.meta,trackField)" type="button" class="icon-btn track-meta-reset" :disabled="busy" title="移除元数据" aria-label="移除元数据" @click="resetTrack(t,trackField)"><RotateCcw class="ic"/></button><span v-else></span>
        </div>
      </div></div>
    </template>
    <p v-if="error" class="error-text" role="alert">{{error}}</p>
    <template #footer><button class="btn" :disabled="busy" @click="emit('close')">取消</button><button class="btn primary" :disabled="busy||trackLoading" @click="save">{{busy&&!fetchingAll?'保存中…':'保存'}}</button></template>
  </UiDialog>
  <SavedIdentifiersDialog v-if="savedAssociationOpen" :album-id="albumId" :name="album.album" :source-options="suppliedSources" :draft-unlinks="pendingUnlinks" @close="savedAssociationOpen=false" @stage="stageUnlinks"/>
</template>
<style scoped>
:global(.ui-dialog.album-meta-dialog){width:min(720px,calc(100vw - 32px));overflow:hidden}:global(.album-meta-dialog .ui-dialog-inner){display:flex;flex-direction:column;box-sizing:border-box;max-height:calc(100dvh - 34px)}:global(.album-meta-dialog .ui-dialog-head),:global(.album-meta-dialog .ui-dialog-footer){flex:none}:global(.album-meta-dialog .ui-dialog-content){min-height:0;overflow:auto}
.album-meta-toolbar{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:14px}.album-meta-tabs{display:flex;gap:8px}.track-meta-toolbar{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:10px}.track-meta-fields{display:flex;gap:5px;margin-right:auto;flex-wrap:wrap}.track-meta-toolbar label{display:flex;align-items:center;gap:5px}.track-meta-scroll{overflow-x:auto}.track-meta-list{min-width:500px}.track-meta-row{display:grid;grid-template-columns:36px minmax(100px,1fr) minmax(150px,1.4fr) 104px 26px;align-items:center;gap:8px;padding:5px 0;min-height:44px}.track-meta-head{min-height:26px;padding:0 0 5px;font-size:11px;color:var(--muted);border-bottom:1px solid var(--line)}.track-meta-row:not(.track-meta-head):hover{background:color-mix(in srgb,var(--text) 3%,transparent)}.track-meta-title{font-size:13px;min-width:0;white-space:nowrap;text-overflow:ellipsis;overflow:hidden}.track-meta-number{font-size:12px;font-variant-numeric:tabular-nums}.track-meta-source{font-size:11px;white-space:nowrap;text-overflow:ellipsis;overflow:hidden}.track-meta-reset.icon-btn{width:26px;height:26px;color:var(--muted)}.track-meta-reset .ic{width:14px;height:14px}.track-meta-reset:hover{color:var(--accent)}


.album-meta-field+.album-meta-field{margin-top:12px}
.album-meta-label{display:flex;align-items:center;justify-content:space-between;gap:8px;min-height:28px;margin-bottom:5px;font-size:13px;font-weight:500}
.album-meta-actions{display:flex;align-items:center;justify-content:flex-end;gap:8px;min-width:0;flex-wrap:wrap}
.album-meta-fetch.btn{height:28px;padding:0 8px;gap:5px;font-size:12px}.album-meta-fetch .ic{width:13px;height:13px}
.album-meta-value.field{display:block;box-sizing:border-box;width:100%;min-width:0;min-height:34px}.album-meta-description.field{height:auto;min-height:104px;padding:8px 10px;resize:vertical;line-height:1.5}
.source-select.ui-select,.album-source-select.ui-select{min-width:0;min-height:26px;height:26px;color:var(--muted);font-size:11px;font-weight:400;background:transparent;border-color:transparent;padding:2px 4px;gap:4px}.album-source-select.ui-select{max-width:150px}.source-select.ui-select{width:100%;max-width:100%}.source-select.ui-select .ic,.album-source-select.ui-select .ic{width:12px;height:12px}.source-select.ui-select:hover,.album-source-select.ui-select:hover,.source-select.ui-select-open,.album-source-select.ui-select-open{color:var(--text);background:var(--surface2);border-color:var(--line2)}
.album-meta-batch{font-size:12px;color:var(--muted);margin-bottom:12px;line-height:1.5}.album-meta-batch details{margin-top:4px}.album-meta-batch ul{max-height:160px;overflow:auto;margin:5px 0;padding-left:20px}.album-associations{display:flex;gap:6px;flex-wrap:wrap;margin-left:auto}.album-associations .btn{height:30px;padding:0 9px}.album-meta-bulk-actions{display:flex;gap:6px;flex-wrap:nowrap}
</style>
