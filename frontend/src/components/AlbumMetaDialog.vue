<script setup>
import {ref,computed,onBeforeUnmount} from 'vue'
import {Puzzle} from 'lucide-vue-next'
import UiDialog from './ui/UiDialog.vue'
import UiCheckbox from './ui/UiCheckbox.vue'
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
const tab=ref('album'),trackRows=ref([]),trackLoading=ref(false),trackLoaded=ref(false),trackError=ref(''),replaceExisting=ref(false),batchNotice=ref('')
const trackActions=computed(()=>extensions?.actions('album.meta.composer')||[])
const trackChanges=computed(()=>trackRows.value.filter(t=>t.dirty).map(t=>({id:t.id,meta:t.reset?{}:{composer:t.text.split(/\r?\n/)},sources:t.reset?{}:{composer:t.source}})))
let composerProvider='apple'
async function loadTracks(){
  if(trackLoaded.value||trackLoading.value)return
  trackLoading.value=true;trackError.value=''
  try{
    const rows=await api('/albums/'+encodeURIComponent(albumId)+'/track-meta','GET',undefined,controller.signal)
    if(alive){trackRows.value=rows.map(t=>({...t,text:(t.track_meta?.meta?.composer||[]).join('\n'),source:t.track_meta?.sources?.composer||'',dirty:false,reset:false}));trackLoaded.value=true}
  }catch(e){if(alive)trackError.value=e.message}finally{if(alive)trackLoading.value=false}
}
function switchTab(value){tab.value=value;if(value==='tracks')loadTracks()}
function editComposer(t,value){t.text=value;t.source='manual';t.dirty=true;t.reset=false}
function restoreTag(t){t.reset=true;t.dirty=true;t.text=(t.tag_composer||[]).join('\n');t.source=t.text?'tag':''}
function fetchComposers(action){
  extensions.open(action,{albumId,field:'composer',name:props.album.album,source:props.album.source,selectedProvider:composerProvider,cachedCandidates},result=>{
    if(!alive||busy.value||!Array.isArray(result?.trackCredits))return
    const candidates=new Map(result.trackCredits.filter(r=>r.matched&&Array.isArray(r.composer)&&r.composer.length).map(r=>[r.id,r.composer]))
    let filled=0,skipped=0
    for(const t of trackRows.value){
      if(!candidates.has(t.id))continue
      if(!replaceExisting.value&&(t.text.trim()||(!t.reset&&t.source))){skipped++;continue}
      t.text=candidates.get(t.id).join('\n');t.source=result.source;t.dirty=true;t.reset=false;filled++
    }
    composerProvider=result.source;Object.assign(cachedCandidates,result.candidates||{})
    batchNotice.value=`已填充 ${filled} 首，保留已有值 ${skipped} 首`
  })
}
let alive=true,selectedProvider=''
const cachedCandidates={}
const controller=new AbortController()
function sourceLabel(value){return ({manual:'手动',mora:'mora',apple:'Apple Music',qobuz:'Qobuz',tag:'Tag'})[value]||value||''}
function edit(key,value){draft.value[key]=key==='genre'?value.split(/\r?\n/):value;sources.value[key]='manual'}
function fetchField(field,action){
  extensions.open(action,{albumId,field,name:props.album.album,source:props.album.source,selectedProvider:field==='genre'?(sources.value.genre==='apple'||sources.value.genre==='qobuz'?sources.value.genre:'apple'):selectedProvider,cachedCandidates},result=>{
    const value=result?.meta?.[field]
    if(!alive||busy.value)return
    if(field==='genre'?(!Array.isArray(value)||!value.length||value.some(v=>typeof v!=='string'||!v.trim())):(typeof value!=='string'||!value.trim()))return
    draft.value[field]=field==='genre'?[...value]:value;sources.value[field]=result.source
    if(field!=='genre')selectedProvider=result.source
    Object.assign(cachedCandidates,result.candidates||{})
  })
}
async function save(){
  if(busy.value||trackLoading.value)return
  busy.value=true;error.value=''
  try{
    const data=await api('/albums/'+encodeURIComponent(albumId)+'/meta','PUT',{meta:draft.value,sources:sources.value,...(trackChanges.value.length?{track_changes:trackChanges.value}:{})},controller.signal)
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
      <div class="track-meta-toolbar"><strong>Composer</strong><UiCheckbox v-model="replaceExisting" :disabled="busy">覆盖已有 Composer</UiCheckbox><button v-for="a in trackActions" :key="a.key" class="btn" :disabled="busy||!trackLoaded" @click="fetchComposers(a)"><Puzzle class="ic"/>获取</button></div>
      <p v-if="batchNotice" class="muted" role="status">{{batchNotice}}</p>
      <p v-if="trackLoading" class="muted">正在加载…</p><p v-if="trackError" class="error-text">{{trackError}} <button class="btn" @click="loadTracks">重试</button></p>
      <div v-if="trackLoaded" class="track-meta-list">
        <div v-for="t in trackRows" :key="t.id" class="track-meta-row">
          <div class="track-meta-title"><small class="muted">{{t.disc||1}}-{{t.track||'—'}}</small><strong>{{t.title}}</strong></div>
          <textarea class="field" rows="2" :aria-label="t.title+' Composer'" :value="t.text" :disabled="busy" placeholder="每行一个 Composer" @input="editComposer(t,$event.target.value)"/>
          <div class="track-meta-source"><small class="muted">{{sourceLabel(t.source)||'—'}}</small><button v-if="t.source&&t.source!=='tag'||t.dirty&&!t.reset" type="button" class="btn" :disabled="busy" @click="restoreTag(t)">还原标签</button></div>
        </div>
      </div>
    </template>
    <p v-if="error" class="error-text" role="alert">{{error}}</p>
    <template #footer><button class="btn" :disabled="busy" @click="emit('close')">取消</button><button class="btn primary" :disabled="busy||trackLoading" @click="save">{{busy?'保存中…':'保存'}}</button></template>
  </UiDialog>
</template>
<style scoped>
:global(.ui-dialog.album-meta-dialog){width:min(720px,calc(100vw - 32px))}
.album-meta-tabs{display:flex;gap:8px;margin-bottom:18px}.track-meta-toolbar{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:10px}.track-meta-toolbar strong{margin-right:auto}.track-meta-toolbar label{display:flex;align-items:center;gap:5px}.track-meta-list{display:grid;gap:8px}.track-meta-row{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.4fr) 96px;align-items:start;gap:8px;padding:8px 0;border-top:1px solid var(--line)}.track-meta-title,.track-meta-source{display:grid;gap:4px;overflow-wrap:anywhere}.track-meta-title strong{font-size:13px}.track-meta-row textarea{resize:vertical;height:auto;min-height:48px}.track-meta-source .btn{font-size:11px;padding:3px 5px;white-space:nowrap}@media(max-width:560px){.track-meta-row{grid-template-columns:minmax(0,1fr) auto}.track-meta-title{grid-column:1/-1}.track-meta-row textarea{grid-column:1}}

.album-meta-field+.album-meta-field{margin-top:18px}.album-meta-label{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:7px}.album-meta-input{display:flex;gap:8px;align-items:flex-start}.album-meta-input>.field{flex:1;min-width:0;width:100%}.album-meta-input textarea.field{height:auto;min-height:112px;padding:9px 10px;resize:vertical;line-height:1.5}.album-meta-input textarea.album-meta-genres{min-height:64px}.album-meta-plugins{display:flex;flex-direction:column;gap:6px;flex:none}.album-meta-plugins .btn{white-space:nowrap}
</style>
