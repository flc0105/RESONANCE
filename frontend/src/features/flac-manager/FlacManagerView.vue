<script setup>
import {Mount} from '../../extension-contracts.js'
import {ref,computed,watch,onMounted,onBeforeUnmount} from 'vue'
import {useRoute,useRouter,onBeforeRouteLeave,onBeforeRouteUpdate} from 'vue-router'
import {ArrowLeft,FileAudio,RefreshCw,ShieldCheck,Calculator,ChevronDown,ChevronRight,CheckSquare,XSquare} from 'lucide-vue-next'
import {api,query} from '../../api'
import {useLibrary} from '../../stores/library'
import {useExtensions} from '../../extensions/host.js'
import BlockInspector from './BlockInspector.vue'
import ChangePreview from './ChangePreview.vue'
import UiEmpty from '../../components/ui/UiEmpty.vue'
import UiDialog from '../../components/ui/UiDialog.vue'
import UiCheckbox from '../../components/ui/UiCheckbox.vue'
import FileInformation from './FileInformation.vue'
import './manager.css'
const route=useRoute(),router=useRouter(),library=useLibrary();const files=ref([]),drafts=ref([]),selected=ref([]),loading=ref(false),saving=ref(false),error=ref(''),notice=ref(''),review=ref(false),preview=ref(null),previewPayload=ref(null),reviewError=ref('');let serial=0,revision=0;const editorVersion=ref(0)
const layoutEl=ref(null),split=ref(false),filesExpanded=ref(true);let layoutObserver
const mobileMedia=matchMedia('(max-width:740px)'),mobile=ref(mobileMedia.matches),separateBlocks=computed(()=>split.value||mobile.value)
function mobileChanged(event){mobile.value=event.matches}
onMounted(()=>mobileMedia.addEventListener('change',mobileChanged))
onBeforeUnmount(()=>mobileMedia.removeEventListener('change',mobileChanged))
onMounted(()=>{const update=()=>{split.value=(layoutEl.value?.clientWidth||0)>=850};update();layoutObserver=new ResizeObserver(update);if(layoutEl.value)layoutObserver.observe(layoutEl.value)})
onBeforeUnmount(()=>layoutObserver?.disconnect())
const computedOpen=ref(false)
const extensions=useExtensions()
const validationActions=computed(()=>extensions?.actions(Mount.FLAC_VALIDATION)||[])
function openValidation(action){
  const s=snapshot.value
  if(s&&!loading.value&&!saving.value&&!review.value)extensions.open(action,{trackId:s.id,token:s.token,rel:s.rel})
}
function closeValidation(){if(extensions?.active.value?.action.mount===Mount.FLAC_VALIDATION)extensions.close()}
const snapshot=computed(()=>drafts.value[0]?.original)
function createDraft(s){return {id:s.id,original:s,tags:clone(s.tags),vendor:s.vendor,layout:s.blocks.map(b=>({id:'b'+b.index,index:b.index,code:b.code}))}}
function changes(d){
  const layout=d.layout.map(b=>{const {id,...entry}=b;if(b.code===4){if(b.index===null||JSON.stringify(d.tags)!==JSON.stringify(d.original.tags))entry.tags=d.tags;if(b.index===null||d.vendor!==d.original.vendor)entry.vendor=d.vendor}return entry})
  const original=d.original.blocks.map(b=>({index:b.index,code:b.code}))
  return JSON.stringify(layout)===JSON.stringify(original)?{}:{layout}
}
const edits=computed(()=>drafts.value.map(d=>({id:d.id,token:d.original.token,changes:changes(d)})).filter(d=>Object.keys(d.changes).length))
const dirty=computed(()=>edits.value.length>0)
function clone(v){return JSON.parse(JSON.stringify(v))}
function changed(){revision++;preview.value=null;previewPayload.value=null;reviewError.value=''}
function canDiscard(){return !saving.value&&(!dirty.value||window.confirm('放弃未保存的 FLAC 修改？'))}
function beforeUnload(e){if(dirty.value||saving.value){e.preventDefault();e.returnValue=''}}
onBeforeRouteLeave(canDiscard);onBeforeRouteUpdate(canDiscard);onMounted(()=>window.addEventListener('beforeunload',beforeUnload));onBeforeUnmount(()=>{serial++;closeValidation();window.removeEventListener('beforeunload',beforeUnload)})
async function choose(ids,force=false){if(!force&&!canDiscard())return;const n=++serial;loading.value=true;error.value='';review.value=false;computedOpen.value=false;closeValidation();changed();drafts.value=[];selected.value=ids;try{const all=[];for(let i=0;i<ids.length;i+=4){const group=await Promise.all(ids.slice(i,i+4).map(id=>api('/flac-manager/'+id)));if(n!==serial)return;all.push(...group)}drafts.value=all.map(createDraft)}catch(e){if(n===serial)error.value=e.message}finally{if(n===serial)loading.value=false}}
async function load(){closeValidation();const n=++serial;loading.value=true;error.value='';notice.value='';files.value=[];drafts.value=[];selected.value=[];try{const result=await api('/flac-manager/files?'+query(route.query));if(n!==serial)return;files.value=result.items;if(files.value.length)await choose([files.value[0].id],true)}catch(e){if(n===serial)error.value=e.message}finally{if(n===serial)loading.value=false}}
watch(()=>route.fullPath,load,{immediate:true})
function toggle(id,checked){const ids=checked?[...selected.value,id]:selected.value.filter(x=>x!==id);if(ids.length>100){error.value='每次最多选择 100 个文件';return}choose(ids)}
function reset(){if(canDiscard()){drafts.value=drafts.value.map(d=>createDraft(d.original));editorVersion.value++;changed()}}
function payload(){const out=clone(edits.value);const images=[];for(const e of out)for(const block of e.changes.layout){const p=block.picture;if(p?.data){let i=images.indexOf(p.data);if(i<0){i=images.length;images.push(p.data)}delete p.data;p.upload=i}}return {edits:out,images}}
async function reviewChanges(){if(!dirty.value||loading.value||saving.value)return;loading.value=true;error.value='';try{const version=revision;const body=payload();const result=await api('/flac-manager/preview','POST',body);if(version!==revision){error.value='草稿已更新，请重新预览';return}previewPayload.value=body;preview.value=result;reviewError.value='';review.value=true}catch(e){error.value=e.message}finally{loading.value=false}}
async function save(){if(!preview.value||!review.value||saving.value)return;saving.value=true;reviewError.value='';try{const result=await api('/flac-manager/save','POST',{...previewPayload.value,token:preview.value.token,confirmed:true});const succeeded=new Set(result.saved.map(x=>x.id));editorVersion.value++;const oldDrafts=drafts.value;review.value=false;changed();notice.value=`已保存 ${succeeded.size} 个文件 · 音频帧校验通过`;error.value=[result.failure,...result.warnings].filter(Boolean).join('\n');if(succeeded.size){const replacements=await Promise.allSettled(oldDrafts.filter(d=>succeeded.has(d.id)).map(d=>api('/flac-manager/'+d.id)));let i=0;drafts.value=oldDrafts.flatMap(d=>{if(!succeeded.has(d.id))return [d];const r=replacements[i++];if(r.status!=='fulfilled'){error.value+='\n已写入，但读取新快照失败：'+r.reason;return []}const s=r.value;return [createDraft(s)]});selected.value=drafts.value.map(d=>d.id);await library.refresh().catch(e=>{error.value+='\n索引界面刷新失败：'+e.message})}}catch(e){reviewError.value=e.message}finally{saving.value=false}}
function close(){if(window.history.state?.back)router.back();else router.push('/albums')}
</script>
<template><section class="view runtime-view fm-view" :class="{'fm-split-view':split}"><div class="section-head fm-head"><h1>FLAC Manager</h1><button class="btn" :disabled="saving" @click="close"><ArrowLeft class="ic"/>返回</button></div><div v-if="error" class="notice error-text fm-message" role="alert">{{error}}</div><div v-if="notice" class="notice fm-message">{{notice}}</div><div ref="layoutEl" class="fm-layout" :class="{'fm-split':split,'fm-mobile-blocks':mobile&&!split}"><aside class="panel fm-files"><div class="fm-files-heading"><div class="panel-title">FILES · {{files.length}} <span class="muted small fm-selected-count">{{selected.length}} selected</span></div><button v-if="!split" class="icon-btn" :aria-expanded="filesExpanded" aria-label="展开或收起文件列表" @click="filesExpanded=!filesExpanded"><component :is="filesExpanded?ChevronDown:ChevronRight" class="ic"/></button><div v-show="split||filesExpanded" class="fm-toolbar fm-header-actions"><button class="btn fm-small" title="全选" aria-label="全选" :disabled="loading||saving||files.length>100" @click="choose(files.map(f=>f.id))"><CheckSquare class="ic fm-desktop-icon"/><span class="fm-action-label">全选</span></button><button class="btn fm-small" title="清空" aria-label="清空" :disabled="loading||saving" @click="choose([])"><XSquare class="ic fm-desktop-icon"/><span class="fm-action-label">清空</span></button><button class="btn fm-small" title="重读" aria-label="重读" :disabled="loading||saving" @click="choose(selected)"><RefreshCw class="ic"/><span class="fm-action-label">重读</span></button></div></div><div v-show="split||filesExpanded" class="fm-file-body"><p v-if="files.length>100" class="muted small">每次最多选 100 个文件</p><div class="fm-file-list"><div v-for="f in files" :key="f.id" class="fm-file" :class="{selected:selected.includes(f.id)}"><UiCheckbox :disabled="loading||saving" :model-value="selected.includes(f.id)" :aria-label="f.rel" @update:model-value="toggle(f.id,$event)"/><button class="plain-button" :disabled="loading||saving" :title="f.rel" @click="choose([f.id])"><FileAudio class="ic"/><span><strong>{{f.rel.split('/').at(-1)}}</strong><small>{{f.source}} · {{f.bits}}/{{f.rate/1000}}</small></span></button></div></div></div></aside><aside v-show="separateBlocks&&(split||snapshot)" id="fm-block-target" class="panel fm-nav" :inert="loading||saving||review"><div v-if="!snapshot" class="fm-nav-empty"><div class="panel-title">Blocks</div><UiEmpty compact title="暂无 Block"/></div></aside><main class="fm-workspace panel"><UiEmpty v-if="loading&&!snapshot" title="正在读取…"/><UiEmpty v-else-if="!snapshot" :title="files.length?'未选择文件':'暂无 FLAC 文件'" :description="files.length?'从文件列表选择要管理的 FLAC 文件':'当前范围没有已索引的 FLAC 文件'"/><template v-else><BlockInspector :inert="loading||saving||review" :key="editorVersion+':'+drafts.map(d=>d.id).join(',')" :snapshot="snapshot" :drafts="drafts" :split="split" :separate="separateBlocks" @changed="changed"/></template><div v-if="snapshot" class="fm-footer"><div class="fm-file-tools" role="group" aria-label="File tools"><button class="btn" title="Computed Information" aria-label="Computed Information" :disabled="loading||saving||review" @click="computedOpen=true"><Calculator class="ic"/>Computed Information</button><button v-for="action in validationActions" :key="action.key" class="btn" :title="action.label" :aria-label="action.label" :disabled="loading||saving||review" @click="openValidation(action)"><ShieldCheck class="ic"/>{{action.label}}</button></div><span class="muted small fm-save-status"><ShieldCheck class="ic"/>{{dirty?`${edits.length} 个文件有未保存修改`:'未修改原文件'}}</span><div class="fm-toolbar"><button class="btn" :disabled="!dirty||loading||saving" @click="reset">还原草稿</button><button class="btn primary" :disabled="!dirty||loading||saving" @click="reviewChanges">Review & Save</button></div></div></main></div><template v-if="snapshot">  <UiDialog v-model="computedOpen" title="Computed Information" :description="snapshot.rel" dialog-class="fm-tool-dialog"><FileInformation :snapshot="snapshot"/><template #footer><button class="btn" @click="computedOpen=false">关闭</button></template></UiDialog>

</template><ChangePreview v-model="review" :preview="preview" :busy="saving" :error="reviewError" @save="save"/></section></template>
