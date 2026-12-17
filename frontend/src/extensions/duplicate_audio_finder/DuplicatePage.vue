<script setup>
import {ref,computed,watch,onMounted,onBeforeUnmount} from 'vue'
import {ID,scanContext} from './index.js'
import {useRoute} from 'vue-router'
import {dispatch} from '../dispatch.js'
import {api} from '../../core/http/api.js'
import {usePlayer} from '../../features/playback/player.js'
import {time} from '../../shared/format/media.js'
import UiSelect from '../../shared/ui/UiSelect.vue'
import UiCheckbox from '../../shared/ui/UiCheckbox.vue'
import UiTabs from '../../shared/ui/UiTabs.vue'
import UiProgress from '../../shared/ui/UiProgress.vue'
import UiSearchField from '../../shared/ui/UiSearchField.vue'
import UiPagination from '../../shared/ui/UiPagination.vue'
import DuplicateTrack from './DuplicateTrack.vue'
const context=scanContext(useRoute().query)
const player=usePlayer()
const labels={identity:'Artist + Title',isrc:'ISRC',streaminfo:'STREAMINFO MD5',pcm:'实时 PCM MD5',problems:'扫描问题'}
const states={running:'正在扫描',complete:'扫描完成',cancelled:'已停止 · 部分结果',failed:'扫描中断'}
const phases={index:'读取索引',streaminfo:'读取 STREAMINFO',pcm:'完整 PCM 解码',verify:'组内 PCM 验证'}
const summaries={equal:'相等',partial:'部分相等',different:'不等',incomplete:'未完整检查'}
const kinds=Object.keys(labels).filter(k=>k!=='problems')
const checks=ref(kinds.slice(0,3)),libraries=ref([]),pcmAvailable=ref(false),ready=ref(false)
const scoped=!!context.albumId||typeof context.path==='string'
const selectedScope=ref(scoped?'context':''),report=ref(null),kind=ref('identity'),keyword=ref(''),page=ref(1),error=ref(''),busy=ref(false),stopping=ref(false),playing=ref(false)
const running=computed(()=>report.value?.state==='running'),disabled=computed(()=>busy.value||running.value||!ready.value)
const options=computed(()=>[{value:'',label:'全部音乐库'},...(scoped?[{value:'context',label:context.albumId?'当前专辑':`当前目录 · ${context.path||'根目录'}`}]:[]),...libraries.value.map(l=>({value:l.id,label:l.name}))])
const names=computed(()=>Object.fromEntries(libraries.value.map(l=>[l.id,l.name])))
const scopeLabel=s=>s?.albumId?'指定专辑':typeof s?.path==='string'?`${names.value[s.library_id]||s.library_id} / ${s.path||'根目录'}`:s?.library_id?names.value[s.library_id]||s.library_id:'全部音乐库'
const tabs=computed(()=>[{id:'identity',label:'同名',n:report.value?.counts.identity.groups},{id:'isrc',label:'ISRC',n:report.value?.counts.isrc.groups},{id:'audio',label:'PCM MD5',options:['streaminfo','pcm'].map(k=>({value:k,label:`${labels[k]} (${report.value?.counts[k].groups||0})`}))},{id:'problems',label:'扫描问题',n:report.value?.problems}])
const pages=computed(()=>Math.max(1,Math.ceil((report.value?.result_total||0)/(report.value?.page_size||20))))
const selection=()=>selectedScope.value==='context'?{...context}:selectedScope.value?{library_id:selectedScope.value}:{}
function toggle(k,on){checks.value=kinds.filter(x=>x===k?on:checks.value.includes(x))}
let disposed=false,timer,request,serial=0
const params=()=>({scanId:report.value?.id,kind:kind.value,offset:(page.value-1)*(report.value?.page_size||20),q:keyword.value.trim()})
const cancelRemote=id=>dispatch(ID,'scan.cancel',{scanId:id}).catch(()=>{})
function interrupt(){clearTimeout(timer);request?.abort();serial++}
function schedule(){clearTimeout(timer);if(!disposed&&running.value&&!busy.value)timer=setTimeout(refresh,900)}
async function refresh(){
  if(disposed||busy.value)return
  interrupt();const token=serial,controller=request=new AbortController()
  try{
    const result=await dispatch(ID,'scan.current',params(),controller.signal)
    if(disposed||token!==serial)return
    if(result&&report.value&&result.id!==report.value.id){page.value=1}
    report.value=result;error.value='';if(!running.value)stopping.value=false
    if(page.value>pages.value){page.value=pages.value;await refresh();return}
  }catch(e){if(!disposed&&token===serial&&!controller.signal.aborted)error.value=e.message}
  finally{if(token===serial)schedule()}
}
async function action(name,extra={}){
  if(disposed||busy.value)return
  interrupt();busy.value=true;error.value=''
  try{
    const result=await dispatch(ID,name,{...params(),...extra})
    if(disposed){if(result?.state==='running')await cancelRemote(result.id);return}
    report.value=result
  }catch(e){if(!disposed)error.value=e.message}
  finally{busy.value=false;if(!disposed)schedule()}
}
async function start(){if(disabled.value||!checks.value.length)return;page.value=1;if(!checks.value.includes(kind.value))kind.value=checks.value[0];await action('scan.start',{selection:selection(),checks:checks.value,offset:0})}
async function verify(group){if(disabled.value||!pcmAvailable.value)return;await action('scan.verify',{groupId:group.id})}
async function stop(){if(!running.value||stopping.value)return;stopping.value=true;await action('scan.cancel');if(!running.value||error.value)stopping.value=false}
async function clear(){if(disabled.value)return;await action('scan.clear');page.value=1}
function changeKind(value){kind.value=value;page.value=1;refresh()}
function goPage(n){page.value=n;refresh()}
watch(keyword,()=>{page.value=1;refresh()})
async function play(id){
  if(playing.value)return;playing.value=true
  try{const t=await api('/tracks/'+encodeURIComponent(id));if(!disposed){if(!t.available)throw Error('曲目不可用');await player.playTrack([t])}}
  catch(e){if(!disposed)error.value=e.message}finally{playing.value=false}
}
async function initialize(){
  try{const data=await dispatch(ID,'scan.scopes');if(disposed)return;libraries.value=data.libraries;pcmAvailable.value=data.pcm_available;ready.value=true}
  catch(e){if(!disposed)error.value=e.message}
  if(!disposed&&ready.value)await refresh()
}
onMounted(initialize)
onBeforeUnmount(()=>{disposed=true;interrupt();if(running.value)cancelRemote(report.value.id)})
</script>
<template>
  <div class="duplicate-page">
    <section class="panel duplicate-controls">
      <div class="duplicate-scan-head">
        <div class="duplicate-scope">
          <label>扫描范围</label>
          <UiSelect v-model="selectedScope" :options="options" :disabled="disabled" aria-label="扫描范围"/>
          <small class="muted">仅比较范围内已索引的可用曲目</small>
        </div>
      </div>
      <div class="duplicate-checks">
        <div v-for="k in kinds" :key="k" class="duplicate-check" :class="{'checked':checks.includes(k)}">
          <UiCheckbox :model-value="checks.includes(k)" :disabled="disabled||(k==='pcm'&&!pcmAvailable)" @update:model-value="toggle(k,$event)">
            <span class="duplicate-check-name">{{labels[k]}}</span><small v-if="k==='pcm'">（完整解码）</small>
          </UiCheckbox>
        </div>
      </div>
      <div class="duplicate-controls-actions">
        <button v-if="running" class="btn" :disabled="stopping||busy" @click="stop">{{stopping?'正在停止…':'停止扫描'}}</button>
        <template v-else>
          <button v-if="report" class="btn" :disabled="disabled" @click="clear">清除结果</button>
          <button class="btn primary" :disabled="disabled||!checks.length" @click="start">{{busy?'处理中…':report?'重新扫描':'开始扫描'}}</button>
        </template>
      </div>
      <small class="muted duplicate-scan-note">{{ready&&!pcmAvailable?'实时 PCM 需要 FLAC CLI':'扫描结果仅保留在本次服务器会话中'}}</small>
    </section>
    <p v-if="error" class="error-text" role="alert">{{error}} <button v-if="!busy" class="btn" @click="ready?refresh():initialize()">重试</button></p>
    <template v-if="report">
      <section class="panel duplicate-progress" role="status">
        <div class="duplicate-progress-head">
          <div class="duplicate-progress-title"><i :class="report.state" aria-hidden="true"/><strong>{{states[report.state]}} · {{phases[report.phase]}}</strong></div>
          <span>{{report.processed}} / {{report.total}} · {{time(report.elapsed)}}</span>
        </div>
        <UiProgress :value="running&&!report.total?undefined:report.processed" :max="report.total||1" aria-label="扫描进度"/>
        <div class="duplicate-progress-foot muted"><small>{{scopeLabel(report.selection)}} · {{new Date(report.created*1000).toLocaleString()}}</small><small>{{running?(report.title||'正在准备…'):'本次索引快照 '+report.track_total+' 首'}}<template v-if="running"> · 离开页面将请求停止</template></small></div>
        <p v-if="report.error" class="error-text">{{report.error}}</p>
      </section>
      <section class="duplicate-results">
        <div class="duplicate-result-head">
          <UiTabs :items="tabs" :model-value="kind" id-prefix="duplicate" label="查重结果" :disabled="busy" @update:model-value="changeKind"/>
          <div class="duplicate-toolbar">
            <small class="muted" v-if="kind!=='problems'">{{report.counts[kind].groups}} 组 · {{report.counts[kind].tracks}} 首 · 已检查 {{report.checked[kind]}} / {{report.track_total}}<template v-if="kind==='pcm'"> · {{report.pcm_coverage==='full'?'全范围':report.pcm_coverage==='partial'?'部分范围':'未执行'}}</template></small>
            <small v-else class="muted">{{report.problems}} 首有检查问题</small>
            <UiSearchField v-model="keyword" class="duplicate-search" :input-attrs="{class:'field',type:'search',placeholder:'搜索曲名 / 艺术家 / 专辑 / 摘要','aria-label':'搜索查重结果',disabled:busy}"/>
          </div>
        </div>
        <div :id="'duplicate-panel-'+kind" class="duplicate-list" role="tabpanel" :aria-label="labels[kind]">
          <template v-if="report.kind===kind">
            <div v-if="!report.items.length" class="empty-state">{{running?'等待检查结果…':kind==='problems'?'没有检查问题':report.checked[kind]===0?'尚未执行该项检查':'没有匹配组'}}</div>
            <div v-else-if="kind==='problems'" class="panel duplicate-problems"><DuplicateTrack v-for="row in report.items" :key="row.track.id" :row="row" :library-name="names[row.track.library_id]" @play="play"/></div>
            <details v-else v-for="g in report.items" :key="g.id" class="panel duplicate-group">
              <summary class="duplicate-group-head">
                <span class="duplicate-group-chevron" aria-hidden="true"/>
                <div class="duplicate-group-title"><strong>{{g.members[0].track.artist}} — {{g.members[0].track.title}}</strong><small v-if="kind==='isrc'" class="mono">{{g.key[0]}}</small><small v-else-if="kind!=='identity'" class="mono">{{g.key[0]}} · {{g.key[1]}} Hz / {{g.key[2]}} bit / {{g.key[3]}} ch</small></div>
                <span class="duplicate-member-count">{{g.members.length}} 首</span>
                <div class="duplicate-summary"><span v-for="k in kinds" :key="k" class="duplicate-match"><small>{{labels[k]}}</small><b :data-match="g.summary[k]"><i aria-hidden="true"/>{{summaries[g.summary[k]]}}</b></span></div>
              </summary>
              <div class="duplicate-members"><DuplicateTrack v-for="row in g.members" :key="row.track.id" :row="row" :library-name="names[row.track.library_id]" @play="play"/></div>
              <div class="duplicate-group-footer"><button class="btn" :disabled="disabled||!pcmAvailable||!g.members.some(r=>r.track.codec==='FLAC'&&!r.stale)" @click="verify(g)">实时 PCM 比较</button></div>
            </details>
            <div class="duplicate-pagination" v-if="pages>1"><span class="muted">共 {{report.result_total}} {{kind==='problems'?'首':'组'}}</span><UiPagination :page="page" :pages="pages" :disabled="busy" numbered @change="goPage"/></div>
          </template><p v-else class="muted">正在读取结果…</p>
        </div>
      </section>
    </template>
    <p v-else-if="ready&&!busy" class="empty-state">选择检查项后开始扫描。</p>
  </div>
</template>
<style scoped>
.duplicate-page{display:grid;gap:16px;min-width:0;container-type:inline-size}.duplicate-results{display:grid;gap:10px;min-width:0}
.duplicate-controls{padding:16px;display:grid;grid-template-columns:minmax(0,1fr) auto;gap:13px}.duplicate-scan-head{grid-column:1;grid-row:1;min-width:0}.duplicate-scope{display:grid;gap:5px;min-width:0;flex:1;max-width:380px}.duplicate-scope>label{font-size:12px;font-weight:600}.duplicate-scope small,.duplicate-scan-note{font-size:11px;line-height:1.5}.duplicate-controls-actions{grid-column:2;grid-row:1;display:flex;gap:8px;align-items:center;justify-content:flex-end;min-width:0}.duplicate-controls-actions .primary{min-width:100px}
.duplicate-scan-note{grid-column:1/-1}.duplicate-checks{grid-column:1/-1;display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px}.duplicate-check{border:1px solid var(--line);border-radius:7px;background:var(--surface);min-width:0}.duplicate-check.checked{border-color:color-mix(in srgb,var(--accent) 45%,var(--line));background:color-mix(in srgb,var(--accent) 5%,var(--surface))}.duplicate-check :deep(.ui-checkbox){display:flex;align-items:center;padding:8px 10px;gap:8px;min-height:48px;min-width:0;width:100%}.duplicate-check :deep(.ui-checkbox-label){display:grid;gap:3px;line-height:1.3;white-space:normal;min-width:0;font-size:12px}.duplicate-check-name{font-weight:550;overflow-wrap:anywhere}.duplicate-check small{color:var(--muted);font-size:10px}
.duplicate-progress{padding:12px 16px;display:grid;gap:8px}.duplicate-progress-head,.duplicate-progress-foot,.duplicate-toolbar,.duplicate-pagination{display:flex;justify-content:space-between;align-items:center;gap:8px 12px;flex-wrap:wrap;min-width:0}.duplicate-progress-title{display:flex;align-items:center;gap:8px;font-size:13px;min-width:0}.duplicate-progress-title i{width:7px;height:7px;border-radius:50%;background:var(--muted);flex:none}.duplicate-progress-title i.complete{background:var(--green)}.duplicate-progress-title i.running{background:var(--accent)}.duplicate-progress-title i.failed{background:#c34d47}.duplicate-progress-head>span{font-size:12px;font-variant-numeric:tabular-nums;white-space:nowrap}.duplicate-progress :deep(progress){display:block;height:5px;border:0;border-radius:4px;overflow:hidden}.duplicate-progress :deep(progress[value]){appearance:none;background:var(--surface2)}.duplicate-progress :deep(progress[value]::-webkit-progress-bar){background:var(--surface2)}.duplicate-progress :deep(progress[value]::-webkit-progress-value){background:var(--accent);border-radius:4px}.duplicate-progress :deep(progress[value]::-moz-progress-bar){background:var(--accent);border-radius:4px}.duplicate-progress-foot small{font-size:11px;overflow-wrap:anywhere}
.duplicate-result-head{min-width:0;display:grid;gap:10px}.duplicate-result-head :deep(.ui-tabs){border-bottom:1px solid var(--line)}.duplicate-toolbar>small{font-size:12px;font-variant-numeric:tabular-nums}.duplicate-search{display:flex;align-items:center;gap:8px;flex:0 1 310px;min-width:0;color:var(--muted)}.duplicate-search :deep(input){min-width:0;flex:1;width:100%}.duplicate-search :deep(.ic){width:16px;height:16px}.duplicate-list{display:grid;gap:8px;min-width:0}
.duplicate-group,.duplicate-problems{padding:0;min-width:0;overflow:hidden}.duplicate-group-head{display:grid;grid-template-columns:12px minmax(0,1fr) auto;align-items:center;gap:9px 10px;padding:12px 14px;cursor:pointer;list-style:none;min-width:0}.duplicate-group-head::-webkit-details-marker{display:none}.duplicate-group-head:hover{background:color-mix(in srgb,var(--accent) 3%,var(--surface))}.duplicate-group-chevron{width:7px;height:7px;border-right:1.5px solid var(--muted);border-bottom:1.5px solid var(--muted);transform:rotate(-45deg);justify-self:center}.duplicate-group[open] .duplicate-group-chevron{transform:rotate(45deg)}.duplicate-group-title{min-width:0;display:grid;gap:3px;overflow-wrap:anywhere}.duplicate-group-title strong{font-size:14px;font-weight:620;line-height:1.35}.duplicate-group-title small{color:var(--muted);font-size:11px;overflow-wrap:anywhere}.duplicate-member-count{font-size:12px;color:var(--muted);font-variant-numeric:tabular-nums;white-space:nowrap}.duplicate-summary{grid-column:2/-1;display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:7px 12px;min-width:0}.duplicate-match{display:grid;gap:3px;min-width:0;line-height:1.35}.duplicate-match small{color:var(--muted);font-size:10px;overflow-wrap:anywhere}.duplicate-match b{display:flex;align-items:center;gap:5px;color:var(--muted);font-size:12px;font-weight:500}.duplicate-match b i{width:6px;height:6px;border-radius:50%;background:currentColor;flex:none}.duplicate-match b[data-match=equal]{color:var(--green)}.duplicate-match b[data-match=different]{color:var(--text)}.duplicate-match b[data-match=partial]{color:var(--accent)}.duplicate-match b[data-match=incomplete] i{background:transparent;border:1px solid currentColor}
.duplicate-members{border-top:1px solid var(--line)}.duplicate-group-footer{display:flex;justify-content:flex-end;border-top:1px solid var(--line);padding:9px 14px;background:color-mix(in srgb,var(--surface2) 24%,var(--surface))}.duplicate-pagination{padding:8px 0}.duplicate-pagination>div{display:flex;align-items:center;gap:5px;flex-wrap:wrap}
@container(max-width:600px){.duplicate-checks{grid-template-columns:repeat(2,minmax(0,1fr))}.duplicate-controls{padding:12px;grid-template-columns:minmax(0,1fr);gap:10px}.duplicate-progress{padding:11px 12px}.duplicate-scan-head{grid-row:auto}.duplicate-scope{max-width:none}.duplicate-controls-actions{grid-column:1;grid-row:auto;justify-content:flex-end}.duplicate-toolbar{align-items:stretch}.duplicate-search{flex:1 1 100%}.duplicate-group-head{padding:11px 10px;gap:8px}.duplicate-summary{grid-template-columns:repeat(2,minmax(0,1fr));gap:7px 10px}.duplicate-group-footer{padding:8px 10px}}
@container(min-width:820px){.duplicate-group-head{grid-template-columns:12px minmax(0,1.1fr) minmax(0,1.9fr) auto;gap:12px}.duplicate-summary{grid-column:3;grid-row:1}.duplicate-member-count{grid-column:4;grid-row:1}.duplicate-group-title{grid-column:2;grid-row:1}}
</style>
