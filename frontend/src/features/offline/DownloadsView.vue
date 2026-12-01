<script setup>
import {computed,ref,onMounted,watch} from 'vue'
import {Play,Pause,Trash2,Info,ListPlus} from 'lucide-vue-next'
import {usePlayer} from '../../stores/player'
import {useLibrary} from '../../stores/library'
import {time} from '../../api'
import {fileSize,streamLabel} from '../../stream-quality'
import Cover from '../../components/Cover.vue'
import IconButton from '../../components/IconButton.vue'
import UiCheckbox from '../../components/ui/UiCheckbox.vue'
import UiDialog from '../../components/ui/UiDialog.vue'
import {list,remove} from './storage'
import {localTrack} from './provider'
import {useDownloads} from './downloads-store.js'
import {pendingJob} from './download-jobs.js'
import DownloadTasks from './DownloadTasks.vue'
import {isOffline,enterOffline,enterOnline} from './state'
const p=usePlayer(),l=useLibrary(),downloads=useDownloads(),offline=isOffline()
const records=ref([]),filter=ref(''),localPage=ref(0),localSelected=ref([]),pageSize=50
const error=ref(''),deleteIds=ref([]),deleting=ref(false)
const busy=computed(()=>downloads.busy()),tasks=computed(()=>downloads.state.jobs.filter(j=>j.status!=='done'))
const filtered=computed(()=>{const q=filter.value.trim().toLowerCase();return records.value.filter(r=>[r.track.title,r.track.artist,r.track.album].some(s=>String(s||'').toLowerCase().includes(q)))})
const visible=computed(()=>filtered.value.slice(localPage.value*pageSize,(localPage.value+1)*pageSize))
const used=computed(()=>records.value.reduce((n,r)=>n+r.bytes,0))
watch(filter,()=>{localPage.value=0;localSelected.value=[]})
watch(()=>downloads.state.revision,()=>refresh())
async function refresh(){try{records.value=await list();localPage.value=Math.max(0,Math.min(localPage.value,Math.ceil(filtered.value.length/pageSize)-1));localSelected.value=localSelected.value.filter(id=>records.value.some(r=>r.id===id))}catch(e){error.value=e.message}}
function selectLocal(id,value){localSelected.value=value?[...new Set([...localSelected.value,id])]:localSelected.value.filter(x=>x!==id)}
function play(id){if(!offline)return;const items=filtered.value.map(localTrack);if(id&&p.current?.id===id&&p.playing){p.pause();return}p.playList(items,id?items.findIndex(t=>t.id===id):0)}
function enqueue(){if(!offline)return;p.add(filtered.value.filter(r=>localSelected.value.includes(r.id)).map(localTrack));l.notify('已加入队列')}
function requestDelete(ids){deleteIds.value=[...ids]}
async function confirmDelete(){if(!deleteIds.value.length||deleting.value)return;deleting.value=true;error.value='';try{const ids=deleteIds.value;await remove(ids);downloads.removed(ids);if(offline)for(let i=p.queue.length-1;i>=0;i--)if(ids.includes(p.queue[i].id))p.remove(i);deleteIds.value=[];await refresh()}catch(e){error.value=e.message}finally{deleting.value=false}}
async function switchMode(){if(downloads.busy())return;try{if(offline)await enterOnline();else await enterOffline()}catch(e){error.value=e.message}}
onMounted(refresh)
</script>
<template>
  <section class="view runtime-view downloads-view" id="downloads">
    <div class="section-head"><div><div class="eyebrow">LOCAL MUSIC</div><h1>下载</h1><p>{{records.length}} 首 · {{fileSize(used)}} · {{offline?'Offline':'Online'}}</p></div><button class="btn primary" :disabled="busy" @click="switchMode">{{offline?'返回 Online':'进入 Offline'}}</button></div>
    <div v-if="!offline" class="panel downloads-panel">
      <div class="downloads-task-heading"><div class="panel-title">下载进度</div><div class="downloads-task-actions"><button v-if="busy" class="btn" @click="downloads.cancelAll()">取消全部下载</button><button v-if="tasks.some(j=>!pendingJob(j))" class="btn" @click="downloads.clearFinished()">清除已结束任务</button></div></div>
      <DownloadTasks :jobs="tasks"/>
    </div>
    <div class="panel downloads-panel"><div class="panel-title">已下载</div>
      <div class="downloads-toolbar"><input v-model="filter" class="field" type="search" placeholder="搜索本地音乐" aria-label="搜索本地音乐"><button v-if="offline" class="btn primary" :disabled="!filtered.length" @click="play()"><Play class="ic"/>播放全部</button><button v-if="offline" class="btn" :disabled="!localSelected.length" @click="enqueue"><ListPlus class="ic"/>加入队列</button><button class="btn" :disabled="busy||!localSelected.length" @click="requestDelete(localSelected)"><Trash2 class="ic"/>删除所选（{{localSelected.length}}）</button></div>
      <div class="downloads-toolbar"><UiCheckbox :model-value="!!visible.length&&visible.every(r=>localSelected.includes(r.id))" @update:model-value="v=>visible.forEach(r=>selectLocal(r.id,v))">选择本页</UiCheckbox><span class="muted small">{{filtered.length}} 首</span></div>
      <div v-for="record in visible" :key="record.id" class="downloads-row" :class="{'playing-row':offline&&p.current?.id===record.id}"><UiCheckbox :model-value="localSelected.includes(record.id)" @update:model-value="selectLocal(record.id,$event)"/><Cover class="tiny" :cover="localTrack(record).cover" local/><div class="downloads-name"><strong>{{record.track.title}}</strong><small>{{record.track.artist}} · {{record.track.album}}</small><small>{{streamLabel(record.stream)}} · {{fileSize(record.bytes)}} · {{time(record.track.duration)}}</small></div><template v-if="offline"><IconButton :icon="p.current?.id===record.id&&p.playing?Pause:Play" :label="'播放 '+record.track.title" @click="play(record.id)"/><RouterLink class="icon-btn" aria-label="曲目信息" :to="{path:'/info',query:{id:record.id}}"><Info class="ic"/></RouterLink></template><IconButton :icon="Trash2" label="删除下载" :disabled="busy" @click="requestDelete([record.id])"/></div>
      <p v-if="!visible.length" class="empty-state">暂无已下载曲目</p><div v-if="filtered.length>pageSize" class="downloads-toolbar"><button class="btn" :disabled="localPage===0" @click="localPage--">上一页</button><span class="muted small">{{localPage+1}} / {{Math.ceil(filtered.length/pageSize)}}</span><button class="btn" :disabled="(localPage+1)*pageSize>=filtered.length" @click="localPage++">下一页</button></div>
    </div>
    <p v-if="error" class="notice error-text downloads-error" role="alert">{{error}}</p>
    <UiDialog :model-value="!!deleteIds.length" title="删除下载" description="只删除本设备下载，不影响服务器文件。" :busy="deleting" @update:model-value="v=>{if(!v)deleteIds=[]}"><p>删除 {{deleteIds.length}} 首曲目？</p><template #footer><button class="btn" :disabled="deleting" @click="deleteIds=[]">取消</button><button class="btn primary" :disabled="deleting" @click="confirmDelete">删除</button></template></UiDialog>
  </section>
</template>
<style scoped>
.downloads-panel{padding:16px;margin:16px 0}.downloads-toolbar{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin:12px 0}.downloads-task-heading,.downloads-task-actions{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}.downloads-row{display:flex;align-items:center;gap:10px;padding:9px 0;border-bottom:1px solid var(--line,rgba(128,128,128,.18));min-width:0}.downloads-name{flex:1;min-width:0}.downloads-name strong,.downloads-name small{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.downloads-name small{opacity:.72}.downloads-row .tiny{flex:none}.downloads-error{white-space:pre-wrap;overflow-wrap:anywhere}@media(max-width:740px){.downloads-row{gap:6px}.downloads-row .pill{font-size:10px}.downloads-panel{padding:10px}.downloads-toolbar .field{min-width:0;max-width:100%}}
</style>
