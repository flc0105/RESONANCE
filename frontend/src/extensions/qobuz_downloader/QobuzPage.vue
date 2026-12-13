<script setup>
import {ID} from './index.js'
import {ref,computed,onMounted,onBeforeUnmount,inject} from 'vue'
import {SettingsAction} from '../extension-contracts.js'
import {Settings,Download,Disc3,Pause,Play,FolderOpen,RefreshCw,Search,CheckCircle2,ChevronDown,Plus} from 'lucide-vue-next'
import {useRouter} from 'vue-router'
import {dispatch} from '../dispatch.js'
import {time} from '../../shared/format/media.js'
import {folderSize} from '../../features/folders/folder-data.js'
import {useLibrary} from '../../features/library/library.js'
import UiSelect from '../../shared/ui/UiSelect.vue'
import UiCheckbox from '../../shared/ui/UiCheckbox.vue'
import QobuzSettings from '../shared/catalog/providers/qobuz/Settings.vue'
import QobuzPublish from './QobuzPublish.vue'
import UiStepper from '../../shared/ui/UiStepper.vue'
import {activeStates,writeStates,publishStates,stepFor,queueRows} from './workspace.js'
const l=useLibrary(),router=useRouter(),controller=new AbortController()
const headerActions=inject('extensionPageActions')
const call=(action,params={},signal=controller.signal)=>dispatch(ID,action,params,signal)
const focusId=ref(null),othersOpen=ref(false),historyOpen=ref(false),target=ref(''),preview=ref(null),selected=ref([]),format=ref(27),settingsOpen=ref(false),config=ref(null),busy=ref(false),error=ref(''),taskError=ref(''),pollError=ref(''),jobs=ref([]),taskBusy=ref(''),loadingJobs=ref(true)
const viewedStep=ref(null),drafts=ref({}),submitting=ref(false)
let pollTimer=null,requestGeneration=0
const qualityOptions=[{value:27,label:'Format 27 · Hi-Res FLAC'},{value:7,label:'Format 7 · Hi-Res FLAC'},{value:6,label:'Format 6 · 16 bit FLAC'}]
const availableTracks=computed(()=>preview.value?.tracks.filter(t=>t.streamable)||[])
const selectedAll=computed(()=>availableTracks.value.length>0&&selected.value.length===availableTracks.value.length)
const ready=computed(()=>config.value?.app_id&&config.value?.has_secret&&config.value?.has_token)
const running=computed(()=>jobs.value.filter(j=>activeStates.includes(j.state)).length)
const job=computed(()=>jobs.value.find(j=>j.id===focusId.value&&j.tracks)||null)
const others=computed(()=>jobs.value.filter(j=>j.id!==focusId.value&&j.state!=='completed'))
const history=computed(()=>jobs.value.filter(j=>j.id!==focusId.value&&j.state==='completed'))
const taskGroups=computed(()=>[
  {id:'others',label:'其他下载任务',items:others.value,open:othersOpen.value},
  {id:'history',label:'历史记录',items:history.value,open:historyOpen.value}
].filter(g=>g.items.length))
const step=computed(()=>stepFor(job.value))
const view=computed(()=>Math.min(viewedStep.value??step.value,step.value))
const isNew=computed(()=>focusId.value==='')
const rows=computed(()=>queueRows(view.value===1&&step.value>1?{...job.value,state:'awaiting',progress:null}:job.value))
const shownCompleted=computed(()=>view.value===1&&step.value>1?job.value.tracks.filter(t=>t.actual).length:job.value?.completed??0)
const writing=computed(()=>view.value===2&&publishStates.includes(job.value?.state))
const canNavigate=computed(()=>!busy.value&&!submitting.value&&!taskBusy.value)
function selectStep(i){if(canNavigate.value&&job.value&&Number.isInteger(i)&&i>=0&&i<=step.value)viewedStep.value=i===step.value?null:i}
function saveDraft(id,draft){drafts.value[id]=draft}
function setSubmitting(value){submitting.value=value}
const writeReady=computed(()=>writeStates.includes(job.value?.state))
const states={queued:'等待下载',downloading:'下载中',pausing:'暂停中',paused:'已暂停',download_failed:'下载失败',awaiting:'待写入标签',publish_queued:'等待写入',publishing:'处理中',publish_failed:'写入失败',completed:'已完成'}
const stages={metadata:'Metadata',audio:'Audio',confirm:'等待确认',tag:'Tag',rename:'Rename',done:'完成'}
function toggle(id,enabled){selected.value=enabled?[...new Set([...selected.value,id])]:selected.value.filter(v=>v!==id)}
function toggleAll(enabled){selected.value=enabled?availableTracks.value.map(t=>t.id):[]}
function invalidate(){requestGeneration++;preview.value=null;selected.value=[];busy.value=false}
async function lookup(){
  if(!isNew.value||busy.value||!target.value.trim())return
  const n=++requestGeneration;busy.value=true;error.value='';preview.value=null;selected.value=[]
  try{const data=await call('album.preview',{target:target.value});if(n===requestGeneration&&!controller.signal.aborted){preview.value=data;selected.value=data.tracks.filter(t=>t.streamable).map(t=>t.id)}}
  catch(e){if(n===requestGeneration&&!controller.signal.aborted)error.value=e.message}
  finally{if(n===requestGeneration&&!controller.signal.aborted)busy.value=false}
}
async function start(){
  if(!preview.value||busy.value||!ready.value||!selected.value.length||!preview.value.album.streamable)return
  busy.value=true;error.value=''
  try{const data=await call('task.start',{previewId:preview.value.previewId,trackIds:selected.value,formatId:format.value});if(!controller.signal.aborted){focusId.value=data.id;viewedStep.value=null;preview.value=null;await refreshTasks()}}
  catch(e){if(!controller.signal.aborted)error.value=e.message}finally{if(!controller.signal.aborted)busy.value=false}
}
let taskSeq=0
async function refreshTasks(){
  if(controller.signal.aborted)return
  clearTimeout(pollTimer);pollTimer=null
  const n=++taskSeq,requested=focusId.value
  try{const data=await call('task.list',{taskId:focusId.value});if(n===taskSeq&&!controller.signal.aborted){jobs.value=data;if(requested===null&&focusId.value===null)focusId.value=data.find(j=>j.state!=='completed'&&j.tracks)?.id||'';pollError.value=''}}
  catch(e){if(n===taskSeq&&!controller.signal.aborted)pollError.value=e.message}
  finally{if(n===taskSeq&&!controller.signal.aborted){
    loadingJobs.value=false
    if(running.value)pollTimer=setTimeout(refreshTasks,1000)
  }}
}
function selectTask(id){if(!canNavigate.value||id===focusId.value)return;invalidate();error.value='';taskError.value='';focusId.value=id;viewedStep.value=null;return refreshTasks()}
function newTask(){if(!canNavigate.value)return;invalidate();focusId.value='';viewedStep.value=null;target.value='';format.value=27;error.value='';taskError.value='';return refreshTasks()}
function toggleGroup(id){const open=id==='history'?historyOpen:othersOpen;open.value=!open.value;if(open.value)return refreshTasks()}
async function taskAction(job,action){
  if(taskBusy.value)return
  taskBusy.value=job.id;taskError.value=''
  try{await call(action,{taskId:job.id});if(!controller.signal.aborted)await refreshTasks()}
  catch(e){if(!controller.signal.aborted)taskError.value=e.message}finally{if(!controller.signal.aborted)taskBusy.value=''}
}
function progress(job){return job.total?Math.min(100,100*shownCompleted.value/job.total):0}
function currentPercent(p){return p?.total?Math.min(100,100*p.bytes/p.total):0}
function settingsSaved(data){config.value=data;if(isNew.value)invalidate()}
async function openDirectory(job){try{const data=await call('task.detail',{taskId:job.id});if(!controller.signal.aborted&&data.plan)router.push({path:'/folders',query:{root:data.plan.rootId,path:[data.plan.rel,data.plan.folder].filter(Boolean).join('/')}})}catch(e){if(!controller.signal.aborted)taskError.value=e.message}}
async function scan(){const selected=job.value;if(!selected||l.scan.running)return;try{const data=await call('task.detail',{taskId:selected.id});if(controller.signal.aborted)return;if(!data.plan)throw Error('找不到写入目录');await l.start(false,{root:data.plan.rootId,folder:[data.plan.rel,data.plan.folder].filter(Boolean).join('/')})}catch(e){if(!controller.signal.aborted)l.fail(e)}}
onMounted(async()=>{
  refreshTasks()
  try{const data=await call(SettingsAction.GET);if(!controller.signal.aborted){config.value=data;if(!ready.value)settingsOpen.value=true}}
  catch(e){if(!controller.signal.aborted)error.value=e.message}
})
onBeforeUnmount(()=>{controller.abort();clearTimeout(pollTimer)})
</script>
<template>
  <div class="qd-page">
    <Teleport v-if="headerActions" :to="headerActions"><div class="qd-header-actions"><button v-if="focusId" class="btn" title="新建任务" aria-label="新建任务" :disabled="!canNavigate" @click="newTask"><Plus class="ic"/><span class="qd-new-label">新建任务</span></button><button class="icon-btn" title="设置" aria-label="设置" :disabled="!canNavigate" @click="settingsOpen=true"><Settings class="ic"/></button></div></Teleport>
    <section class="panel qd-panel">
      <UiStepper :steps="['获取专辑','下载','写入','完成']" :current="step" :view="view" navigable :disabled="!canNavigate||!job" @select="selectStep"/>
      <form v-if="isNew" class="qd-input-row" @submit.prevent="lookup"><input v-model="target" class="field" aria-label="Qobuz 专辑 URL 或 ID" placeholder="Qobuz 专辑 URL / Album ID" :disabled="busy" @input="invalidate"/><button class="btn" :disabled="busy||!target.trim()||!config?.app_id||!config?.has_token"><Search class="ic"/>{{busy?'正在处理…':'获取专辑'}}</button></form>
      <p v-if="error||taskError||pollError" class="error-text" role="alert">{{error||taskError||pollError}}</p>
      <template v-if="isNew&&preview">
        <div class="qd-album"><div class="qd-cover"><img v-if="preview.album.cover" :src="preview.album.cover" alt="" referrerpolicy="no-referrer" @error="preview.album.cover=''"/><Disc3 v-else class="ic"/></div><div class="qd-album-copy"><h2>{{preview.album.title}}</h2><strong>{{preview.album.artist}}</strong><span class="muted small">{{preview.album.date}} · {{preview.tracks.length}} 首 · {{time(preview.album.duration)}}<template v-if="preview.album.language"> · {{preview.album.language}}</template></span><span v-if="preview.album.bits&&preview.album.rate" class="qd-quality">最高可用 FLAC {{preview.album.bits}} / {{preview.album.rate}}</span><span v-if="!preview.album.streamable" class="muted small">当前不可下载</span></div></div>
        <div class="qd-track-head"><UiCheckbox :model-value="selectedAll" :disabled="busy||!availableTracks.length||!preview.album.streamable" @update:model-value="toggleAll">全部曲目</UiCheckbox><span class="muted small">{{selected.length}} / {{preview.tracks.length}} 首</span></div>
        <div class="qd-tracks qd-scroll"><div v-for="t in preview.tracks" :key="t.id" class="qd-track"><UiCheckbox :model-value="selected.includes(t.id)" :disabled="busy||!t.streamable||!preview.album.streamable" :aria-label="t.title" @update:model-value="toggle(t.id,$event)"/><span class="muted qd-track-no">{{t.subdir?t.disc+'-':''}}{{String(t.no).padStart(2,'0')}}</span><span class="qd-track-title">{{t.title}}<small v-if="!t.streamable" class="muted"> · 不可用</small></span><span class="muted small">{{time(t.duration)}}</span></div></div>

        <div class="qd-controls"><label>下载质量<UiSelect v-model="format" :options="qualityOptions" :disabled="busy"/></label><button class="btn primary" :disabled="busy||!ready||!selected.length||!preview.album.streamable" @click="start"><Download class="ic"/>开始下载</button></div>
      </template>
      <template v-else-if="job">
        <div class="qd-album"><div class="qd-cover"><img v-if="job.album.cover" :src="job.album.cover" alt="" referrerpolicy="no-referrer" @error="job.album.cover=''"/><Disc3 v-else class="ic"/></div><div class="qd-album-copy"><h2>{{job.album.title}}</h2><strong>{{job.album.artist}}</strong><span class="muted small">{{job.album.date}} · {{job.total}} 首 · Format {{job.formatId}}<template v-if="job.album.language"> · {{job.album.language}}</template></span></div><span class="qd-state" :class="{success:job.state==='completed',active:activeStates.includes(job.state),failed:job.state.endsWith('failed')}">{{states[job.state]||job.state}}</span></div>
        <p v-if="job.error" class="error-text" role="status">{{job.error}}</p>
        <div v-if="view===0" class="qd-tracks qd-scroll"><div v-for="t in job.tracks" :key="t.id" class="qd-track"><CheckCircle2 class="ic"/><span class="muted qd-track-no">{{t.subdir?t.disc+'-':''}}{{String(t.no).padStart(2,'0')}}</span><span class="qd-track-title">{{t.title}}</span><span class="muted small">{{time(t.duration)}}</span></div></div>
        <QobuzPublish v-else-if="view===2&&writeReady" :key="job.id" :job="job" :draft="drafts[job.id]" @draft="saveDraft" @submitting="setSubmitting" @published="refreshTasks"/>
        <template v-else>
          <div v-if="view===1||writing" class="qd-progress"><div class="qd-progress-line"><span class="muted small">{{view===1?'下载进度':stages[job.stage]||job.stage}}</span><strong>{{shownCompleted}} / {{job.total}}</strong></div><div class="qd-bar" role="progressbar" :aria-valuenow="Math.round(progress(job))" aria-valuemin="0" aria-valuemax="100"><i :style="{width:progress(job)+'%'}"/></div></div>
          <div class="qd-tracks qd-scroll"><div v-for="t in rows" :key="t.id" class="qd-track" :class="{'active-row':t.status==='active'}"><span class="muted qd-track-no">{{t.subdir?t.disc+'-':''}}{{String(t.no).padStart(2,'0')}}</span><div class="qd-track-title"><span>{{view>=2?t.filename+'.flac':t.title}}</span><template v-if="t.progress"><div v-if="t.progress.total" class="qd-bar thin"><i :style="{width:currentPercent(t.progress)+'%'}"/></div><div v-if="t.progress.total" class="qd-progress-line muted small"><span>{{folderSize(t.progress.bytes)}} / {{folderSize(t.progress.total)}}</span><span>{{folderSize(t.progress.speed)}}/s<template v-if="t.progress.eta!==null"> · {{time(t.progress.eta)}}</template></span></div></template></div><span v-if="t.actual&&t.status==='done'" class="muted small">{{t.actual.bits}} / {{t.actual.rate/1000}} · {{folderSize(t.actual.size)}}</span><span class="qd-track-status" :class="t.status"><CheckCircle2 v-if="t.status==='done'" class="ic"/>{{t.status==='done'?'完成':t.status==='active'?(t.progress?.total?Math.round(currentPercent(t.progress))+'%':writing?'处理中':'下载中'):writing?'待写入':'待下载'}}</span></div></div>
          <p v-if="view>=2&&job.destination" class="muted small qd-target">{{job.destination}}</p>
          <div v-if="(view===1&&['queued','downloading','paused','download_failed'].includes(job.state))||writing||view===3" class="qd-action-line"><button v-if="view===1&&['queued','downloading'].includes(job.state)" class="btn" :disabled="!!taskBusy" @click="taskAction(job,'task.pause')"><Pause class="ic"/>暂停</button><button v-if="view===1&&['paused','download_failed'].includes(job.state)" class="btn" :disabled="!!taskBusy" @click="taskAction(job,'task.resume')"><Play class="ic"/>{{job.state==='paused'?'继续':'重试'}}</button><button v-if="writing" class="btn" :disabled="!!taskBusy" @click="taskAction(job,'task.pause')">取消写入</button><template v-if="view===3&&job.state==='completed'"><button class="btn" @click="openDirectory(job)"><FolderOpen class="ic"/>打开目录</button><button class="btn" :disabled="l.scan.running" @click="scan"><RefreshCw class="ic"/>刷新曲库</button></template></div>
        </template>
      </template>
      <button v-else-if="!isNew&&pollError" class="btn" @click="refreshTasks"><RefreshCw class="ic"/>重试</button><p v-else-if="loadingJobs||busy||!isNew" class="muted small" role="status">正在加载…</p><p v-else-if="!error" class="muted small qd-hint">输入专辑链接或 ID</p>
    </section>
    <section v-for="group in taskGroups" :key="group.id" class="qd-history"><button class="plain-button qd-history-toggle" :aria-expanded="group.open" @click="toggleGroup(group.id)"><ChevronDown class="ic" :style="{transform:group.open?'none':'rotate(-90deg)'}"/><span>{{group.label}}</span><small class="muted">{{group.items.length}}</small></button><div v-if="group.open" class="qd-history-list qd-scroll"><button v-for="item in group.items" :key="item.id" class="plain-button qd-history-row" :disabled="!canNavigate" @click="selectTask(item.id)"><span>{{item.album.title}} <small class="muted">· {{item.album.artist}}</small></span><span class="muted small">{{states[item.state]}}<template v-if="['downloading','publishing','pausing'].includes(item.state)"> · {{item.completed}} / {{item.total}}</template></span></button></div></section>
    <QobuzSettings v-if="settingsOpen" :request="call" :target="target" @close="settingsOpen=false" @saved="settingsSaved"/>
  </div>
</template>
<style scoped>
.qd-page{display:grid;gap:12px;min-width:0}.qd-panel{display:grid;gap:14px;min-width:0}.qd-header-actions{display:flex;align-items:center;gap:8px}.qd-header-actions .btn{white-space:nowrap}.qd-header-actions .icon-btn{width:34px;height:34px}
.qd-input-row{display:flex;gap:8px;align-items:center}.qd-input-row .field{flex:1;min-width:0}.qd-input-row .btn{flex:none}
.qd-album{display:flex;align-items:center;gap:12px;padding:4px 0;min-width:0}.qd-cover{width:72px;aspect-ratio:1;border-radius:9px;background:var(--surface2);display:grid;place-items:center;flex:none;overflow:hidden}.qd-cover img{width:100%;height:100%;object-fit:cover}.qd-cover .ic{width:32px;height:32px;color:var(--muted)}.qd-album-copy{display:grid;gap:4px;flex:1;min-width:0;overflow-wrap:anywhere}.qd-album-copy h2{font-size:19px;margin:0;line-height:1.3}.qd-quality{font-size:12px;color:var(--accent)}
.qd-track-head{display:flex;justify-content:space-between;align-items:center;border-top:1px solid var(--line);padding-top:10px}.qd-tracks{max-height:min(280px,40dvh);min-width:0;border:1px solid var(--line);border-radius:8px;padding:3px}.qd-track{display:flex;align-items:center;gap:10px;padding:9px 8px;border-bottom:1px solid var(--line);min-width:0}.qd-track:last-child{border-bottom:0}.qd-track-no{min-width:26px;font-size:12px;font-variant-numeric:tabular-nums}.qd-track-title{flex:1;min-width:0;overflow-wrap:anywhere}.qd-track>.small{max-width:28%;overflow-wrap:anywhere;text-align:right}.qd-track.active-row{background:var(--surface2);border-radius:7px;align-items:flex-start}.qd-track.active-row .qd-track-no{padding-top:2px}.qd-track-title .qd-bar{margin:6px 0}.qd-track-status{font-size:12px;white-space:nowrap;flex:none;display:flex;align-items:center;gap:5px;color:var(--muted)}.qd-track-status.done{color:var(--green)}.qd-track-status.active{color:var(--accent)}.qd-track-status .ic{width:14px;height:14px}
.qd-controls{display:flex;align-items:end;justify-content:space-between;gap:12px;flex-wrap:wrap;border-top:1px solid var(--line);padding-top:12px}.qd-controls label{display:grid;gap:6px;font-size:13px;flex:1;max-width:300px;min-width:min(100%,180px)}.qd-hint,.qd-panel p{margin:0}.qd-state{flex:none;font-size:12px;border-radius:5px;padding:4px 7px;background:var(--surface2);color:var(--muted)}.qd-state.success{color:var(--green)}.qd-state.active{color:var(--accent)}.qd-state.failed{color:var(--red)}
.qd-progress{display:grid;gap:7px;min-width:0}.qd-progress-line{display:flex;align-items:center;justify-content:space-between;gap:8px;min-width:0;overflow-wrap:anywhere}.qd-progress-line strong{min-width:0}.qd-progress-line>span:last-child{flex:none}.qd-bar{height:12px;border-radius:5.75px;overflow:hidden;background:var(--surface2)}.qd-bar i{display:block;height:100%;background:var(--accent);border-radius:inherit;transition:width .2s}.qd-bar.thin{height:6px;background:var(--line2)}.qd-target{overflow-wrap:anywhere}
.qd-history{display:grid;gap:8px}.qd-history-toggle{display:flex;align-items:center;gap:7px;width:100%;padding:8px 0!important}.qd-history-toggle span{flex:1}.qd-history-list{max-height:180px}.qd-history-row{display:flex;align-items:center;gap:8px;width:100%;padding:9px!important;border-bottom:1px solid var(--line)!important}.qd-history-row:hover{background:var(--surface2);border-radius:6px}.qd-history-row>span:first-child{flex:1;min-width:0;overflow-wrap:anywhere}.qd-action-line{display:flex;align-items:center;justify-content:flex-end;gap:8px;flex-wrap:wrap}
@media(max-width:740px){.qd-album{gap:10px}.qd-cover{width:54px}.qd-album-copy h2{font-size:16px}.qd-input-row .btn{padding:0 7px;font-size:12px}.qd-input-row .btn .ic{display:none}.qd-state{font-size:10px}.qd-progress-line{gap:6px;flex-wrap:wrap}.qd-track{gap:6px;padding:8px 3px}.qd-track-no{min-width:22px}.qd-track-status{font-size:10px}.qd-panel{gap:12px}.qd-controls label{max-width:none}.qd-controls>.btn{margin-left:auto}}
@media(max-width:520px){.qd-header-actions{gap:4px}.qd-header-actions .btn{width:34px;padding:0}.qd-new-label{display:none}}
@media(prefers-reduced-motion:reduce){.qd-bar i{transition:none}}
</style>
<style>
.qd-page .qd-scroll{overflow:auto;overscroll-behavior:contain;scrollbar-width:thin;scrollbar-color:color-mix(in srgb,var(--muted) 35%,transparent) transparent}.qd-page .qd-scroll::-webkit-scrollbar{width:6px;height:6px}.qd-page .qd-scroll::-webkit-scrollbar-track{background:transparent}.qd-page .qd-scroll::-webkit-scrollbar-thumb{background:color-mix(in srgb,var(--muted) 35%,transparent);border-radius:999px}
</style>
