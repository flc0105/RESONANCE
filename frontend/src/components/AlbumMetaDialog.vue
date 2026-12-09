<script setup>
import {ref,computed,onMounted,onBeforeUnmount} from 'vue'
import {Puzzle,RotateCcw} from 'lucide-vue-next'
import UiDialog from './ui/UiDialog.vue'
import UiTokenInput from './ui/UiTokenInput.vue'
import UiSelect from './ui/UiSelect.vue'
import {useExtensions} from '../extensions/host.js'
import {api} from '../api.js'
import {dispatch} from '../extensions/dispatch.js'
import {defaultGenres} from '../extensions/shared/catalog/genre.js'
const props=defineProps({album:{type:Object,required:true}})
const emit=defineEmits(['close','saved'])
const extensions=useExtensions()
const fields=[{key:'description',label:'专辑介绍'},{key:'release_date',label:'专辑发行日期'},{key:'copyright',label:'版权'},{key:'genre',label:'Genre'},{key:'record_label',label:'Record Label'},{key:'release_type',label:'Release Type'}]
const initial=props.album.album_meta||{}
const draft=ref({...initial.meta}),sources=ref({...initial.sources}),busy=ref(false),error=ref('')
const actions=computed(()=>Object.fromEntries(fields.map(f=>[f.key,extensions?.actions('album.meta.'+f.key)||[]])))
const fetchingAll=ref(false),allNotice=ref(''),allMissing=ref([])
const associationActions=computed(()=>extensions?.actions('album.meta.identifiers')||[])
const albumId=props.album.album_id
const tab=ref('album'),trackRows=ref([]),trackLoading=ref(false),trackLoaded=ref(false),trackError=ref(''),batchNotice=ref('')
const trackFields=[{key:'composer',label:'Composer',action:'composer'},{key:'lyricist',label:'Lyricist',action:'lyricist'},{key:'arranger',label:'Arranger',action:'arranger'},{key:'producer',label:'Producer',action:'producer'},{key:'genre',label:'Genre',action:'track_genre'},{key:'copyright',label:'Copyright',action:'track_copyright'},{key:'isrc',label:'ISRC',action:'isrc'},{key:'release_date',label:'Release Date',action:'track_release_date'}]
const trackField=ref('composer')
const currentField=computed(()=>trackFields.find(f=>f.key===trackField.value))
const trackActions=computed(()=>extensions?.actions('album.meta.'+currentField.value.action)||[])
const trackChanges=computed(()=>trackRows.value.filter(t=>t.dirty).map(t=>({id:t.id,meta:{...t.meta},sources:{...t.sources}})))
async function loadTracks(){
  if(trackLoaded.value||trackLoading.value)return
  trackLoading.value=true;trackError.value=''
  try{
    const rows=await api('/albums/'+encodeURIComponent(albumId)+'/track-meta','GET',undefined,controller.signal)
    if(alive){trackRows.value=rows.map(t=>{
      const sources={...t.saved_track_meta?.sources},meta={...t.saved_track_meta?.meta}
      return {...t,meta,sources,dirty:false}
    });trackLoaded.value=true}
  }catch(e){if(alive)trackError.value=e.message}finally{if(alive)trackLoading.value=false}
}
const tokenEditors=new Map()
function setTokenEditor(id,editor){if(editor)tokenEditors.set(id,editor);else tokenEditors.delete(id)}
function commitTokens(){for(const editor of tokenEditors.values())editor.commit()}
function switchTab(value){commitTokens();tab.value=value;allNotice.value='';allMissing.value=[];if(value==='tracks')loadTracks()}
function switchTrackField(value){commitTokens();trackField.value=value;batchNotice.value=''}
// Preview tags for all track fields until an explicit overlay (including empty) exists.
function hasTagISRC(t,key){return key==='isrc'&&Boolean(t.tag_meta?.isrc?.length)}
function trackValues(t,key){return hasTagISRC(t,key)?t.tag_meta.isrc:t.meta[key]??(t.tag_meta?.[key]||[])}
function trackSource(t,key){if(hasTagISRC(t,key))return 'tag';return t.sources[key]||(t.tag_meta?.[key]?.length?'tag':'')}
function editTrack(t,key,value){if(hasTagISRC(t,key))return;t.meta[key]=[...value];t.sources[key]=sourceValue(t.sources[key]);t.dirty=true}
function clearMissingTrack(t,key){t.meta[key]=[];t.sources[key]='custom';t.dirty=true}
function resetTrack(t,key){delete t.meta[key];delete t.sources[key];t.dirty=true}
function fetchTrackField(action){
  commitTokens()
  const f=currentField.value,key=f.key
  extensions.open(action,{albumId,field:f.action,name:props.album.album,source:props.album.source,cachedCandidates,pendingLinks:links},result=>{
    if(!alive||busy.value||!Array.isArray(result?.trackCredits))return
    const candidates=new Map(result.trackCredits.filter(r=>r.matched&&Array.isArray(r[key])&&r[key].length).map(r=>[r.id,r[key]]))
    const missingIds=new Set(result.missingTrackIds||[])
    let filled=0
    for(const t of trackRows.value){
      if(hasTagISRC(t,key))continue
      if(!candidates.has(t.id)){if(missingIds.has(t.id)&&key!=='isrc'&&key!=='copyright'&&key!=='release_date')clearMissingTrack(t,key);continue}
      t.meta[key]=[...candidates.get(t.id)];t.sources[key]=result.source;t.dirty=true;filled++
    }
    rememberLink(result);Object.assign(cachedCandidates,result.candidates||{})
    batchNotice.value=`${f.label}：已更新 ${filled} 首`
  })
}
let alive=true
const cachedCandidates={},links={}
let lastAssociationProvider
function rememberLink(result){if(result.productRef||result.association){links[result.source]=result.productRef;if(result.productRef===null)delete cachedCandidates[result.source]}}
function editAssociation(action,initialProvider,preflightMissing,batchScope){
  extensions.open(action,{albumId,field:'identifiers',name:props.album.album,source:props.album.source,cachedCandidates,pendingLinks:links,initialProvider:initialProvider||lastAssociationProvider,preflightMissing},result=>{
    if(!alive||busy.value)return
    if(!result?.association)return
    // Explicit association was committed by the association panel; do not let an older draft override it.
    for(const provider of Object.keys(result.links)){delete links[provider];delete cachedCandidates[provider]}
    lastAssociationProvider=Object.keys(result.links).at(-1)
    if(batchScope&&preflightMissing?.some(p=>result.links[p]))fetchAll(batchScope)
  })
}
const multiDisc=computed(()=>trackRows.value.some(t=>Number(t.disc)>1))
const controller=new AbortController()
const providerDetails=ref([])
const sourceOptions=computed(()=>{
  const saved=[...Object.values(sources.value),...trackRows.value.flatMap(t=>Object.values(t.sources))]
  const values=new Map(providerDetails.value.map(p=>[p.id,p.sourceLabel||p.label]))
  for(const value of saved)if(value&&value!=='tag'&&value!=='custom'&&!values.has(value))values.set(value,value)
  return [...values].map(([value,label])=>({value,label})).concat({value:'custom',label:'自定义'})
})
function sourceValue(value){return value&&value!=='tag'?value:'custom'}
function sourceLabel(value){return value==='tag'?'标签':value?sourceOptions.value.find(option=>option.value===value)?.label||value:''}
onMounted(async()=>{if(!associationActions.value.length)return;try{const data=await dispatch('metadata-manager','settings.get',{},controller.signal);if(alive)providerDetails.value=data.providerDetails||[]}catch(e){/* Saved source identities remain available even if the registry is unavailable. */}})
function edit(key,value){draft.value[key]=key==='genre'?[...value]:value;sources.value[key]=sourceValue(sources.value[key])}
function fetchField(field,action){
  commitTokens()
  extensions.open(action,{albumId,field,name:props.album.album,source:props.album.source,cachedCandidates,pendingLinks:links},result=>{
    const value=result?.meta?.[field]
    if(!alive||busy.value)return
    if(field==='genre'?(!Array.isArray(value)||!value.length||value.some(v=>typeof v!=='string'||!v.trim())):(typeof value!=='string'||!value.trim()))return
    draft.value[field]=field==='genre'?[...value]:value;sources.value[field]=result.source
    rememberLink(result)
    Object.assign(cachedCandidates,result.candidates||{})
  })
}
async function fetchAll(scope=tab.value==='tracks'?'track':'album'){
  const action=associationActions.value[0]
  if(!action||busy.value||trackLoading.value)return
  commitTokens();busy.value=true;fetchingAll.value=true;error.value='';allNotice.value='';allMissing.value=[]
  let missingProviders
  try{
    const data=await dispatch(action.extensionId,'metadata.batch',{albumId,scope,pendingLinks:{...links}},controller.signal)
    if(!alive)return
    if(data.missingProviders?.length){
      missingProviders=data.missingProviders
      return
    }
    if(scope==='track')await loadTracks()
    if(!alive)return
    const missing=[],results=data.results||{},failures=data.missing||{}
    let albumCount=0,trackCount=0
    for(const f of scope==='album'?fields:[]){
      const result=results[f.key],raw=result?.meta?.[f.key]
      const value=f.key==='genre'?defaultGenres(Array.isArray(raw)?raw:[]):raw
      if(f.key==='genre'?value.length:typeof value==='string'&&value.trim()){
        draft.value[f.key]=value;sources.value[f.key]=result.source;rememberLink(result);delete cachedCandidates[result.source];albumCount++
      }else missing.push(`${f.label}：${failures[f.key]||'未提供此字段'}`)
    }
    for(const f of scope==='track'?trackFields:[]){
      const result=results[f.action]
      if(!trackLoaded.value){missing.push(`${f.action==='track_genre'?'Track Genre':f.label}：${trackError.value||'曲目加载失败'}`);continue}
      if(!result){
        for(const t of trackRows.value){
          if(hasTagISRC(t,f.key)){trackCount++;continue}
          missing.push(`${f.action==='track_genre'?'Track Genre':f.label} · ${t.title}：${failures[f.action]||'未提供此字段'}`)
        }
        continue
      }
      const byId=new Map((result.trackCredits||[]).map(t=>[t.id,t]))
      let filled=0
      for(const t of trackRows.value){
        if(hasTagISRC(t,f.key)){trackCount++;continue}
        const row=byId.get(t.id),raw=row?.[f.key]
        const values=Array.isArray(raw)?(f.key==='genre'?defaultGenres(raw):raw):[]
        if(row?.matched&&values.length){t.meta[f.key]=[...values];t.sources[f.key]=result.source;t.dirty=true;filled++;trackCount++}
        else {
          if(row?.fieldResult?.status==='missing'&&f.key!=='isrc'&&f.key!=='copyright'&&f.key!=='release_date')clearMissingTrack(t,f.key)
          missing.push(`${f.action==='track_genre'?'Track Genre':f.label} · ${t.title}：${row?.fieldResult?.message||(row?.matched?'未提供此字段':'未匹配')}`)
        }
      }
      if(filled&&result.source!=='tag'){rememberLink(result);delete cachedCandidates[result.source]}
    }
    allNotice.value=scope==='album'?`已填充 ${albumCount}/${fields.length} 项专辑信息，未保存`:`已填充 ${trackCount}/${trackRows.value.length*trackFields.length} 项曲目信息，未保存`
    allMissing.value=missing
  }catch(e){if(alive)error.value=e.message}
  finally{if(alive){busy.value=false;fetchingAll.value=false;if(missingProviders?.length)editAssociation(action,missingProviders[0],missingProviders,scope)}}
}
async function save(){
  if(busy.value||trackLoading.value)return
  commitTokens();busy.value=true;error.value=''
  try{
    const data=await api('/albums/'+encodeURIComponent(albumId)+'/meta','PUT',{meta:draft.value,sources:sources.value,...(Object.keys(links).length?{links}:{}),...(trackChanges.value.length?{track_changes:trackChanges.value}:{})},controller.signal)
    if(alive)emit('saved',data,trackChanges.value.length>0)
  }catch(e){if(alive)error.value=e.message}
  finally{if(alive)busy.value=false}
}
onBeforeUnmount(()=>{alive=false;controller.abort();if(extensions?.active?.value?.context?.cachedCandidates===cachedCandidates)extensions.close()})
</script>
<template>
  <UiDialog :model-value="true" title="编辑专辑元数据" dialog-class="album-meta-dialog" :description="album.album+' · '+(album.albumartist||album.artist||'')" :busy="busy" @update:model-value="v=>{if(!v)emit('close')}">
    <div class="album-meta-toolbar">
      <div class="album-meta-tabs" role="group" aria-label="元数据范围"><button class="btn" :class="{primary:tab==='album'}" :aria-pressed="tab==='album'" :disabled="busy" @click="switchTab('album')">专辑</button><button class="btn" :class="{primary:tab==='tracks'}" :aria-pressed="tab==='tracks'" :disabled="busy" @click="switchTab('tracks')">曲目</button></div>
      <div v-if="associationActions.length" class="album-associations"><button v-for="a in associationActions" :key="a.key" type="button" class="btn" :disabled="busy" @click="editAssociation(a)">{{a.label}}</button><button type="button" class="btn" :disabled="busy||trackLoading" @click="fetchAll()"><Puzzle class="ic"/>{{fetchingAll?'获取中…':'一键获取'}}</button></div>
    </div>
    <div v-if="allNotice" class="album-meta-batch" role="status"><span>{{allNotice}}</span><details v-if="allMissing.length"><summary>未获取 {{allMissing.length}} 项</summary><ul><li v-for="(item,i) in allMissing" :key="i">{{item}}</li></ul></details></div>
    <template v-if="tab==='album'">
      <div v-for="f in fields" :key="f.key" class="album-meta-field">
        <div class="album-meta-label">
          <label v-if="f.key!=='genre'" :for="'album-meta-'+f.key">{{f.label}}</label><span v-else>{{f.label}}</span>
          <div class="album-meta-actions">
            <UiSelect v-if="draft[f.key]" compact class="album-source-select" :model-value="sourceValue(sources[f.key])" :options="sourceOptions" :disabled="busy" :aria-label="f.label+' 来源'" @update:model-value="v=>sources[f.key]=v"/>
            <button v-for="a in actions[f.key]" :key="a.key" type="button" class="btn album-meta-fetch" :aria-label="f.label+' · '+a.label" :title="a.label" :disabled="busy" @click="fetchField(f.key,a)"><Puzzle class="ic"/>获取</button>
          </div>
        </div>
        <textarea v-if="f.key==='description'" :id="'album-meta-'+f.key" class="field album-meta-value album-meta-description" rows="5" :value="draft[f.key]||''" :disabled="busy" placeholder="输入专辑介绍" @input="edit(f.key,$event.target.value)"/>
        <UiTokenInput v-else-if="f.key==='genre'" :ref="editor=>setTokenEditor('album-genre',editor)" :model-value="draft.genre??[]" label="Genre" :disabled="busy" @update:model-value="edit(f.key,$event)"/>
        <UiSelect v-else-if="f.key==='release_type'" :id="'album-meta-'+f.key" :model-value="draft.release_type||''" :options="[{value:'',label:'—'},...['Single','EP','Album','Compilation'].map(value=>({value,label:value}))]" :disabled="busy" @update:model-value="edit(f.key,$event)"/>
        <input v-else :id="'album-meta-'+f.key" class="field album-meta-value" :value="draft[f.key]||''" :disabled="busy" :placeholder="f.key==='release_date'?'YYYY-MM-DD / YYYY':f.key==='record_label'?'Record Label':'输入版权信息'" @input="edit(f.key,$event.target.value)"/>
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
          <input v-if="trackField==='copyright'||trackField==='isrc'||trackField==='release_date'" class="field" :placeholder="trackField==='release_date'?'YYYY-MM-DD / YYYY':undefined" :value="trackValues(t,trackField)[0]||''" :aria-label="t.title+' '+currentField.label" :disabled="busy||hasTagISRC(t,trackField)" @input="editTrack(t,trackField,$event.target.value?[$event.target.value]:[])"/>
          <UiTokenInput v-else :key="trackField" :ref="editor=>setTokenEditor(t.id,editor)" :model-value="trackValues(t,trackField)" :label="t.title+' '+currentField.label" :disabled="busy" @update:model-value="editTrack(t,trackField,$event)"/>
          <UiSelect v-if="Object.hasOwn(t.meta,trackField)&&!hasTagISRC(t,trackField)" compact class="track-meta-source source-select" :model-value="sourceValue(t.sources[trackField])" :options="sourceOptions" :disabled="busy" :aria-label="t.title+' 来源'" @update:model-value="v=>{t.sources[trackField]=v;t.dirty=true}"/><span v-else class="track-meta-source muted">{{sourceLabel(trackSource(t,trackField))||'—'}}</span>
          <button v-if="Object.hasOwn(t.meta,trackField)" type="button" class="icon-btn track-meta-reset" :disabled="busy" title="移除元数据" aria-label="移除元数据" @click="resetTrack(t,trackField)"><RotateCcw class="ic"/></button><span v-else></span>
        </div>
      </div></div>
    </template>
    <p v-if="error" class="error-text" role="alert">{{error}}</p>
    <template #footer><button class="btn" :disabled="busy" @click="emit('close')">取消</button><button class="btn primary" :disabled="busy||trackLoading" @click="save">{{busy&&!fetchingAll?'保存中…':'保存'}}</button></template>
  </UiDialog>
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
.album-meta-batch{font-size:12px;color:var(--muted);margin-bottom:12px;line-height:1.5}.album-meta-batch details{margin-top:4px}.album-meta-batch ul{max-height:160px;overflow:auto;margin:5px 0;padding-left:20px}.album-associations{display:flex;gap:6px;flex-wrap:wrap;margin-left:auto}.album-associations .btn{height:30px;padding:0 9px}
</style>
