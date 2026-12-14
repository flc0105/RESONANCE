<script setup>
import ArtistCredit from '../library/components/ArtistCredit.vue'
import {trackAlbumTarget,trackArtistTargets} from '../library/track-navigation.js'
import {artistCreditLookupKey} from '../library/artist-credit.js'
import {computed,ref,shallowRef,inject,onMounted,watch} from 'vue'
import {useRouter} from 'vue-router'
import UiActionMenu from '../../shared/ui/UiActionMenu.vue'
import {Play,Pause,Trash2,Info,ListStart,ListPlus,Search,Disc3,Users} from 'lucide-vue-next'
import {usePlayer} from '../playback/player'
import {useLibrary} from '../library/library'
import {time} from '../../shared/format/media.js'
import {fileSize,streamLabel} from '../playback/stream-quality'
import Cover from '../library/components/Cover.vue'
import IconButton from '../../shared/ui/IconButton.vue'
import UiCheckbox from '../../shared/ui/UiCheckbox.vue'
import UiDialog from '../../shared/ui/UiDialog.vue'
import {list,remove} from './storage'
import {localTrack} from './provider'
import {useDownloads} from './downloads-store.js'
import {pendingJob} from './download-jobs.js'
import DownloadTasks from './DownloadTasks.vue'
import {isOffline} from './state'
const router=useRouter(),p=usePlayer(),l=useLibrary(),downloads=useDownloads(),offline=isOffline()
const records=ref([]),filter=ref(''),localPage=ref(0),localSelected=ref([]),pageSize=50
const error=ref(''),readError=ref(''),deleteIds=ref([]),deleting=ref(false)
let refreshSerial=0
const busy=computed(()=>downloads.busy()),tasks=computed(()=>downloads.state.jobs.filter(j=>j.status!=='done'))
const filtered=computed(()=>{const q=filter.value.trim().toLowerCase();return records.value.filter(r=>[r.track.title,r.track.artist,r.track.album].some(s=>String(s||'').toLowerCase().includes(q)))})
const visible=computed(()=>filtered.value.slice(localPage.value*pageSize,(localPage.value+1)*pageSize))
const used=computed(()=>records.value.reduce((n,r)=>n+r.bytes,0)),filteredBytes=computed(()=>filtered.value.reduce((n,r)=>n+r.bytes,0))
watch(filter,()=>{localPage.value=0;localSelected.value=[]})
watch(()=>downloads.state.revision,()=>refresh())
async function refresh(){const n=++refreshSerial;try{const rows=await list();if(n!==refreshSerial)return;records.value=rows;readError.value='';localPage.value=Math.max(0,Math.min(localPage.value,Math.ceil(filtered.value.length/pageSize)-1));localSelected.value=localSelected.value.filter(id=>records.value.some(r=>r.id===id))}catch(e){if(n===refreshSerial)readError.value=e.message}}
function selectLocal(id,value){localSelected.value=value?[...new Set([...localSelected.value,id])]:localSelected.value.filter(x=>x!==id)}
function play(id){if(!offline)return;const items=filtered.value.map(localTrack);if(id&&p.current?.id===id&&p.playing){p.pause();return}p.playList(items,id?items.findIndex(t=>t.id===id):0)}
function enqueue(next=false){if(!offline)return;p.add(filtered.value.filter(r=>localSelected.value.includes(r.id)).map(localTrack),next);l.notify(next?'已添加为下一首':'已添加到队列末尾')}
const bulkActions=computed(()=>[...(offline?[{key:'next',label:'添加为下一首',icon:ListStart,disabled:!localSelected.value.length},{key:'queue',label:'添加到队列末尾',icon:ListPlus,disabled:!localSelected.value.length}]:[]),{key:'delete',label:`删除所选（${localSelected.value.length}）`,icon:Trash2,disabled:busy.value||!localSelected.value.length,danger:true}])
function bulkAction(key){if(!localSelected.value.length)return;if((key==='next'||key==='queue')&&offline)enqueue(key==='next');else if(key==='delete'&&!busy.value)requestDelete(localSelected.value)}
const lookup=inject(artistCreditLookupKey,null),liveCredits=shallowRef(new Map())
watch([visible,()=>l.revision],async ([rows,revision],_,onCleanup)=>{
 liveCredits.value=new Map();if(offline||!lookup)return
 let active=true;onCleanup(()=>active=false)
 const values=await Promise.all(rows.map(record=>lookup.read(record.id,revision)))
 if(active)liveCredits.value=new Map(values.filter(Boolean).map(item=>[item.id,item]))
},{immediate:true})
function albumTarget(record){
 const fresh=liveCredits.value.get(record.id)
 return fresh?.album_id===record.track.album_id?trackAlbumTarget(record.track,!offline):null
}
function navigationActions(record){
 const to=albumTarget(record),fresh=liveCredits.value.get(record.id)
 const track={...record.track,artist_links:fresh?.artist_links}
 return [...(to?[{key:'album',label:'转到专辑',icon:Disc3,to}]:[]),...trackArtistTargets(track,!offline).map(part=>({...part,icon:Users}))]
}
function rowActions(record){return [...(offline?[{key:'info',label:'曲目信息',icon:Info}]:navigationActions(record)),{key:'delete',label:'删除下载',icon:Trash2,disabled:busy.value,danger:true}]}
function rowAction(key,record){if(key==='info'&&offline)router.push({path:'/info',query:{id:record.id}});else if(key==='delete'&&!busy.value)requestDelete([record.id]);else{const target=navigationActions(record).find(item=>item.key===key);if(target)router.push(target.to)}}
function requestDelete(ids){deleteIds.value=[...ids]}
async function confirmDelete(){if(!deleteIds.value.length||deleting.value)return;deleting.value=true;error.value='';try{const ids=deleteIds.value;await remove(ids);downloads.removed(ids);if(offline)for(let i=p.queue.length-1;i>=0;i--)if(ids.includes(p.queue[i].id))p.remove(i);deleteIds.value=[];await refresh()}catch(e){error.value=e.message}finally{deleting.value=false}}
onMounted(refresh)
</script>
<template>
  <section class="view runtime-view downloads-view" id="downloads">
    <div class="section-head"><div><div class="eyebrow">DOWNLOAD</div><div class="track-heading-line"><h1>下载</h1><span class="track-heading-count">{{records.length}} 首</span></div><p>管理已缓存到浏览器的音乐</p></div></div>
    <div v-if="!offline" class="panel downloads-panel">
      <div class="downloads-task-heading"><div class="panel-title">下载进度</div><div class="downloads-task-actions"><button v-if="busy" class="btn" @click="downloads.cancelAll()">取消全部下载</button><button v-if="tasks.some(j=>!pendingJob(j))" class="btn" @click="downloads.clearFinished()">清除已结束任务</button></div></div>
      <DownloadTasks :jobs="tasks"/>
    </div>
    <div class="downloads-library">
      <div class="section-title"><div class="track-heading-line"><h2>已下载</h2><span class="track-heading-count">{{filtered.length}} 首 · {{fileSize(filteredBytes)}}</span><span v-if="filter.trim()" class="track-heading-count">（总计 {{fileSize(used)}}）</span></div></div>
      <div class="downloads-toolbar downloads-library-toolbar">
        <div class="downloads-search"><Search class="ic" aria-hidden="true"/><input v-model="filter" class="field search-field" type="search" placeholder="搜索本地音乐" aria-label="搜索本地音乐"></div>
        <div class="downloads-task-actions">
          <button v-if="offline" class="btn primary" :disabled="!filtered.length" @click="play()"><Play class="ic"/>播放全部</button>
          <UiActionMenu :items="bulkActions" label="批量操作" @select="bulkAction"/>
        </div>
      </div>
      <div class="table-wrap downloads-table">
        <table class="tracks">
          <thead><tr><th class="download-select"><UiCheckbox aria-label="选择本页" title="选择本页" :model-value="!!visible.length&&visible.every(r=>localSelected.includes(r.id))" @update:model-value="v=>visible.forEach(r=>selectLocal(r.id,v))"/></th><th>曲目</th><th class="download-spec hide-mobile">规格</th><th class="download-size hide-mobile">大小</th><th class="download-time hide-mobile">时长</th><th class="download-actions">操作</th></tr></thead>
          <tbody><tr v-for="record in visible" :key="record.id" :class="{'playing-row':offline&&p.current?.id===record.id,'download-selected':localSelected.includes(record.id)}">
            <td class="download-select"><UiCheckbox :aria-label="'选择 '+record.track.title" :model-value="localSelected.includes(record.id)" @update:model-value="selectLocal(record.id,$event)"/></td>
            <td><div class="track-title download-title"><Cover class="tiny" :cover="localTrack(record).cover" local/><div><strong :title="record.track.title">{{record.track.title}}</strong><small :title="record.track.artist+' · '+record.track.album"><ArtistCredit :track="record.track" live/> · <RouterLink v-if="albumTarget(record)" class="album-credit-link" :to="albumTarget(record)" @click.stop>{{record.track.album}}</RouterLink><template v-else>{{record.track.album}}</template></small><small class="download-mobile-spec">{{streamLabel(record.stream)}} · {{fileSize(record.bytes)}} · {{time(record.track.duration)}}</small></div></div></td>
            <td class="hide-mobile"><span class="pill">{{streamLabel(record.stream)}}</span></td><td class="hide-mobile">{{fileSize(record.bytes)}}</td><td class="hide-mobile">{{time(record.track.duration)}}</td>
            <td><div class="track-row-actions"><IconButton v-if="offline" :icon="p.current?.id===record.id&&p.playing?Pause:Play" :label="'播放 '+record.track.title" @click="play(record.id)"/><UiActionMenu :items="rowActions(record)" :label="record.track.title+' 更多操作'" @select="key=>rowAction(key,record)"/></div></td>
          </tr></tbody>
        </table>
        <p v-if="!visible.length" class="empty-state">暂无已下载曲目</p>
      </div>
      <div v-if="filtered.length>pageSize" class="downloads-toolbar downloads-pagination"><button class="btn" :disabled="localPage===0" @click="localPage--">上一页</button><span class="muted small">{{localPage+1}} / {{Math.ceil(filtered.length/pageSize)}}</span><button class="btn" :disabled="(localPage+1)*pageSize>=filtered.length" @click="localPage++">下一页</button></div>
    </div>
    <p v-if="readError" class="notice error-text downloads-error" role="alert">{{readError}}</p>
    <p v-if="error" class="notice error-text downloads-error" role="alert">{{error}}</p>
    <UiDialog :model-value="!!deleteIds.length" title="删除下载" description="删除本设备的下载文件。" :busy="deleting" @update:model-value="v=>{if(!v)deleteIds=[]}"><p>删除 {{deleteIds.length}} 首曲目？</p><template #footer><button class="btn" :disabled="deleting" @click="deleteIds=[]">取消</button><button class="btn primary" :disabled="deleting" @click="confirmDelete">删除</button></template></UiDialog>
  </section>
</template>
<style scoped>
.downloads-panel{padding:16px;margin:16px 0}.downloads-toolbar,.downloads-task-heading,.downloads-task-actions{display:flex;align-items:center;gap:8px;flex-wrap:wrap}.downloads-task-heading{justify-content:space-between}.downloads-library{margin:24px 0;min-width:0;container-type:inline-size}.downloads-library-toolbar{justify-content:space-between;margin:12px 0 16px}.downloads-search{position:relative;flex:1 1 180px;min-width:0}.downloads-search>.ic{position:absolute;left:12px;top:50%;transform:translateY(-50%);color:var(--muted);pointer-events:none}.downloads-search .field{width:100%;min-width:0;padding-left:36px}.downloads-table .tracks{table-layout:fixed;width:100%;min-width:0}.downloads-table .download-select{width:44px;text-align:center}.downloads-table .download-spec{width:110px}.downloads-table .download-size{width:105px}.downloads-table .download-time{width:68px}.downloads-table .download-actions{width:86px;text-align:right}.download-title{min-width:0}.download-title>.tiny{flex:none}.download-title>div{flex:1;min-width:0}.download-title .download-mobile-spec{display:none}.download-selected td{background:color-mix(in srgb,var(--accent) 8%,transparent)}.downloads-pagination{justify-content:flex-end;margin-top:12px}.downloads-error{white-space:pre-wrap;overflow-wrap:anywhere}
@container (max-width:540px){.downloads-table .hide-mobile{display:none}.download-title .download-mobile-spec{display:block}.downloads-table .download-select{width:38px}.downloads-table .download-actions{width:70px}.downloads-table th,.downloads-table td{padding:9px 6px}.downloads-library-toolbar .downloads-task-actions{justify-content:flex-end}.downloads-library-toolbar .downloads-search{flex-basis:100%}}
@media(max-width:740px){.downloads-panel{padding:12px}.downloads-table .hide-mobile{display:none}.download-title .download-mobile-spec{display:block}.downloads-table .download-title{gap:7px}.downloads-table .download-title>.tiny{display:block;width:32px;height:32px}.downloads-table .download-actions{width:70px}.downloads-library-toolbar{gap:10px}}
</style>
