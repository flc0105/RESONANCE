<script setup>
import {ref,computed,watch,onBeforeUnmount} from 'vue'
import {ShieldCheck,AlertTriangle,CheckCircle2,Clock,FileAudio,StopCircle,Search} from 'lucide-vue-next'
import {time} from '../../shared/format/media.js'
import {dispatch} from '../dispatch.js'
const props=defineProps({context:{type:Object,required:true},extensionId:{type:String,required:true},intro:{type:String,required:true},checks:{type:Array,required:true},labels:{type:Object,default:()=>({})}})
const report=ref(null),error=ref(''),busy=ref(false),stopping=ref(false),filter=ref('problems'),offset=ref(0),keyword=ref(''),filtering=ref(false)
let disposed=false,timer,scanId,requestId=0,controller
const running=computed(()=>report.value?.state==='running')
const percent=computed(()=>report.value?.total?Math.round(100*report.value.processed/report.value.total):0)
const pageSize=50
const currentPage=computed(()=>Math.floor(offset.value/pageSize)+1)
const pageCount=computed(()=>Math.max(1,Math.ceil((report.value?.result_total||0)/pageSize)))
const pageNumbers=computed(()=>{
  const last=pageCount.value,now=currentPage.value
  const numbers=[...new Set([1,last,...[now-1,now,now+1].filter(n=>n>0&&n<=last)])].sort((a,b)=>a-b)
  return numbers.flatMap((n,i)=>i&&n-numbers[i-1]>1?[`gap-${n}`,n]:[n])
})
const statusLabels={passed:'通过',failed:'失败',warning:'待确认',skipped:'跳过',unknown:'未确认',not_applicable:'—',...props.labels}
const stateLabels={running:'正在检查',complete:'检查完成',cancelled:'已停止',failed:'检查中断'}
const tiles=[{key:'passed',label:'通过',icon:CheckCircle2},{key:'failed',label:'失败',icon:AlertTriangle},{key:'warning',label:'待确认',icon:Clock},{key:'skipped',label:'跳过',icon:FileAudio}]
const extensionId=props.extensionId
function cancelRemote(id){return dispatch(extensionId,'scan.cancel',{scanId:id}).catch(()=>{})}
async function refresh(){
  clearTimeout(timer);controller?.abort();const serial=++requestId
  const request=controller=new AbortController()
  try{
    const data=await dispatch(extensionId,'scan.report',{scanId,filter:filter.value,offset:offset.value,q:keyword.value.trim()},request.signal)
    if(disposed||serial!==requestId)return
    report.value=data;error.value='';if(data.state!=='running')stopping.value=false
  }catch(e){if(!disposed&&serial===requestId&&!request.signal.aborted){error.value=e.message;if(e.status===404&&report.value)report.value={...report.value,state:'failed'}}}
  finally{if(!disposed&&serial===requestId){filtering.value=false;if(running.value)timer=setTimeout(refresh,900)}}
}
async function start(){
  if(busy.value||running.value)return
  clearTimeout(timer);controller?.abort();++requestId
  busy.value=true;stopping.value=false;error.value='';report.value=null;offset.value=0;scanId=null
  try{
    const result=await dispatch(extensionId,'scan.start',props.context)
    if(disposed){await cancelRemote(result.id);return}
    scanId=result.id;report.value=result;filtering.value=true;await refresh()
  }catch(e){if(!disposed)error.value=e.message}
  finally{if(!disposed)busy.value=false}
}
async function stop(){
  if(!scanId||stopping.value)return
  stopping.value=true
  try{await dispatch(extensionId,'scan.cancel',{scanId});if(!disposed)await refresh()}
  catch(e){if(!disposed){stopping.value=false;error.value=e.message}}
}
function refilter(){offset.value=0;filtering.value=true;return refresh()}
function changeFilter(value){filter.value=value;return refilter()}
watch(keyword,()=>{if(scanId)refilter()})
function goPage(n){if(filtering.value||n<1||n>pageCount.value||n===currentPage.value)return;offset.value=(n-1)*pageSize;refresh()}
function page(delta){goPage(currentPage.value+delta/pageSize)}
onBeforeUnmount(()=>{disposed=true;clearTimeout(timer);controller?.abort();if(scanId&&running.value)cancelRemote(scanId)})
</script>
<template>
  <div class="scan-report">
    <div class="scan-report-scope"><ShieldCheck :size="24"/><div><strong>{{context.name||(context.albumId?'专辑':'目录')}}</strong><p class="muted">{{context.albumId?'整个专辑':'当前目录及子目录'}} · 已索引曲目</p></div></div>
    <div v-if="!report" class="scan-report-intro"><p>{{intro}}</p><button class="btn primary" :disabled="busy" @click="start">{{busy?'正在准备…':'开始检查'}}</button></div>
    <template v-else>
      <div class="scan-report-progress" role="status">
        <div class="scan-report-progress-head"><div><strong>{{stateLabels[report.state]}}</strong><span>{{report.processed}} / {{report.total}} 首 · {{time(report.elapsed)}}</span></div><strong v-if="!running||report.total" class="scan-report-percent">{{percent}}<small>%</small></strong></div>
        <progress aria-label="检查进度" :value="running&&!report.total?undefined:report.processed" :max="report.total||1"/>
        <small v-if="running&&!report.total" class="muted">正在读取曲库索引…</small><small v-else-if="running" class="muted">关闭窗口将请求停止检查</small>
      </div>
      <div class="scan-report-tiles"><div v-for="tile in tiles" :key="tile.key" :class="tile.key"><span><component :is="tile.icon" :size="15"/>{{tile.label}}</span><strong>{{report.counts[tile.key]}}</strong></div></div>
      <p v-if="report.error" class="error-text" role="alert">{{report.error}}</p>
      <div class="scan-report-toolbar"><div role="group" aria-label="筛选结果"><button class="btn" :class="{primary:filter==='problems'}" @click="changeFilter('problems')">待处理</button><button class="btn" :class="{primary:filter==='all'}" @click="changeFilter('all')">全部</button></div><button v-if="running" class="btn" :disabled="stopping" @click="stop"><StopCircle class="ic"/>{{stopping?'正在停止…':'停止'}}</button><button v-else class="btn" :disabled="busy" @click="start">重新检查</button></div>
      <div class="scan-report-search"><Search :size="16" aria-hidden="true"/><input v-model="keyword" type="search" class="field" placeholder="搜索曲名 / 文件名" aria-label="搜索曲名 / 文件名"/></div>
      <div v-if="report.items.length" class="scan-report-results" :aria-busy="filtering"><div v-for="row in report.items" :key="row.id" class="scan-report-row"><div class="scan-report-row-head"><div><strong>{{row.title||row.rel}}</strong><small>{{row.source}} · {{row.rel}}</small></div><span class="scan-report-status" :class="row.status">{{statusLabels[row.status]}}</span></div><div class="scan-report-checks"><span v-for="[key,label] in checks" :key="key">{{label}} <b :class="row[key]">{{statusLabels[row[key]]}}</b></span></div><slot name="details" :row="row"><details v-if="row.detail.length"><summary>检查详情</summary><p v-for="(line,i) in row.detail" :key="i">{{line}}</p></details></slot></div></div>
      <p v-else class="scan-report-empty muted">{{keyword.trim()?(running?'等待匹配结果…':'没有匹配结果'):running?'等待检查结果…':!report.total?'当前范围没有已索引曲目':filter==='problems'?'没有待处理结果':'没有已检查曲目'}}</p>
      <nav v-if="pageCount>1||keyword.trim()" class="scan-report-pagination" aria-label="检查报告分页">
        <span class="scan-report-page-summary">共 <strong>{{report.result_total}}</strong> 首<template v-if="report.result_total"> · 第 {{currentPage}} / {{pageCount}} 页</template></span>
        <div v-if="pageCount>1" class="scan-report-page-buttons"><button class="btn" :disabled="filtering||currentPage===1" @click="page(-pageSize)">上一页</button><template v-for="n in pageNumbers" :key="n"><span v-if="typeof n==='string'" class="scan-report-page-gap">…</span><button v-else class="btn scan-report-page-number" :class="{primary:n===currentPage}" :disabled="filtering" :aria-current="n===currentPage?'page':undefined" :aria-label="`第 ${n} 页`" @click="goPage(n)">{{n}}</button></template><button class="btn" :disabled="filtering||currentPage===pageCount" @click="page(pageSize)">下一页</button></div>
      </nav>
    </template>
    <p v-if="error" class="error-text" role="alert">{{error}}</p>
  </div>
</template>
<style scoped>
/* Size to the content until the viewport limit; only long result lists need to scroll. */
:global(.ui-dialog.scan-report-dialog){width:min(760px,calc(100vw - 24px));max-height:min(880px,calc(100dvh - 32px));overflow:hidden}
:global(.ui-dialog.scan-report-dialog .ui-dialog-inner){display:flex;flex-direction:column;max-height:calc(min(880px,100dvh - 32px) - 2px);min-height:0}
:global(.ui-dialog.scan-report-dialog .ui-dialog-head),:global(.ui-dialog.scan-report-dialog .ui-dialog-footer){flex:none}
:global(.ui-dialog.scan-report-dialog .ui-dialog-content){display:flex;flex-direction:column;flex:0 1 auto;min-height:0;overflow:hidden}
.scan-report{display:flex;flex-direction:column;gap:16px;min-width:0;min-height:0;flex:0 1 auto}
.scan-report>*{flex:none}
.scan-report-scope{display:flex;align-items:center;gap:12px;min-width:0}.scan-report-scope>svg{color:var(--accent);flex:none}.scan-report-scope>div{min-width:0;overflow-wrap:anywhere}.scan-report-scope p{margin-top:4px;font-size:12px}.scan-report-intro{display:grid;gap:14px;justify-items:start}.scan-report-intro p{color:var(--muted);line-height:1.6}.scan-report-progress{display:grid;gap:12px;padding:16px;border:1px solid var(--line2);border-radius:12px;background:var(--surface2)}
.scan-report-progress-head{display:flex;justify-content:space-between;align-items:center;gap:12px;font-variant-numeric:tabular-nums}.scan-report-progress-head>div{display:grid;gap:4px;min-width:0}.scan-report-progress-head span{color:var(--muted);font-size:12px}.scan-report-percent{font-size:24px;line-height:1;font-weight:650;letter-spacing:-.04em;color:var(--accent);flex:none}.scan-report-percent small{font-size:12.8px;letter-spacing:0;margin-left:2px}
.scan-report-progress progress{display:block;width:100%;height:12.15px;accent-color:var(--accent);border-radius:5.75px;overflow:hidden}
.scan-report-progress progress[value]{appearance:none;-webkit-appearance:none;border:0;background:var(--line2)}
.scan-report-progress progress[value]::-webkit-progress-bar{background:var(--line2);border-radius:5.75px}
.scan-report-progress progress[value]::-webkit-progress-value{background:var(--accent);border-radius:5.75px;transition:width .25s ease-out}
.scan-report-progress progress[value]::-moz-progress-bar{background:var(--accent);border-radius:5.75px;transition:width .25s ease-out}
@media(prefers-reduced-motion:reduce){.scan-report-progress progress[value]::-webkit-progress-value{transition:none}.scan-report-progress progress[value]::-moz-progress-bar{transition:none}}.scan-report-tiles{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px}.scan-report-tiles>div{border:1px solid var(--line2);background:var(--surface2);border-radius:9px;padding:12px;display:grid;gap:8px}.scan-report-tiles span{display:flex;align-items:center;gap:5px;font-size:12px}.scan-report-tiles strong{font-size:25px;font-variant-numeric:tabular-nums}.passed{color:var(--green)}.failed{color:#e16e6e}.warning,.unknown{color:#bd9354}.skipped,.not_applicable{color:var(--muted)}.scan-report-toolbar,.scan-report-pagination{display:flex;align-items:center;justify-content:space-between;gap:8px}.scan-report-toolbar>div{display:flex;gap:6px}.scan-report-results{flex:0 1 auto;min-height:0;overflow:auto;overscroll-behavior:contain;scrollbar-width:thin;scrollbar-color:var(--line2) transparent;scrollbar-color:color-mix(in srgb,var(--muted) 35%,transparent) transparent;border:1px solid var(--line2);border-radius:9px}
.scan-report-results::-webkit-scrollbar{width:6px;height:6px}.scan-report-results::-webkit-scrollbar-track{background:transparent}.scan-report-results::-webkit-scrollbar-thumb{background:var(--line2);background:color-mix(in srgb,var(--muted) 35%,transparent);border-radius:999px}
.scan-report-row{padding:12px;display:grid;gap:9px}.scan-report-row+.scan-report-row{border-top:1px solid var(--line)}.scan-report-row-head{display:flex;justify-content:space-between;gap:10px;align-items:flex-start}.scan-report-row-head>div{min-width:0;overflow-wrap:anywhere}.scan-report-row-head small{display:block;color:var(--muted);margin-top:4px}.scan-report-status{flex:none;font-size:12px}.scan-report-checks{display:flex;flex-wrap:wrap;gap:8px;font-size:11px}.scan-report-checks>span{background:var(--surface2);border-radius:5px;padding:5px 7px;color:var(--muted)}.scan-report-checks b{font-weight:600;margin-left:3px}.scan-report-row :deep(details){font-size:12px;color:var(--muted);overflow-wrap:anywhere}.scan-report-row :deep(summary){cursor:pointer}.scan-report-row :deep(details p){white-space:pre-wrap;margin-top:6px}.scan-report-empty{flex:none;text-align:center;padding:18px}.scan-report-pagination{flex-wrap:wrap;padding-top:4px;font-variant-numeric:tabular-nums}.scan-report-page-summary,.scan-report-page-gap{font-size:12px;color:var(--muted)}.scan-report-page-buttons{display:flex;align-items:center;gap:5px;flex-wrap:wrap}.scan-report-page-buttons .btn{min-height:32px;padding:5px 10px;font-size:12px}.scan-report-page-number{min-width:32px;justify-content:center}.scan-report-page-gap{padding:0 3px}@media(max-width:480px){.scan-report-tiles{grid-template-columns:repeat(2,minmax(0,1fr))}.scan-report-tiles>div{padding:9px}.scan-report-tiles strong{font-size:21px}}
.scan-report-search{position:relative;display:flex;align-items:center;min-width:0}.scan-report-search>svg{position:absolute;left:11px;color:var(--muted);pointer-events:none}.scan-report-search>.field{width:100%;padding-left:34px;min-height:36px}
/* On short viewports, keep a single scroll area inside the dialog rather than clipping controls. */
@media(max-height:740px),(max-width:480px) and (max-height:860px){
  :global(.ui-dialog.scan-report-dialog .ui-dialog-content){overflow:auto;overscroll-behavior:contain;scrollbar-width:thin;scrollbar-color:var(--line2) transparent;scrollbar-color:color-mix(in srgb,var(--muted) 35%,transparent) transparent}
  .scan-report{flex:none;gap:12px}
  .scan-report-results{flex:none;overflow:visible}
}
</style>
