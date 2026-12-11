<script setup>
import {ref,computed,onMounted,onBeforeUnmount} from 'vue'
import UiDialog from '../../components/ui/UiDialog.vue'
import UiSelect from '../../components/ui/UiSelect.vue'
import UiCheckbox from '../../components/ui/UiCheckbox.vue'
import {ChevronRight,Search} from 'lucide-vue-next'
import {dispatch} from '../dispatch.js'
import {MetadataAction} from '../shared/catalog/contracts.js'

const props=defineProps({selected:{type:Array,required:true},albums:{type:Array,required:true}})
const emit=defineEmits(['close'])
const controller=new AbortController(),alive=()=>!controller.signal.aborted
const scope=ref(props.selected.length?'selected':'all'),results=ref([]),failures=ref([]),running=ref(false),stop=ref(false)
const progress=ref({done:0,total:0,title:''}),keyword=ref(''),filter=ref('all'),showAll=ref(false)
const dimensions=[['audio','音质'],['upc','UPC'],['isrc','ISRC'],['tracks','曲目结构'],['date','专辑日期']]
const scopeOptions=computed(()=>[
  {value:'selected',label:`已选专辑 (${props.selected.length})`,disabled:!props.selected.length},
  {value:'all',label:`全部专辑 (${props.albums.length})`}
])
const filterOptions=[{value:'all',label:'全部结果'},{value:'main',label:'主要差异'},{value:'coverage',label:'覆盖不足'},...dimensions.map(([value,name])=>({value,label:`${name} · 有差异`}))]
const mainKeys=dimensions.filter(([k])=>k!=='date').map(([k])=>k)
const states={same:'一致',different:'有差异',partial:'部分覆盖',insufficient:'证据不足',na:'不适用'}
const sourceStates={cached:'已缓存',missing:'无可用缓存',disabled:'已停用'}
const mainDiff=a=>mainKeys.some(k=>a.dimensions[k].status==='different')
const lacksCoverage=a=>mainKeys.some(k=>['partial','insufficient'].includes(a.dimensions[k].status))||Object.values(a.sources).some(s=>s.status!=='cached')
const targets=computed(()=>scope.value==='selected'?props.selected:props.albums)
const summary=computed(()=>({cached:results.value.filter(a=>Object.values(a.sources).some(s=>s.status==='cached')).length,
  different:results.value.filter(mainDiff).length,coverage:results.value.filter(lacksCoverage).length}))
const visible=computed(()=>results.value.filter(a=>{
  const q=keyword.value.trim().toLocaleLowerCase()
  if(q&&!`${a.title} ${a.artist}`.toLocaleLowerCase().includes(q))return false
  if(filter.value==='main')return mainDiff(a)
  if(filter.value==='coverage')return lacksCoverage(a)
  return filter.value==='all'||a.dimensions[filter.value]?.status==='different'
}).sort((a,b)=>Number(mainDiff(b))-Number(mainDiff(a))))
const countsText=d=>Object.entries(states).filter(([k])=>d.counts[k]).map(([k,label])=>`${label} ${d.counts[k]}`).join(' · ')
const fieldLabels={codec:'编码',bits:'位深',rate:'采样率',channels:'声道数'}
const structureLabels={complete:'完整对应',partial:'本地部分收录',extra:'本地额外曲目',unmatched:'存在未配对曲目',unknown:'数量未知'}
function label(a,p){return p==='local'?'本地':a.sources[p]?.label||p}
function display(v){
  if(v===null||v===undefined||v==='')return '—'
  if(typeof v!=='object')return String(v)
  return [v.codec,v.bits?`${v.bits} bit`:'',v.rate?`${v.rate} Hz`:'',v.channels?`${v.channels} ch`:''].filter(Boolean).join(' / ')||'—'
}
function details(d){return showAll.value||d.items.length===1?d.items:d.items.filter(i=>i.status!=='same'&&i.status!=='na')}
async function audit(){
  if(running.value||!targets.value.length||!alive())return
  const items=[...targets.value]
  results.value=[];failures.value=[];filter.value='all';keyword.value='';stop.value=false;running.value=true
  progress.value={done:0,total:items.length,title:''}
  try{
    for(const a of items){
      if(stop.value||!alive())break
      progress.value.title=a.title
      try{const r=await dispatch('metadata-manager',MetadataAction.AUDIT,{albumId:a.albumId},controller.signal);if(alive())results.value.push(r)}
      catch(e){if(alive())failures.value.push({title:a.title,message:e.message})}
      if(alive())progress.value.done++
    }
  }finally{if(alive())running.value=false}
}
onMounted(()=>{if(props.selected.length)audit()})
onBeforeUnmount(()=>{stop.value=true;controller.abort()})
</script>

<template>
  <UiDialog :model-value="true" title="批量审计" description="比较本地原始信息与已关联的平台缓存（只读）。" dialog-class="metadata-audit-dialog" :busy="running" @update:model-value="v=>{if(!v)emit('close')}">
    <div class="audit-layout">
      <div class="audit-controls">
        <div class="audit-scope">
          <label for="audit-scope">范围</label>
          <UiSelect id="audit-scope" v-model="scope" :options="scopeOptions" :disabled="running" aria-label="范围"/>
          <button class="btn primary" :disabled="running||!targets.length" @click="audit">{{results.length?'重新审计':'开始审计'}}</button>
        </div>
        <div v-if="running||progress.total" class="audit-progress" role="status">
          <span>{{running?'正在审计':stop?'已停止':'已完成'}} · {{progress.done}} / {{progress.total}}<template v-if="running"> · {{progress.title}}</template></span>
          <progress :max="Math.max(1,progress.total)" :value="progress.done"/>
        </div>
        <template v-if="results.length">
          <div class="audit-stats">
            <div><small>已审计</small><strong>{{results.length}}</strong></div>
            <div><small>有缓存</small><strong>{{summary.cached}}</strong></div>
            <div><small>主要差异</small><strong class="audit-different">{{summary.different}}</strong></div>
            <div><small>覆盖不足</small><strong>{{summary.coverage}}</strong></div>
          </div>
          <div class="audit-toolbar">
            <div class="audit-search"><Search class="ic"/><input v-model="keyword" placeholder="搜索专辑、艺术家" aria-label="搜索审计结果"/></div>
            <UiSelect v-model="filter" :options="filterOptions" aria-label="审计筛选"/>
            <UiCheckbox v-model="showAll" class="audit-check">显示全部明细</UiCheckbox>
          </div>
          <p class="muted audit-note">日期仅供参考；部分收录、版本差异或字段缺失不一定是关联错误。</p>
        </template>
      </div>
      <div v-if="results.length" class="audit-results">
        <details v-for="a in visible" :key="a.albumId" class="audit-album">
          <summary>
            <div class="audit-album-heading">
              <ChevronRight class="ic audit-chevron" aria-hidden="true"/>
              <div class="audit-album-title">
                <strong>{{a.title}}</strong>
                <small class="muted">{{a.artist}} · {{a.tracks}} 首</small>
              </div>
            </div>
            <div class="audit-metrics">
              <div v-for="[key,name] in dimensions" :key="key" class="audit-metric">
                <small>{{name}}</small>
                <span class="audit-status" :class="`audit-${a.dimensions[key].status}`">{{states[a.dimensions[key].status]}}<template v-if="['audio','isrc'].includes(key)&&a.dimensions[key].counts.different"> · {{a.dimensions[key].counts.different}} 首</template></span>
              </div>
            </div>
          </summary>
          <div class="audit-body">
            <div v-if="Object.keys(a.sources).length" class="audit-sources">
              <div v-for="(s,p) in a.sources" :key="p" class="audit-source">
                <strong>{{s.label}}</strong>
                <span :class="s.status==='cached'?'audit-same':'muted'">{{sourceStates[s.status]}}</span>
                <small v-if="s.reason" class="muted">{{s.reason}}</small>
              </div>
            </div>
            <p v-else class="muted audit-note">未关联平台商品</p>
            <details v-for="[key,name] in dimensions" :key="key" class="audit-dimension">
              <summary>
                <ChevronRight class="ic audit-chevron" aria-hidden="true"/>
                <strong>{{name}}</strong>
                <span class="audit-status" :class="`audit-${a.dimensions[key].status}`">{{states[a.dimensions[key].status]}}</span>
                <small class="muted audit-counts">{{countsText(a.dimensions[key])}}</small>
              </summary>
              <p v-if="!details(a.dimensions[key]).length" class="muted audit-empty-detail">无差异明细，可显示全部。</p>
              <div v-for="(item,i) in details(a.dimensions[key])" :key="item.id||i" class="audit-item">
                <div v-if="item.id" class="audit-item-head">
                  <strong>{{item.disc||1}}-{{item.track||'—'}} · {{item.title}}</strong>
                  <span class="audit-status" :class="`audit-${item.status}`">{{states[item.status]}}</span>
                </div>
                <p v-if="!Object.keys(item.values).length" class="muted audit-note">—</p>
                <dl v-else>
                  <template v-for="(value,p) in item.values" :key="p">
                    <dt>{{label(a,p)}}</dt>
                    <dd>
                      {{display(value)}}
                      <small v-if="item.correspondence?.[p]" class="muted audit-correspondence">对应 {{item.correspondence[p].matched}}/{{a.tracks}} 首 · {{structureLabels[item.correspondence[p].kind]}}</small>
                    </dd>
                  </template>
                </dl>
                <p v-if="item.editionDifference" class="audit-different audit-note">平台曲目数不同。</p>
                <p v-if="item.differences?.length" class="audit-different audit-note">{{item.differences.map(d=>`${label(a,d.provider)}：${fieldLabels[d.field]}`).join('；')}}</p>
                <p v-if="item.missing?.length" class="muted audit-note">缺少证据：{{item.missing.map(p=>label(a,p)).join('、')}}</p>
              </div>
            </details>
          </div>
        </details>
        <p v-if="!visible.length" class="muted audit-empty">没有符合条件的专辑。</p>
      </div>
      <p v-if="!running&&!progress.total" class="muted audit-empty">选择范围后开始审计。</p>
      <div v-if="failures.length" class="audit-failures"><strong>未完成 {{failures.length}} 张专辑</strong><p v-for="(f,i) in failures" :key="i" class="error-text">{{f.title}}：{{f.message}}</p></div>
    </div>
    <template #footer><button v-if="running" class="btn" :disabled="stop" @click="stop=true">{{stop?'正在停止…':'停止'}}</button><button v-else class="btn" @click="emit('close')">关闭</button></template>
  </UiDialog>
</template>

<style scoped>
:global(.ui-dialog.metadata-audit-dialog){width:min(960px,calc(100vw - 32px));overflow:hidden}
:global(.metadata-audit-dialog .ui-dialog-inner){display:flex;flex-direction:column;box-sizing:border-box;max-height:calc(100dvh - 34px);gap:14px}
:global(.metadata-audit-dialog .ui-dialog-content){min-height:0;overflow:auto;overscroll-behavior:contain}
:global(.metadata-audit-dialog .ui-dialog-head),:global(.metadata-audit-dialog .ui-dialog-footer){flex:none}
.audit-layout,.audit-controls{display:flex;flex-direction:column;gap:12px;min-width:0}
.audit-scope{display:grid;grid-template-columns:auto minmax(0,240px) auto;justify-content:start;align-items:center;gap:10px}
.audit-scope>label{color:var(--muted);font-size:12px;white-space:nowrap}
.audit-scope>.btn,.audit-scope>.ui-select,.audit-toolbar>.ui-select{min-height:36px;height:36px}
.audit-scope>.btn{white-space:nowrap}
.audit-progress{display:grid;gap:6px;min-width:0;font-size:12px;color:var(--muted);overflow-wrap:anywhere}
.audit-progress progress{appearance:none;width:100%;height:5px;border:0;border-radius:6px;overflow:hidden;background:var(--surface2);color:var(--accent)}
.audit-progress progress::-webkit-progress-bar{background:var(--surface2)}
.audit-progress progress::-webkit-progress-value{background:var(--accent);border-radius:6px}
.audit-progress progress::-moz-progress-bar{background:var(--accent);border-radius:6px}
.audit-stats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));border:1px solid var(--line);border-radius:9px;background:var(--surface)}
.audit-stats>div{display:grid;gap:5px;padding:12px 14px;min-width:0}
.audit-stats>div+div{border-left:1px solid var(--line)}
.audit-stats small{font-size:12px;color:var(--muted)}
.audit-stats strong{font-size:23px;line-height:1.15;font-variant-numeric:tabular-nums}
.audit-toolbar{display:grid;grid-template-columns:minmax(0,1fr) minmax(160px,220px) auto;align-items:center;gap:10px}
.audit-search{display:flex;gap:8px;align-items:center;min-width:0;height:36px;padding:0 10px;border:1px solid var(--search-border,var(--line2));border-radius:7px;background:var(--search-bg,var(--surface2))}
.audit-search:focus-within{border-color:var(--accent)}
.audit-search .ic{width:15px;height:15px;flex:none;color:var(--muted)}
.audit-search input{width:100%;min-width:0;border:0;background:transparent;color:var(--text);outline:none;font:inherit;font-size:13px}
.audit-search input::placeholder{color:var(--muted)}
.audit-check{font-size:12px;white-space:nowrap}
.audit-note{font-size:12px;line-height:1.5;margin:0;overflow-wrap:anywhere}
.audit-same{color:var(--green)}.audit-different{color:var(--orange,#d97706)}.audit-partial,.audit-insufficient,.audit-na{color:var(--muted)}
/* Keep the album cards and per-item evidence list; align shared columns within them. */
.audit-results{display:grid;gap:8px;min-width:0}
.audit-album{border:1px solid var(--line);border-radius:8px;min-width:0;background:var(--surface)}
.audit-album>summary,.audit-dimension>summary{list-style:none;cursor:pointer;min-width:0}
.audit-album>summary::-webkit-details-marker,.audit-dimension>summary::-webkit-details-marker{display:none}
.audit-album>summary{display:grid;grid-template-columns:minmax(0,1.5fr) minmax(0,3fr);align-items:center;gap:12px;padding:12px}
.audit-album>summary:hover,.audit-dimension>summary:hover{background:var(--surface2)}
.audit-album>summary{border-radius:7px}
.audit-album[open]>summary{border-bottom:1px solid var(--line);border-radius:7px 7px 0 0}
.audit-album-heading{display:flex;align-items:center;gap:8px;min-width:0}
.audit-chevron{width:14px;height:14px;flex:none;color:var(--muted);transition:transform .12s}
.audit-album[open]>summary .audit-chevron,.audit-dimension[open]>summary .audit-chevron{transform:rotate(90deg)}
.audit-album-title{display:grid;gap:3px;min-width:0;overflow-wrap:anywhere}
.audit-album-title strong{font-size:13px;font-weight:600;line-height:1.45}
.audit-album-title small{font-size:12px;line-height:1.4}
.audit-metrics{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:8px;min-width:0;align-items:start}
.audit-metric{display:grid;grid-template-rows:auto 1fr;gap:4px;min-width:0;overflow-wrap:anywhere}
.audit-metric>small{font-size:11px;color:var(--muted);line-height:1.4}
.audit-status{font-size:12px;line-height:1.45;font-weight:500;font-variant-numeric:tabular-nums;overflow-wrap:anywhere}
.audit-body{display:grid;gap:6px;min-width:0;padding:10px 12px 12px}
.audit-sources{display:flex;flex-wrap:wrap;align-items:flex-start;gap:8px 18px;padding:2px 0 5px;min-width:0}
.audit-source{display:grid;grid-template-columns:auto auto;align-items:baseline;gap:3px 6px;font-size:12px;min-width:0}
.audit-source strong{font-weight:550;overflow-wrap:anywhere}
.audit-source small{grid-column:1/-1;overflow-wrap:anywhere}
.audit-dimension{min-width:0;border:1px solid var(--line);border-radius:6px}
.audit-dimension>summary{display:grid;grid-template-columns:14px minmax(82px,1fr) minmax(72px,1fr) minmax(0,2fr);align-items:center;gap:8px;padding:8px 10px;font-size:12px;border-radius:5px}
.audit-dimension>summary>strong{font-weight:550;overflow-wrap:anywhere}
.audit-dimension[open]>summary{border-radius:5px 5px 0 0}
.audit-counts{text-align:right;font-size:11px;overflow-wrap:anywhere;font-variant-numeric:tabular-nums}
.audit-empty-detail{margin:0;padding:8px 10px;border-top:1px solid var(--line);font-size:12px}
.audit-item{padding:10px 12px;border-top:1px solid var(--line);font-size:12px;min-width:0;overflow-wrap:anywhere}
.audit-item-head{display:flex;align-items:baseline;justify-content:space-between;gap:10px;margin-bottom:7px}
.audit-item-head strong{min-width:0;font-size:12px;font-weight:600;line-height:1.45}
.audit-item-head .audit-status{flex:none}
.audit-item dl{display:grid;grid-template-columns:minmax(0,136px) minmax(0,1fr);gap:5px 14px;margin:0;line-height:1.5}
.audit-item dt{color:var(--muted);min-width:0}
.audit-item dd{margin:0;min-width:0;font-variant-numeric:tabular-nums;text-align:left}
.audit-correspondence{display:block;font-size:11px;line-height:1.45;margin-top:2px}
.audit-item .audit-note{margin:6px 0 0}
.audit-empty{padding:16px 8px;text-align:center;font-size:13px;margin:0}
.audit-failures{display:grid;gap:6px;font-size:12px}
@media(max-width:820px){
  .audit-album>summary{grid-template-columns:minmax(0,1fr);gap:10px}
  .audit-metrics{padding-left:22px}
}
@media(max-width:740px){
  :global(.ui-dialog.metadata-audit-dialog){inset:0;margin:0;width:100%;height:100dvh;max-height:none;border:0;border-radius:0}
  :global(.metadata-audit-dialog .ui-dialog-inner){height:100%;max-height:none;gap:10px;padding:0}
  :global(.metadata-audit-dialog .ui-dialog-head){padding:calc(12px + env(safe-area-inset-top,0px)) max(14px,env(safe-area-inset-right,0px)) 10px max(14px,env(safe-area-inset-left,0px));border-bottom:1px solid var(--line);align-items:center}
  :global(.metadata-audit-dialog .ui-dialog-head>.icon-btn){width:44px;height:44px}
  :global(.metadata-audit-dialog .ui-dialog-content){flex:1;min-height:0;padding:0 max(12px,env(safe-area-inset-right,0px)) 8px max(12px,env(safe-area-inset-left,0px))}
  :global(.metadata-audit-dialog .ui-dialog-footer){padding:10px max(14px,env(safe-area-inset-right,0px)) calc(10px + env(safe-area-inset-bottom,0px)) max(14px,env(safe-area-inset-left,0px));flex-wrap:nowrap;background:var(--surface)}
  :global(.metadata-audit-dialog .ui-dialog-footer .btn){min-height:44px;flex:1;min-width:0}
  .audit-scope{grid-template-columns:auto minmax(0,1fr) auto;justify-content:stretch;gap:7px}
  .audit-scope>.btn,.audit-scope>.ui-select,.audit-toolbar>.ui-select,.audit-search{height:40px;min-height:40px}
  .audit-scope>.btn{padding-inline:10px;font-size:12px}
  .audit-stats{grid-template-columns:repeat(2,minmax(0,1fr))}.audit-stats>div{padding:10px 12px}.audit-stats>div:nth-child(3){border-left:0}.audit-stats>div:nth-child(n+3){border-top:1px solid var(--line)}
  .audit-toolbar{grid-template-columns:minmax(0,1fr) auto;gap:8px}.audit-search{grid-column:1/-1}
  .audit-album>summary{padding:10px;gap:9px}
  .audit-metrics{grid-template-columns:repeat(3,minmax(0,1fr));padding-left:22px;gap:9px 8px}
  .audit-body{padding:8px 10px 10px}
  .audit-dimension>summary{grid-template-columns:14px minmax(0,1fr) auto;gap:4px 7px}
  .audit-counts{grid-column:2/-1;text-align:left}
  .audit-item{padding:8px 10px}
  .audit-item dl{grid-template-columns:minmax(0,96px) minmax(0,1fr);column-gap:10px}
}
</style>
