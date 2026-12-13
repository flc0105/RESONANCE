<script setup>
import {ref,computed} from 'vue'
import {FileJson,FileMusic,Download,CheckCircle2,AlertCircle,XCircle} from 'lucide-vue-next'
import UiDialog from '../../../shared/ui/UiDialog.vue'
import UiSelect from '../../../shared/ui/UiSelect.vue'
import UiFilePicker from '../../../shared/ui/UiFilePicker.vue'
import {api,query} from '../../../core/http/api.js';import {quality} from '../../../shared/format/media.js'
import {importFormat,initialSelections,selectedTracks,downloadCollection} from '../collection-exchange.js'
const props=defineProps({action:{type:String,required:true},target:{type:String,required:true},playlistId:Number,name:String,count:Number,sort:String})
const emit=defineEmits(['close','done'])
const exporting=props.action==='export',favorites=props.target==='favorites',creating=props.target==='new'
const busy=ref(false),error=ref(''),file=ref(null),format=ref(''),mode=ref('metadata'),name=ref(''),preview=ref(null),selections=ref({}),filter=ref('all'),limit=ref(50)
const title=(exporting?'导出':'导入')+(favorites?'收藏':'歌单')
const description=creating?undefined:[props.name,exporting&&typeof props.count==='number'?`${props.count} 首曲目`:null].filter(Boolean).join(' · ')
const entries=computed(()=>preview.value?.entries||[])
const selected=computed(()=>selectedTracks(entries.value,selections.value))
const count=computed(()=>({matched:selected.value.length,ambiguous:entries.value.filter((row,i)=>row.candidates.length>1&&!selections.value[i]).length,missing:entries.value.filter(row=>!row.candidates.length).length}))
const filtered=computed(()=>entries.value.map((row,i)=>({row,i,state:selections.value[i]?'matched':row.candidates.length?'ambiguous':'missing'})).filter(x=>filter.value==='all'||x.state===filter.value))
const filters=computed(()=>[{value:'all',label:`全部 ${entries.value.length}`},{value:'matched',label:`已匹配 ${count.value.matched}`},{value:'ambiguous',label:`多候选 ${count.value.ambiguous}`},{value:'missing',label:`未匹配 ${count.value.missing}`}])
function candidateOptions(row){return [{value:'',label:'请选择版本'},...row.candidates.map(id=>{const t=preview.value.candidates[id];return {value:id,label:[t.source,quality(t),`${t.library_name} / ${t.rel}`].filter(Boolean).join(' · ')}})]}
function close(){if(!busy.value)emit('close')}
function chooseFile(chosen){
  file.value=chosen||null;format.value=importFormat(file.value?.name);mode.value=format.value==='m3u8'?'path':'metadata';error.value='';preview.value=null
  if(file.value&&!format.value)error.value='请选择 JSON 或 M3U8 文件'
  if(file.value?.size>16*1024*1024)error.value='导入文件不能超过 16 MiB'
  name.value=file.value?.name.replace(/\.[^.]+$/,'').slice(0,150)||''
}
async function exportFile(fmt){
  if(busy.value)return;busy.value=true;error.value=''
  try{const result=await api('/collection/export?'+query({target:props.target,playlist_id:props.playlistId,format:fmt,sort:favorites?props.sort:undefined}));downloadCollection(result,fmt);emit('close')}
  catch(e){error.value=e.message||String(e)}finally{busy.value=false}
}
async function match(){
  if(busy.value||!file.value||!format.value||file.value.size>16*1024*1024)return
  busy.value=true;error.value='';preview.value=null
  try{
    const form=new FormData();form.append('file',file.value);form.append('format',format.value);form.append('mode',mode.value)
    const result=await api('/collection/import/preview','POST',form)
    selections.value=initialSelections(result.entries);filter.value='all';limit.value=50
    if(creating&&name.value===file.value.name.replace(/\.[^.]+$/,'').slice(0,150)&&result.name.trim())name.value=result.name.trim().slice(0,150)
    preview.value=result
  }catch(e){error.value=e.message||String(e)}finally{busy.value=false}
}
async function commit(){
  if(busy.value||!selected.value.length||(creating&&!name.value.trim()))return
  busy.value=true;error.value=''
  try{
    const result=await api('/collection/import','POST',{target:props.target,playlist_id:props.playlistId,name:creating?name.value.trim():undefined,track_ids:selected.value})
    emit('done',result)
  }catch(e){error.value=e.message||String(e)}finally{busy.value=false}
}
</script>
<template>
  <UiDialog :model-value="true" :title="title" :description="description" :busy="busy" dialog-class="collection-exchange-dialog" @update:model-value="close">
    <div v-if="exporting" class="exchange-stack">
      <button v-for="fmt in ['json','m3u8']" :key="fmt" type="button" class="playlist-option" :disabled="busy" @click="exportFile(fmt)"><component :is="fmt==='json'?FileJson:FileMusic" class="ic"/><span><strong>{{fmt.toUpperCase()}}</strong><small>{{fmt==='json'?'支持路径及 Metadata 恢复':'绝对路径播放列表'}}</small></span><Download class="ic"/></button>
    </div>
    <div v-if="!exporting" v-show="!preview" class="exchange-stack">
      <div class="exchange-file-field"><span>导入文件</span><UiFilePicker :model-value="file" accept=".json,.m3u8,application/json,audio/x-mpegurl" :disabled="busy" aria-label="导入文件" @update:model-value="chooseFile"/></div>
      <label v-if="creating&&file">歌单名称<input v-model="name" class="field" maxlength="150" :disabled="busy"></label>
      <fieldset v-if="format==='json'" class="exchange-modes"><legend>匹配方式</legend><label><input v-model="mode" type="radio" value="path" :disabled="busy"><span>路径匹配<small>音乐库 ID + 相对路径</small></span></label><label><input v-model="mode" type="radio" value="metadata" :disabled="busy"><span>Metadata 匹配<small>Artist + Title + Album，忽略路径</small></span></label></fieldset>
      <p v-else-if="format==='m3u8'" class="muted small">仅匹配服务器绝对文件路径。</p>
    </div>
    <div v-if="preview" class="exchange-stack">
      <label v-if="creating">歌单名称<input v-model="name" class="field" maxlength="150" :disabled="busy"></label>
      <div class="exchange-counts"><div><strong>{{count.matched}}</strong><small>已匹配</small></div><div><strong>{{count.ambiguous}}</strong><small>多候选</small></div><div><strong>{{count.missing}}</strong><small>未匹配</small></div></div>
      <UiSelect :model-value="filter" :options="filters" aria-label="筛选匹配结果" :disabled="busy" @update:model-value="filter=$event;limit=50"/>
      <div class="exchange-results">
        <div v-for="{row,i,state} in filtered.slice(0,limit)" :key="i" class="exchange-row">
          <component :is="state==='matched'?CheckCircle2:state==='ambiguous'?AlertCircle:XCircle" class="ic" :class="'exchange-'+state"/>
          <div class="exchange-result-body"><strong>{{row.title||row.path||row.relative_path}}</strong><small v-if="row.artist||row.album">{{[row.artist,row.album].filter(Boolean).join(' · ')}}</small>
            <UiSelect v-if="row.candidates.length>1" :model-value="selections[i]||''" :options="candidateOptions(row)" aria-label="选择版本" :disabled="busy" @update:model-value="selections[i]=$event"/>
            <small v-if="selections[i]">{{candidateOptions(row).find(x=>x.value===selections[i])?.label}}</small>
            <small v-else-if="!row.candidates.length">未匹配</small>
          </div>
        </div>
        <p v-if="!filtered.length" class="muted small">没有符合条件的曲目</p>
        <button v-if="filtered.length>limit" class="btn load-more" :disabled="busy" @click="limit+=50">加载更多 · {{limit}} / {{filtered.length}}</button>
      </div>
      <p class="muted small">导入已匹配及已选定版本的曲目，自动跳过重复项。</p>
    </div>
    <p v-if="error" class="error-text" role="alert">{{error}}</p>
    <template #footer>
      <button class="btn" :disabled="busy" @click="close">取消</button>
      <template v-if="!exporting"><button v-if="preview" class="btn" :disabled="busy" @click="preview=null;error=''">返回</button><button v-if="!preview" class="btn primary" :disabled="busy||!format||!file||file.size>16*1024*1024" @click="match">{{busy?'匹配中…':'匹配曲目'}}</button><button v-else class="btn primary" :disabled="busy||!selected.length||(creating&&!name.trim())" @click="commit">{{busy?'导入中…':`导入 ${selected.length} 首曲目`}}</button></template>
    </template>
  </UiDialog>
</template>
<style scoped>
.exchange-stack{display:grid;gap:12px;min-width:0}.exchange-stack p{margin:0}.exchange-file-field{display:grid;gap:7px;min-width:0;font-size:13px}.exchange-modes{border:0;padding:0;margin:0;display:grid;gap:10px}.exchange-modes legend{padding:0;margin-bottom:8px;font-size:13px}.exchange-modes label{display:flex!important;align-items:flex-start;gap:8px}.exchange-modes input{appearance:none;flex:none;width:16px;height:16px;border:1px solid var(--line2);border-radius:50%;margin:2px 0 0;background:var(--surface);cursor:pointer}.exchange-modes input:checked{border:5px solid var(--accent)}.exchange-modes input:focus-visible{outline:2px solid var(--accent);outline-offset:2px}.exchange-modes input:disabled{opacity:.5;cursor:default}.exchange-modes span{display:grid;gap:3px}.exchange-stack small{color:var(--muted);font-size:12px;overflow-wrap:anywhere}.exchange-counts{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px}.exchange-counts>div{display:grid;gap:3px;background:var(--surface2);border-radius:7px;padding:10px}.exchange-counts strong{font-size:20px}.exchange-results{max-height:36dvh;overflow:auto;overscroll-behavior:contain}.exchange-row{display:flex;align-items:flex-start;gap:9px;padding:9px 0;border-bottom:1px solid var(--line)}.exchange-row>.ic{flex:none;margin-top:3px}.exchange-result-body{display:grid;gap:5px;min-width:0;flex:1;overflow-wrap:anywhere;font-size:13px}.exchange-matched{color:var(--accent)}.exchange-ambiguous,.exchange-missing{color:var(--muted)}.exchange-result-body :deep(.ui-select){width:100%;min-width:0}
</style>
