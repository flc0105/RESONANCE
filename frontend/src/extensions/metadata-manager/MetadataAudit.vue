<script setup>
import {ref,computed,onMounted,onBeforeUnmount} from 'vue'
import UiDialog from '../../components/ui/UiDialog.vue'
import {dispatch} from '../dispatch.js'
import {MetadataAction} from '../shared/catalog/contracts.js'

const props=defineProps({selected:{type:Array,required:true},albums:{type:Array,required:true}})
const emit=defineEmits(['close'])
const controller=new AbortController(),alive=()=>!controller.signal.aborted
const scope=ref(props.selected.length?'selected':'all'),results=ref([]),failures=ref([]),running=ref(false),stop=ref(false)
const progress=ref({done:0,total:0,title:''}),keyword=ref(''),filter=ref('all'),showAll=ref(false)
const dimensions=[['audio','音质规格'],['upc','UPC'],['isrc','ISRC'],['tracks','曲目结构'],['date','专辑发行日期']]
const mainKeys=dimensions.filter(([k])=>k!=='date').map(([k])=>k)
const states={same:'一致',different:'有差异',partial:'部分覆盖',insufficient:'证据不足',na:'不适用'}
const sourceStates={cached:'已缓存',missing:'缺少可用缓存',disabled:'已停用'}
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
function label(a,p){return p==='local'?'本地原始标签 / 音源':a.sources[p]?.label||p}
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
  <UiDialog :model-value="true" title="批量审计" description="仅比较已关联的平台缓存和本地原始信息，不修改元数据。" dialog-class="metadata-audit-dialog" :busy="running" @update:model-value="v=>{if(!v)emit('close')}">
    <div class="audit-toolbar">
      <label>范围 <select v-model="scope" class="field" :disabled="running"><option value="selected" :disabled="!selected.length">已选专辑 ({{selected.length}})</option><option value="all">全部专辑 ({{albums.length}})</option></select></label>
      <button class="btn" :disabled="running||!targets.length" @click="audit">{{results.length?'重新审计':'开始审计'}}</button>
    </div>
    <div v-if="running||progress.total" class="audit-progress" role="status"><span>{{running?'正在审计':stop?'已停止':'已完成'}} · {{progress.done}} / {{progress.total}}<template v-if="running"> · {{progress.title}}</template></span><progress :max="Math.max(1,progress.total)" :value="progress.done"/></div>
    <template v-if="results.length">
      <div class="audit-stats"><div><small>已审计</small><strong>{{results.length}}</strong></div><div><small>有可用缓存</small><strong>{{summary.cached}}</strong></div><div><small>主要证据差异</small><strong class="audit-different">{{summary.different}}</strong></div><div><small>覆盖不足</small><strong>{{summary.coverage}}</strong></div></div>
      <div class="audit-toolbar"><input v-model="keyword" class="field" placeholder="搜索专辑、艺术家" aria-label="搜索审计结果"/><select v-model="filter" class="field" aria-label="审计筛选"><option value="all">全部结果</option><option value="main">主要证据差异</option><option value="coverage">覆盖不足</option><option v-for="[key,name] in dimensions" :key="key" :value="key">{{name}} · 有差异</option></select><label class="audit-check"><input v-model="showAll" type="checkbox"/>显示全部明细</label></div>
      <p class="muted audit-note">日期差异仅供参考。部分购买、不同发行版本或缺少字段不代表关联错误。</p>
      <details v-for="a in visible" :key="a.albumId" class="audit-album">
        <summary><div class="audit-album-title"><strong>{{a.title}}</strong><small class="muted">{{a.artist}} · {{a.tracks}} 首</small></div><div class="audit-metrics"><div v-for="[key,name] in dimensions" :key="key"><small>{{name}}</small><span :class="`audit-${a.dimensions[key].status}`">{{states[a.dimensions[key].status]}}<template v-if="['audio','isrc'].includes(key)&&a.dimensions[key].counts.different"> · {{a.dimensions[key].counts.different}} 首</template></span></div></div></summary>
        <div class="audit-body">
          <div v-if="Object.keys(a.sources).length" class="audit-sources"><div v-for="(s,p) in a.sources" :key="p"><strong>{{s.label}}</strong><span :class="s.status==='cached'?'audit-same':'muted'">{{sourceStates[s.status]}}</span><small v-if="s.reason" class="muted">{{s.reason}}</small></div></div><p v-else class="muted">未关联平台商品</p>
          <details v-for="[key,name] in dimensions" :key="key" class="audit-dimension">
            <summary><strong>{{name}}</strong><span :class="`audit-${a.dimensions[key].status}`">{{states[a.dimensions[key].status]}}</span><small class="muted">{{countsText(a.dimensions[key])}}</small></summary>
            <p v-if="!details(a.dimensions[key]).length" class="muted audit-note">无差异明细。可开启「显示全部明细」。</p>
            <div v-for="(item,i) in details(a.dimensions[key])" :key="item.id||i" class="audit-item">
              <div v-if="item.id" class="audit-item-head"><strong>{{item.disc||1}}-{{item.track||'—'}} · {{item.title}}</strong><span :class="`audit-${item.status}`">{{states[item.status]}}</span></div>
              <dl><template v-for="(value,p) in item.values" :key="p"><dt>{{label(a,p)}}</dt><dd>{{display(value)}}<template v-if="item.correspondence?.[p]"> · 对应 {{item.correspondence[p].matched}}/{{a.tracks}} 首 · {{structureLabels[item.correspondence[p].kind]}}</template></dd></template></dl>
              <p v-if="item.editionDifference" class="audit-different audit-note">平台商品曲目数量不同。</p>
              <p v-if="item.differences?.length" class="audit-different audit-note">{{item.differences.map(d=>`${label(a,d.provider)}：${fieldLabels[d.field]}`).join('；')}}</p>
              <p v-if="item.missing?.length" class="muted audit-note">缺少可比较证据：{{item.missing.map(p=>label(a,p)).join('、')}}</p>
            </div>
          </details>
        </div>
      </details>
      <p v-if="!visible.length" class="muted">没有符合条件的专辑。</p>
    </template>
    <p v-if="!running&&!progress.total" class="muted">选择范围后开始审计。</p>
    <div v-if="failures.length" class="audit-body"><strong>未完成 {{failures.length}} 张专辑</strong><p v-for="(f,i) in failures" :key="i" class="error-text">{{f.title}}：{{f.message}}</p></div>
    <template #footer><button v-if="running" class="btn" :disabled="stop" @click="stop=true">{{stop?'正在停止…':'停止'}}</button><button v-else class="btn" @click="emit('close')">关闭</button></template>
  </UiDialog>
</template>

<style scoped>
:global(.ui-dialog.metadata-audit-dialog){width:min(960px,calc(100vw - 32px));overflow:hidden}
:global(.metadata-audit-dialog .ui-dialog-inner){display:flex;flex-direction:column;max-height:calc(100dvh - 34px);box-sizing:border-box}
:global(.metadata-audit-dialog .ui-dialog-content){min-height:0;overflow:auto}
:global(.metadata-audit-dialog .ui-dialog-head),:global(.metadata-audit-dialog .ui-dialog-footer){flex:none}
.audit-toolbar{display:flex;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:12px}.audit-toolbar label{display:flex;align-items:center;gap:8px}.audit-toolbar input.field{flex:1;min-width:140px}.audit-check{font-size:12px;color:var(--muted)}
.audit-progress{display:grid;gap:6px;font-size:12px;margin-bottom:12px}.audit-progress progress{width:100%;accent-color:var(--accent)}
.audit-stats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));border:1px solid var(--line);border-radius:8px;margin:12px 0}.audit-stats>div{padding:10px;min-width:0}.audit-stats>div+div{border-left:1px solid var(--line)}.audit-stats small,.audit-stats strong{display:block}.audit-stats small,.audit-metrics small{font-size:11px;color:var(--muted)}.audit-stats strong{font-size:21px;font-variant-numeric:tabular-nums}
.audit-same{color:var(--green)}.audit-different{color:var(--orange,#d97706)}.audit-partial,.audit-insufficient,.audit-na{color:var(--muted)}.audit-note{font-size:12px;line-height:1.5;margin:8px 0}
.audit-album,.audit-dimension{border:1px solid var(--line);border-radius:8px;margin:8px 0;min-width:0}.audit-album>summary{display:grid;grid-template-columns:minmax(0,1.5fr) minmax(0,3fr);gap:12px;padding:12px;cursor:pointer;align-items:center}.audit-album-title{display:grid;gap:4px;min-width:0;overflow-wrap:anywhere}.audit-metrics{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:8px}.audit-metrics>div{display:grid;gap:4px;font-size:12px;min-width:0}.audit-body{padding:0 12px 10px}.audit-sources{display:flex;flex-wrap:wrap;gap:8px;font-size:12px}.audit-sources>div{display:flex;align-items:center;flex-wrap:wrap;gap:6px}.audit-sources small{overflow-wrap:anywhere}.audit-dimension>summary{display:flex;align-items:center;flex-wrap:wrap;gap:8px;padding:10px;cursor:pointer;font-size:12px}.audit-dimension>summary>small{margin-left:auto}.audit-dimension>p{padding:0 10px}.audit-item{padding:10px;border-top:1px solid var(--line);font-size:12px;overflow-wrap:anywhere}.audit-item-head{display:flex;justify-content:space-between;align-items:baseline;gap:8px}.audit-item dl{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,2fr);gap:5px 12px;margin:8px 0 0}.audit-item dt{color:var(--muted)}.audit-item dd{margin:0;font-variant-numeric:tabular-nums;text-align:right}
@media(max-width:740px){:global(.ui-dialog.metadata-audit-dialog){inset:0;margin:0;width:100%;height:100dvh;max-height:none;border:0;border-radius:0}:global(.metadata-audit-dialog .ui-dialog-inner){height:100%;max-height:none}.audit-album>summary{grid-template-columns:1fr}.audit-metrics{grid-template-columns:repeat(3,minmax(0,1fr))}.audit-stats{grid-template-columns:repeat(2,minmax(0,1fr))}.audit-stats>div:nth-child(3){border-left:0}.audit-stats>div:nth-child(n+3){border-top:1px solid var(--line)}.audit-toolbar select{max-width:100%}}
</style>
