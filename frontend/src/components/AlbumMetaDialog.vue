<script setup>
import {ref,computed,onBeforeUnmount} from 'vue'
import {Puzzle} from 'lucide-vue-next'
import UiDialog from './ui/UiDialog.vue'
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
let alive=true,selectedProvider=''
const cachedCandidates={}
const controller=new AbortController()
function sourceLabel(value){return ({manual:'手动',mora:'mora',apple:'Apple Music',qobuz:'Qobuz'})[value]||value||''}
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
  if(busy.value)return
  busy.value=true;error.value=''
  try{
    const data=await api('/albums/'+encodeURIComponent(albumId)+'/meta','PUT',{meta:draft.value,sources:sources.value},controller.signal)
    if(alive)emit('saved',data)
  }catch(e){if(alive)error.value=e.message}
  finally{if(alive)busy.value=false}
}
onBeforeUnmount(()=>{alive=false;controller.abort();if(extensions?.active?.value?.context?.cachedCandidates===cachedCandidates)extensions.close()})
</script>
<template>
  <UiDialog :model-value="true" title="编辑专辑元数据" :description="album.album+' · '+(album.albumartist||album.artist||'')" :busy="busy" @update:model-value="v=>{if(!v)emit('close')}">
    <div v-for="f in fields" :key="f.key" class="album-meta-field">
      <label :for="'album-meta-'+f.key" class="album-meta-label"><span>{{f.label}}</span><small v-if="draft[f.key]" class="muted">{{sourceLabel(sources[f.key])}}</small></label>
      <div class="album-meta-input">
        <textarea v-if="f.key==='description'" :id="'album-meta-'+f.key" class="field" rows="5" :value="draft[f.key]||''" :disabled="busy" placeholder="输入专辑介绍" @input="edit(f.key,$event.target.value)"/>
        <textarea v-else-if="f.key==='genre'" :id="'album-meta-'+f.key" class="field album-meta-genres" rows="3" :value="(draft.genre||[]).join('\n')" :disabled="busy" placeholder="每行一个 Genre" @input="edit(f.key,$event.target.value)"/>
        <input v-else :id="'album-meta-'+f.key" class="field" :value="draft[f.key]||''" :disabled="busy" :placeholder="f.key==='release_date'?'YYYY-MM-DD / YYYY':'输入版权信息'" @input="edit(f.key,$event.target.value)"/>
        <div v-if="actions[f.key].length" class="album-meta-plugins"><button v-for="a in actions[f.key]" :key="a.key" type="button" class="btn" :aria-label="f.label+' · '+a.label" :title="a.label" :disabled="busy" @click="fetchField(f.key,a)"><Puzzle class="ic"/>获取</button></div>
      </div>
    </div>
    <p v-if="error" class="error-text" role="alert">{{error}}</p>
    <template #footer><button class="btn" :disabled="busy" @click="emit('close')">取消</button><button class="btn primary" :disabled="busy" @click="save">{{busy?'保存中…':'保存'}}</button></template>
  </UiDialog>
</template>
<style scoped>
.album-meta-field+.album-meta-field{margin-top:18px}.album-meta-label{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:7px}.album-meta-input{display:flex;gap:8px;align-items:flex-start}.album-meta-input>.field{flex:1;min-width:0;width:100%}.album-meta-input textarea.field{height:auto;min-height:112px;padding:9px 10px;resize:vertical;line-height:1.5}.album-meta-input textarea.album-meta-genres{min-height:64px}.album-meta-plugins{display:flex;flex-direction:column;gap:6px;flex:none}.album-meta-plugins .btn{white-space:nowrap}
</style>
