<script setup>
import {ref,computed,onBeforeUnmount} from 'vue'
import {Puzzle,RotateCcw} from 'lucide-vue-next'
import UiDialog from './ui/UiDialog.vue'
import UiTokenInput from './ui/UiTokenInput.vue'
import {useExtensions} from '../extensions/host.js'
import {api} from '../api.js'
const props=defineProps({album:{type:Object,required:true}})
const emit=defineEmits(['close','saved'])
const extensions=useExtensions()
const fields=[{key:'description',label:'专辑介绍'},{key:'release_date',label:'专辑发行日期'},{key:'copyright',label:'版权'},{key:'genre',label:'Genre'}]
const initial=props.album.album_meta||{}
const draft=ref({...initial.meta}),sources=ref({...initial.sources}),busy=ref(false),error=ref('')
const actions=computed(()=>Object.fromEntries(fields.map(f=>[f.key,extensions?.actions('album.meta.'+f.key)||[]])))
const albumId=props.album.album_id
const tab=ref('album'),trackRows=ref([]),trackLoading=ref(false),trackLoaded=ref(false),trackError=ref(''),batchNotice=ref('')
const trackFields=[{key:'composer',label:'Composer',action:'composer',provider:'apple'},{key:'lyricist',label:'Lyricist',action:'lyricist',provider:'mora'},{key:'genre',label:'Genre',action:'track_genre',provider:'apple'}]
const trackField=ref('composer')
const currentField=computed(()=>trackFields.find(f=>f.key===trackField.value))
const trackActions=computed(()=>extensions?.actions('album.meta.'+currentField.value.action)||[])
const trackChanges=computed(()=>trackRows.value.filter(t=>t.dirty).map(t=>({id:t.id,meta:{...t.meta},sources:{...t.sources}})))
let composerProvider='apple'
async function loadTracks(){
  if(trackLoaded.value||trackLoading.value)return
  trackLoading.value=true;trackError.value=''
  try{
    const rows=await api('/albums/'+encodeURIComponent(albumId)+'/track-meta','GET',undefined,controller.signal)
    if(alive){trackRows.value=rows.map(t=>{
      const sources={...t.track_meta?.sources},meta={...t.track_meta?.meta}
      for(const key of Object.keys(sources))if(sources[key]==='tag'){delete sources[key];delete meta[key]}
      return {...t,meta,sources,dirty:false}
    });trackLoaded.value=true}
  }catch(e){if(alive)trackError.value=e.message}finally{if(alive)trackLoading.value=false}
}
const tokenEditors=new Map()
function setTokenEditor(id,editor){if(editor)tokenEditors.set(id,editor);else tokenEditors.delete(id)}
function commitTokens(){for(const editor of tokenEditors.values())editor.commit()}
function switchTab(value){commitTokens();tab.value=value;if(value==='tracks')loadTracks()}
function switchTrackField(value){commitTokens();trackField.value=value;batchNotice.value=''}
function trackValues(t,key){return t.meta[key]??(key==='composer'?t.tag_composer||[]:[])}
function trackSource(t,key){return t.sources[key]||(key==='composer'&&t.tag_composer?.length?'tag':'')}
function editTrack(t,key,value){t.meta[key]=[...value];t.sources[key]='manual';t.dirty=true}
function resetTrack(t,key){delete t.meta[key];delete t.sources[key];t.dirty=true}
function fetchTrackField(action){
  commitTokens()
  const f=currentField.value,key=f.key
  extensions.open(action,{albumId,field:f.action,name:props.album.album,source:props.album.source,selectedProvider:key==='composer'?composerProvider:f.provider,cachedCandidates},result=>{
    if(!alive||busy.value||!Array.isArray(result?.trackCredits))return
    if(key!=='composer'&&result.source!==f.provider)return
    const candidates=new Map(result.trackCredits.filter(r=>r.matched&&Array.isArray(r[key])&&r[key].length).map(r=>[r.id,r[key]]))
    let filled=0
    for(const t of trackRows.value){
      if(!candidates.has(t.id))continue
      t.meta[key]=[...candidates.get(t.id)];t.sources[key]=result.source;t.dirty=true;filled++
    }
    rememberLink(result);if(key==='composer')composerProvider=result.source;Object.assign(cachedCandidates,result.candidates||{})
    batchNotice.value=`${f.label}：已更新 ${filled} 首`
  })
}
let alive=true,selectedProvider=''
const cachedCandidates={},links={}
function rememberLink(result){if(result.productRef)links[result.source]=result.productRef}
const multiDisc=computed(()=>trackRows.value.some(t=>Number(t.disc)>1))
const controller=new AbortController()
function sourceLabel(value){return ({manual:'手动',mora:'mora',apple:'Apple Music',qobuz:'Qobuz',tag:'标签'})[value]||value||''}
function edit(key,value){draft.value[key]=key==='genre'?value.split(/\r?\n/):value;sources.value[key]='manual'}
function fetchField(field,action){
  extensions.open(action,{albumId,field,name:props.album.album,source:props.album.source,selectedProvider:field==='copyright'?'apple':field==='genre'?(sources.value.genre==='apple'||sources.value.genre==='qobuz'?sources.value.genre:'apple'):selectedProvider,cachedCandidates},result=>{
    const value=result?.meta?.[field]
    if(!alive||busy.value)return
    if(field==='genre'?(!Array.isArray(value)||!value.length||value.some(v=>typeof v!=='string'||!v.trim())):(typeof value!=='string'||!value.trim()))return
    draft.value[field]=field==='genre'?[...value]:value;sources.value[field]=result.source
    rememberLink(result);if(field!=='genre'&&field!=='copyright')selectedProvider=result.source
    Object.assign(cachedCandidates,result.candidates||{})
  })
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
    <div class="album-meta-tabs" role="group" aria-label="元数据范围"><button class="btn" :class="{primary:tab==='album'}" :aria-pressed="tab==='album'" :disabled="busy" @click="switchTab('album')">专辑</button><button class="btn" :class="{primary:tab==='tracks'}" :aria-pressed="tab==='tracks'" :disabled="busy" @click="switchTab('tracks')">曲目</button></div>
    <template v-if="tab==='album'">
    <div v-for="f in fields" :key="f.key" class="album-meta-field">
      <label :for="'album-meta-'+f.key" class="album-meta-label"><span>{{f.label}}</span><small v-if="draft[f.key]" class="muted">{{sourceLabel(sources[f.key])}}</small></label>
      <div class="album-meta-input">
        <textarea v-if="f.key==='description'" :id="'album-meta-'+f.key" class="field" rows="5" :value="draft[f.key]||''" :disabled="busy" placeholder="输入专辑介绍" @input="edit(f.key,$event.target.value)"/>
        <textarea v-else-if="f.key==='genre'" :id="'album-meta-'+f.key" class="field album-meta-genres" rows="3" :value="(draft.genre||[]).join('\n')" :disabled="busy" placeholder="每行一个 Genre" @input="edit(f.key,$event.target.value)"/>
        <input v-else :id="'album-meta-'+f.key" class="field" :value="draft[f.key]||''" :disabled="busy" :placeholder="f.key==='release_date'?'YYYY-MM-DD / YYYY':'输入版权信息'" @input="edit(f.key,$event.target.value)"/>
        <div v-if="actions[f.key].length" class="album-meta-plugins"><button v-for="a in actions[f.key]" :key="a.key" type="button" class="btn" :aria-label="f.label+' · '+a.label" :title="a.label" :disabled="busy" @click="fetchField(f.key,a)"><Puzzle class="ic"/>获取</button></div>
      </div>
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
          <UiTokenInput :key="trackField" :ref="editor=>setTokenEditor(t.id,editor)" :model-value="trackValues(t,trackField)" :label="t.title+' '+currentField.label" :disabled="busy" @update:model-value="editTrack(t,trackField,$event)"/>
          <span class="track-meta-source muted" :title="sourceLabel(trackSource(t,trackField))">{{sourceLabel(trackSource(t,trackField))||'—'}}</span>
          <button v-if="Object.hasOwn(t.meta,trackField)" type="button" class="icon-btn track-meta-reset" :disabled="busy" :title="trackField==='composer'?'还原标签':'移除元数据'" :aria-label="trackField==='composer'?'还原标签':'移除元数据'" @click="resetTrack(t,trackField)"><RotateCcw class="ic"/></button><span v-else></span>
        </div>
      </div></div>
    </template>
    <p v-if="error" class="error-text" role="alert">{{error}}</p>
    <template #footer><button class="btn" :disabled="busy" @click="emit('close')">取消</button><button class="btn primary" :disabled="busy||trackLoading" @click="save">{{busy?'保存中…':'保存'}}</button></template>
  </UiDialog>
</template>
<style scoped>
:global(.ui-dialog.album-meta-dialog){width:min(720px,calc(100vw - 32px));overflow:hidden}:global(.album-meta-dialog .ui-dialog-inner){display:flex;flex-direction:column;box-sizing:border-box;max-height:calc(100dvh - 34px)}:global(.album-meta-dialog .ui-dialog-head),:global(.album-meta-dialog .ui-dialog-footer){flex:none}:global(.album-meta-dialog .ui-dialog-content){min-height:0;overflow:auto}
.album-meta-tabs{display:flex;gap:8px;margin-bottom:18px}.track-meta-toolbar{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:10px}.track-meta-fields{display:flex;gap:5px;margin-right:auto;flex-wrap:wrap}.track-meta-toolbar label{display:flex;align-items:center;gap:5px}.track-meta-scroll{overflow-x:auto}.track-meta-list{min-width:500px}.track-meta-row{display:grid;grid-template-columns:36px minmax(100px,1fr) minmax(150px,1.4fr) 76px 26px;align-items:center;gap:8px;padding:5px 0;min-height:44px}.track-meta-head{min-height:26px;padding:0 0 5px;font-size:11px;color:var(--muted);border-bottom:1px solid var(--line)}.track-meta-row:not(.track-meta-head):hover{background:color-mix(in srgb,var(--text) 3%,transparent)}.track-meta-title{font-size:13px;min-width:0;white-space:nowrap;text-overflow:ellipsis;overflow:hidden}.track-meta-number{font-size:12px;font-variant-numeric:tabular-nums}.track-meta-source{font-size:11px;white-space:nowrap;text-overflow:ellipsis;overflow:hidden}.track-meta-reset.icon-btn{width:26px;height:26px;color:var(--muted)}.track-meta-reset .ic{width:14px;height:14px}.track-meta-reset:hover{color:var(--accent)}


.album-meta-field+.album-meta-field{margin-top:18px}.album-meta-label{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:7px}.album-meta-input{display:flex;gap:8px;align-items:flex-start}.album-meta-input>.field{flex:1;min-width:0;width:100%}.album-meta-input textarea.field{height:auto;min-height:112px;padding:9px 10px;resize:vertical;line-height:1.5}.album-meta-input textarea.album-meta-genres{min-height:64px}.album-meta-plugins{display:flex;flex-direction:column;gap:6px;flex:none}.album-meta-plugins .btn{white-space:nowrap}
</style>
