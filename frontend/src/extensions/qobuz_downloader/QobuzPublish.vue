<script setup>
import {ID} from './index.js'
import {ref,computed,onMounted,onBeforeUnmount} from 'vue'
import {Info,RotateCcw,X} from 'lucide-vue-next'
import MusicLibraryPicker from '../../features/settings/components/MusicLibraryPicker.vue'
import {api} from '../../core/http/api.js'
import UiCheckbox from '../../shared/ui/UiCheckbox.vue'
import {dispatch} from '../dispatch.js'
const props=defineProps({job:{type:Object,required:true},draft:{type:Object,default:null}})
const emit=defineEmits(['published','draft','submitting'])
const controller=new AbortController(),call=(action,params={})=>dispatch(ID,action,params,controller.signal)
const task=ref(props.job),libraries=ref([]),destination=ref(null),folder=ref(''),names=ref({}),cleanup=ref(true),busy=ref(true),error=ref('')
const metadataId=ref(''),metadata=ref(null),metaBusy=ref(false),metaError=ref('')
let metaSeq=0,loaded=false
const targetLibrary=computed(()=>libraries.value.find(r=>r.id===destination.value?.library_id))
async function load(){
  try{const job=props.job,{libraries:list}=await api('/stats','GET',undefined,controller.signal);if(controller.signal.aborted)return
    libraries.value=list;folder.value=job.folder;names.value=Object.fromEntries(job.tracks.map(t=>[t.id,t.filename]));cleanup.value=job.cleanup
    const first=list.find(r=>r.online)
    if(job.plan)destination.value={library_id:job.plan.library_id,rel:job.plan.rel}
    else if(first)destination.value={library_id:first.id,rel:''}
    if(props.draft){const d=props.draft;destination.value=d.destination;folder.value=d.folder;names.value={...d.names};cleanup.value=d.cleanup}
    loaded=true
  }catch(e){if(!controller.signal.aborted)error.value=e.message}finally{if(!controller.signal.aborted)busy.value=false}
}
function saveDraft(){if(loaded)emit('draft',task.value.id,{destination:destination.value?{...destination.value}:null,folder:folder.value,names:{...names.value},cleanup:cleanup.value})}
function resetNames(){names.value=Object.fromEntries(task.value.tracks.map(t=>[t.id,t.defaultFilename||t.filename]))}
async function publish(){
  if(busy.value||!targetLibrary.value?.online||!folder.value.trim())return
  busy.value=true;error.value='';saveDraft();emit('submitting',true)
  try{await call('task.publish',{taskId:props.job.id,library_id:destination.value.library_id,rel:destination.value.rel,folder:folder.value,names:names.value,cleanup:cleanup.value});if(!controller.signal.aborted)emit('published')}
  catch(e){if(!controller.signal.aborted)error.value=e.message}finally{if(!controller.signal.aborted){busy.value=false;emit('submitting',false)}}
}
async function showMetadata(id){
  const n=++metaSeq
  if(metadataId.value===id){metadataId.value='';metadata.value=null;metaBusy.value=false;return}
  metadataId.value=id;metadata.value=null;metaError.value='';metaBusy.value=true
  try{const data=await call('track.metadata',{taskId:props.job.id,trackId:id});if(n===metaSeq&&!controller.signal.aborted)metadata.value=data}
  catch(e){if(n===metaSeq&&!controller.signal.aborted)metaError.value=e.message}
  finally{if(n===metaSeq&&!controller.signal.aborted)metaBusy.value=false}
}
onMounted(load);onBeforeUnmount(()=>{saveDraft();controller.abort();emit('submitting',false)})
</script>
<template>
  <div class="qd-confirm">
    <div class="qd-names-heading"><strong>文件名</strong><button class="icon-btn" :disabled="busy" title="恢复默认" aria-label="恢复默认" @click="resetNames"><RotateCcw class="ic"/></button></div>
    <div class="qd-name-area" @keydown.esc.stop="metadataId&&showMetadata(metadataId)"><div class="qd-filenames qd-scroll">
      <div v-for="t in task.tracks" :key="t.id" class="qd-filename"><small v-if="t.subdir" class="muted">{{t.subdir}}/</small><input v-model="names[t.id]" class="field" :aria-label="'文件名 '+t.title" :disabled="busy"/><small class="muted">.flac</small><small class="muted qd-spec">{{t.actual?.bits}} / {{t.actual?.rate/1000}}</small><button class="icon-btn" :class="{active:metadataId===t.id}" :disabled="busy" :aria-expanded="metadataId===t.id" :aria-label="'Metadata '+t.title" title="Metadata" @click="showMetadata(t.id)"><Info class="ic"/></button></div>
    </div>
    <section v-if="metadataId" class="qd-meta" aria-label="Metadata">
      <div class="qd-names-heading"><strong>Metadata · {{task.tracks.find(t=>t.id===metadataId)?.title}}</strong><button class="icon-btn" aria-label="关闭 Metadata" @click="showMetadata(metadataId)"><X class="ic"/></button></div>
      <p v-if="metaBusy" class="muted small" role="status">正在加载…</p><p v-else-if="metaError" class="error-text">{{metaError}}</p>
      <div v-else-if="metadata" class="qd-meta-list qd-scroll"><dl><template v-for="(tag,i) in metadata.tags" :key="i"><dt>{{tag.key}}</dt><dd>{{tag.value}}</dd></template><dt>Vendor</dt><dd>{{metadata.vendor||'—'}}</dd><dt>Padding</dt><dd>{{metadata.padding}} bytes</dd><template v-if="metadata.artwork"><dt>Artwork</dt><dd>{{metadata.artwork.width}} × {{metadata.artwork.height}} · {{metadata.artwork.mime}}</dd></template></dl></div>
    </section></div>
    <div class="qd-destination"><label>目标音乐库</label><MusicLibraryPicker v-model="destination" :libraries="libraries" :disabled="busy"/><p v-if="!targetLibrary&&!busy" class="muted small">暂无在线音乐库</p></div>
    <label class="qd-name-label">专辑目录名<input v-model="folder" class="field" :disabled="busy"/></label>
    <p v-if="error" class="error-text" role="alert">{{error}}</p>
    <div class="qd-publish-actions"><UiCheckbox v-model="cleanup" :disabled="busy">完成后清理原始下载音频</UiCheckbox><button class="btn primary" :disabled="busy||!targetLibrary?.online||!folder.trim()" @click="publish">写入标签并保存</button></div>
  </div>
</template>
<style scoped>
.qd-confirm{display:grid;gap:12px;min-width:0}.qd-destination,.qd-name-label{display:grid;gap:7px;font-size:13px}.qd-meta{border:1px solid var(--line2);border-radius:9px;min-width:0;overflow:hidden}.qd-names-heading{display:flex;align-items:center;justify-content:space-between;gap:8px}.qd-filenames{display:grid;gap:6px;max-height:min(280px,40dvh);padding:3px}.qd-filename{display:flex;align-items:center;gap:6px;min-width:0}.qd-filename .field{flex:1;width:0;min-width:0}.qd-filename small{flex:none}.qd-spec{min-width:64px;text-align:right}.qd-publish-actions{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;padding-top:12px;border-top:1px solid var(--line)}.qd-name-area{position:relative;min-width:0}.qd-meta{position:absolute;z-index:5;right:0;top:0;width:min(100%,440px);background:var(--surface);box-shadow:0 8px 28px #0003;padding:10px;box-sizing:border-box}.qd-meta-list{max-height:min(210px,32dvh)}.qd-meta-list dl{display:grid;grid-template-columns:minmax(80px,30%) minmax(0,1fr);gap:6px 12px;font-size:12px;margin:8px 0}.qd-meta-list dt{color:var(--muted);overflow-wrap:anywhere}.qd-meta-list dd{margin:0;white-space:pre-wrap;overflow-wrap:anywhere}@media(max-width:540px){.qd-spec{min-width:0;font-size:10px}.qd-filename{gap:3px}.qd-publish-actions>.btn{margin-left:auto}}
</style>
