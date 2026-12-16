<script setup>
import {ref,computed,onBeforeUnmount} from 'vue'
import {ArrowUp,Folder,FolderOpen,HardDrive,ChevronRight,Check} from 'lucide-vue-next'
import UiDialog from '../../../shared/ui/UiDialog.vue'
import {api,query} from '../../../core/http/api.js'

// The caller supplies configured libraries and owns the committed selection.
// Navigation is a draft until the user explicitly selects the current directory.
const props=defineProps({modelValue:{type:Object,default:null},libraries:{type:Array,required:true},disabled:Boolean})
const emit=defineEmits(['update:modelValue'])
const opened=ref(false),library_id=ref(''),rel=ref(''),rows=ref([]),busy=ref(false),error=ref(''),list=ref(null)
const selectedLibrary=computed(()=>props.libraries.find(r=>r.id===props.modelValue?.library_id))
const currentLibrary=computed(()=>props.libraries.find(r=>r.id===library_id.value))
const selectionLabel=computed(()=>selectedLibrary.value?(props.modelValue.rel?selectedLibrary.value.path.replace(/\/$/,'')+'/'+props.modelValue.rel:selectedLibrary.value.path):'选择音乐库')
const crumbs=computed(()=>{const parts=rel.value.split('/').filter(Boolean);return parts.map((name,i)=>({name,rel:parts.slice(0,i+1).join('/')}))})
const canConfirm=computed(()=>opened.value&&!!currentLibrary.value?.online&&!busy.value&&!error.value)
let controller=null,generation=0
function resetRequest(){generation++;controller?.abort();controller=null;busy.value=false}
function showLibraries(){resetRequest();library_id.value='';rel.value='';rows.value=[];error.value='';if(list.value)list.value.scrollTop=0}
function openPicker(){if(props.disabled)return;showLibraries();opened.value=true}
function close(){opened.value=false;showLibraries()}
async function browse(id,next=''){
  if(!opened.value||!props.libraries.find(r=>r.id===id)?.online)return
  resetRequest();const n=generation;controller=new AbortController();const signal=controller.signal
  library_id.value=id;rel.value=next;rows.value=[];error.value='';busy.value=true
  if(list.value)list.value.scrollTop=0
  try{
    const data=await api('/folders/'+encodeURIComponent(id)+'?'+query({path:next}),'GET',undefined,signal)
    if(n===generation&&!signal.aborted){if(!Array.isArray(data))throw new Error('无效目录列表');rows.value=data.filter(r=>r.directory)}
  }catch(e){if(n===generation&&!signal.aborted)error.value=e.message}
  finally{if(n===generation&&!signal.aborted)busy.value=false}
}
function up(){if(!library_id.value)return;if(!rel.value)showLibraries();else return browse(library_id.value,crumbs.value.slice(0,-1).map(c=>c.name).join('/'))}
function confirm(){if(!canConfirm.value||props.disabled)return;emit('update:modelValue',{library_id:library_id.value,rel:rel.value});close()}
onBeforeUnmount(resetRequest)
</script>
<template>
  <button type="button" class="btn ml-picker-trigger" :disabled="disabled" :title="selectionLabel" aria-label="选择音乐库目录" aria-haspopup="dialog" :aria-expanded="opened" @click="openPicker"><FolderOpen class="ic"/><span>{{selectionLabel}}</span><ChevronRight class="ic"/></button>
  <UiDialog :model-value="opened" title="选择音乐库目录" dialog-class="music-library-picker-dialog" @update:model-value="close">
    <div class="ml-picker">
      <div class="ml-pathbar">
        <button type="button" class="icon-btn" :disabled="!library_id" aria-label="上一级" title="上一级" @click="up"><ArrowUp class="ic"/></button>
        <div class="ml-crumbs" aria-label="当前目录">
          <button type="button" class="ml-crumb" :disabled="!library_id" @click="showLibraries">音乐库</button>
          <template v-if="currentLibrary"><ChevronRight class="ic"/><button type="button" class="ml-crumb" :title="currentLibrary.name" :disabled="!rel" @click="browse(library_id)">{{currentLibrary.name}}</button><template v-for="c in crumbs" :key="c.rel"><ChevronRight class="ic"/><button type="button" class="ml-crumb" :title="c.name" :disabled="c.rel===rel" @click="browse(library_id,c.rel)">{{c.name}}</button></template></template>
        </div>
      </div>
      <div ref="list" class="ml-list" :aria-busy="busy">
        <template v-if="!library_id">
          <p v-if="!props.libraries.length" class="ml-hint muted">暂无音乐库</p>
          <button v-for="r in props.libraries" :key="r.id" type="button" class="ml-row" :disabled="!r.online" :title="r.path" @click="browse(r.id)"><HardDrive class="ic"/><span class="ml-row-name">{{r.name}}</span><small v-if="!r.online" class="muted">离线</small><Check v-else-if="selectedLibrary?.id===r.id" class="ic ml-selected"/><ChevronRight v-if="r.online" class="ic ml-arrow"/></button>
        </template>
        <p v-else-if="busy" class="ml-hint muted" role="status">正在读取…</p>
        <div v-else-if="error" class="ml-hint"><p class="error-text" role="alert">{{error}}</p><button type="button" class="btn" @click="browse(library_id,rel)">重试</button></div>
        <p v-else-if="!rows.length" class="ml-hint muted">没有子目录</p>
        <button v-for="child in rows" :key="child.rel" type="button" class="ml-row" :title="child.name" @click="browse(library_id,child.rel)"><Folder class="ic"/><span class="ml-row-name">{{child.name}}</span><ChevronRight class="ic ml-arrow"/></button>
      </div>
    </div>
    <template #footer><button type="button" class="btn" @click="close">取消</button><button type="button" class="btn primary" :disabled="!canConfirm||disabled" @click="confirm">选择目录</button></template>
  </UiDialog>
</template>
<style scoped>
.ml-picker-trigger{width:100%;min-width:0;min-height:38px;height:auto;justify-content:flex-start;gap:9px;font-size:13px;font-weight:500}.ml-picker-trigger span{flex:1;min-width:0;white-space:normal;overflow-wrap:anywhere;text-align:left}.ml-picker-trigger>.ic{flex:none;color:var(--muted);width:17px;height:17px}.ml-picker{border:1px solid var(--line2);border-radius:9px;overflow:hidden;min-width:0}.ml-pathbar{display:flex;align-items:flex-start;gap:8px;padding:7px 9px;border-bottom:1px solid var(--line);background:var(--surface2);min-width:0}.ml-pathbar>.icon-btn{width:28px;height:28px;padding:5px}.ml-crumbs{display:flex;flex-wrap:wrap;align-items:center;gap:3px;min-width:0;flex:1;max-height:72px;overflow:auto;padding:2px 0}.ml-crumbs>.ic{color:var(--muted);width:13px;height:13px}.ml-crumb{background:transparent;border:0;color:var(--muted);font:inherit;font-size:12px;padding:4px;border-radius:4px;max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.ml-crumb:not(:disabled):hover{color:var(--text);background:var(--surface)}.ml-crumb:disabled{opacity:1;color:var(--text);font-weight:550;cursor:default}.ml-list{max-height:min(300px,42dvh);overflow:auto;overscroll-behavior:contain;padding:5px}.ml-row{display:flex;align-items:center;gap:10px;width:100%;min-width:0;border:0;background:transparent;color:var(--text);font:inherit;font-size:13px;text-align:left;padding:10px 9px;border-radius:6px;min-height:40px}.ml-row:not(:disabled):hover{background:var(--surface2)}.ml-row:focus-visible,.ml-crumb:focus-visible{outline:2px solid var(--accent);outline-offset:-2px}.ml-row>.ic{color:var(--muted);width:18px;height:18px}.ml-row .ml-arrow{width:15px;height:15px}.ml-row .ml-selected{color:var(--accent);width:15px;height:15px}.ml-row-name{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.ml-row:disabled{opacity:.55;cursor:default}.ml-hint{display:grid;place-content:center;justify-items:center;gap:10px;min-height:80px;font-size:13px;text-align:center;padding:12px;overflow-wrap:anywhere}.ml-list,.ml-crumbs{scrollbar-width:thin;scrollbar-color:color-mix(in srgb,var(--muted) 35%,transparent) transparent}.ml-list::-webkit-scrollbar,.ml-crumbs::-webkit-scrollbar{width:6px;height:6px}.ml-list::-webkit-scrollbar-track,.ml-crumbs::-webkit-scrollbar-track{background:transparent}.ml-list::-webkit-scrollbar-thumb,.ml-crumbs::-webkit-scrollbar-thumb{background:color-mix(in srgb,var(--muted) 35%,transparent);border-radius:999px}@media(max-width:540px){.ml-row{padding:9px 7px;gap:8px}.ml-pathbar{padding:6px;gap:5px}}
</style>
<style>
.music-library-picker-dialog{width:min(620px,calc(100vw - 32px))}.music-library-picker-dialog .ui-dialog-footer .btn:disabled{opacity:.5;cursor:default}
</style>
