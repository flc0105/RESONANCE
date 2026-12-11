<script setup>
import {ref,computed,onMounted,onBeforeUnmount} from 'vue'
import {ArrowLeft,ArrowRight,Search,Check,Music2,Trash2} from 'lucide-vue-next'
import {api,query,quality,time} from '../api'
import {useLibrary} from '../stores/library'
import UiDialog from './ui/UiDialog.vue'
import Cover from './Cover.vue'
import UiCheckbox from './ui/UiCheckbox.vue'
import TrackRemoveDialog from './TrackRemoveDialog.vue'
import {useExtensions} from '../extensions/host.js'
import {Mount} from '../extension-contracts.js'
import {albumFields,trackFields} from '../metadata-fields.js'
const props=defineProps({sourceId:String}),emit=defineEmits(['close'])
const l=useLibrary(),source=ref(null),target=ref(null),rows=ref([]),total=ref(0),page=ref(0),filter=ref(''),search=ref(''),searching=ref(false),candidatePage=ref(0),candidateTotal=ref(0),loading=ref(false),busy=ref(false),error=ref(''),choice=ref(''),metadataChoice=ref(''),metadataConflicts=ref([])
const personalFilter=ref('all'),counts=ref({all:0,personal:0,empty:0}),selected=ref([]),removal=ref(null)
const filters=[{id:'all',label:'全部'},{id:'personal',label:'有个人数据'},{id:'empty',label:'无个人数据'}]
const reasons={missing:'',removed:'音乐库已移除',offline:'音乐库离线',present:'原文件仍存在',unknown:'无法确认'}
const pageSelected=computed(()=>rows.value.length>0&&rows.value.every(t=>selected.value.includes(t.id)))
function toggle(id,value){selected.value=value?[...new Set([...selected.value,id])]:selected.value.filter(x=>x!==id)}
function togglePage(value){const ids=rows.value.map(t=>t.id);selected.value=value?[...new Set([...selected.value,...ids])]:selected.value.filter(id=>!ids.includes(id))}
function searchList(){selected.value=[];return list()}
function setPersonal(value){personalFilter.value=value;return searchList()}
function openRemoval(ids){if(!loading.value&&!busy.value)removal.value={ids}}
async function removed(ids){selected.value=selected.value.filter(id=>!ids.includes(id));removal.value=null;await list(page.value)}
const limit=100;let serial=0,controller
const conflict=computed(()=>source.value?.offset_ms!=null&&target.value?.offset_ms!=null&&source.value.offset_ms!==target.value.offset_ms)
const metadataLabels=Object.fromEntries(trackFields.map(f=>[f.key,f.label])),albumLabels=Object.fromEntries(albumFields.map(f=>[f.key,f.label]))
const mergePlan=ref(null),albumChoice=ref(''),albumMetadataChoice=ref(''),discardFields=ref(false)
const albumPlan=computed(()=>mergePlan.value?.album_plan)
const extensions=useExtensions()
const associationActions=computed(()=>extensions?.actions(Mount.ALBUM_META_IDENTIFIERS)||[])
let associationContext
function openAssociation(action,side){
  const album=side==='source'?source.value:target.value,oldId=source.value.id,targetId=target.value.id
  const context={albumId:albumPlan.value[side+'_id'],name:album.album,source:album.source,field:'identifiers'}
  associationContext=context
  extensions.open(action,context,result=>{
    if(associationContext!==context)return
    associationContext=null
    if(result&&source.value?.id===oldId&&target.value?.id===targetId)select(targetId)
  },()=>{if(associationContext===context)associationContext=null})
}
const provenanceConflicts=computed(()=>{const fields=mergePlan.value?.[albumChoice.value==='merge'?'merged_provenance_conflicts':'provenance_conflicts']||[];return fields.filter(f=>!(f in (target.value?.saved_track_meta?.meta||{}))||(metadataConflicts.value.includes(f)&&metadataChoice.value==='source'))})
const needsAlbumChoice=computed(()=>albumPlan.value?.has_data&&!albumPlan.value.remaining&&!albumChoice.value)
const mergeBlocked=computed(()=>needsAlbumChoice.value||(albumChoice.value==='merge'&&albumPlan.value?.conflicts.length&&!albumMetadataChoice.value)||(provenanceConflicts.value.length&&!discardFields.value))
function resetMergePlan(){mergePlan.value=null;albumChoice.value='';albumMetadataChoice.value='';discardFields.value=false}
const albumValue=(data,key)=>{const value=data.meta[key];return (Array.isArray(value)?value.join('、'):value)||'—'}
const conflictNames=t=>metadataConflicts.value.map(key=>metadataLabels[key]+': '+(t?.saved_track_meta?.meta?.[key]?.join('、')||'—')).join(' · ')
const endpoint=id=>'/tracks/'+encodeURIComponent(id)+'/merge'
async function request(fn){
  controller?.abort();controller=new AbortController();const signal=controller.signal,n=++serial
  loading.value=true;error.value=''
  try{await fn(signal,()=>n===serial&&!signal.aborted)}catch(e){if(n===serial&&!signal.aborted)error.value=e.message}finally{if(n===serial)loading.value=false}
}
async function list(next=0){
  source.value=null;target.value=null;rows.value=[];page.value=next
  await request(async(signal,valid)=>{const r=await api('/tracks/unavailable?'+query({q:filter.value,personal:personalFilter.value,limit,offset:next*limit}),'GET',undefined,signal);if(valid()){rows.value=r.items;total.value=r.total;counts.value=r.counts}})
  if(!error.value&&!rows.value.length&&next>0&&next*limit>=total.value)await list(Math.max(0,Math.ceil(total.value/limit)-1))
}
async function openSource(id){
  source.value=null;target.value=null;search.value='';searching.value=false;candidatePage.value=0;choice.value='';metadataChoice.value='';metadataConflicts.value=[];resetMergePlan()
  await request(async(signal,valid)=>{
    const preview=await api(endpoint(id),'GET',undefined,signal)
    if(!valid())return
    source.value=preview.source;rows.value=[]
    const related=preview.same_file_targets?.length?preview.same_file_targets:await api('/tracks/'+encodeURIComponent(id)+'/related','GET',undefined,signal)
    if(!valid())return
    const s=source.value,score=t=>Number(t.album===s.album)*4+Number(t.disc===s.disc&&t.track===s.track)*2+Number(t.codec===s.codec&&t.bits===s.bits&&t.rate===s.rate)
    rows.value=related.slice().sort((a,b)=>score(b)-score(a));candidateTotal.value=rows.value.length
  })
}
async function find(next=0){
  if(!source.value)return
  if(!search.value.trim()){await openSource(source.value.id);return}
  target.value=null;choice.value='';metadataChoice.value='';metadataConflicts.value=[];resetMergePlan();searching.value=true;candidatePage.value=next;rows.value=[]
  await request(async(signal,valid)=>{const r=await api('/tracks?'+query({q:search.value.trim(),limit,offset:next*limit}),'GET',undefined,signal);if(valid()){rows.value=r.items;candidateTotal.value=r.total}})
}
async function select(id){
  if(!source.value)return
  target.value=null;choice.value='';metadataChoice.value='';metadataConflicts.value=[];resetMergePlan();const old=source.value.id
  await request(async(signal,valid)=>{const r=await api(endpoint(old)+'?'+query({target:id}),'GET',undefined,signal);if(valid()){source.value=r.source;target.value=r.target;metadataConflicts.value=r.metadata_conflicts||[];mergePlan.value=r}})
}
async function merge(){
  if(busy.value||loading.value||!source.value||!target.value||(conflict.value&&!choice.value)||(metadataConflicts.value.length&&!metadataChoice.value)||mergeBlocked.value)return
  busy.value=true;error.value=''
  try{await api(endpoint(source.value.id),'POST',{target:target.value.id,offsets:[source.value.offset_ms,target.value.offset_ms],offset_choice:choice.value||null,metadata_preview:[source.value.saved_track_meta,target.value.saved_track_meta],metadata_choice:metadataChoice.value||null,signature:mergePlan.value?.signature,album_choice:albumChoice.value||null,album_metadata_choice:albumMetadataChoice.value||null,discard_source_fields:discardFields.value})}
  catch(e){error.value=e.message;busy.value=false;return}
  try{await l.refresh()}catch(e){l.fail(e)}
  l.notify('曲目记录已合并');busy.value=false
  if(props.sourceId)emit('close');else{selected.value=selected.value.filter(id=>id!==source.value.id);await list(page.value)}
}
onMounted(()=>props.sourceId?openSource(props.sourceId):list())
onBeforeUnmount(()=>{serial++;controller?.abort();if(associationContext&&extensions?.active.value?.context===associationContext)extensions.close();associationContext=null})
</script>
<template>
  <UiDialog :model-value="true" :title="source||sourceId?'合并记录':'失效曲目'" :dialog-class="source||sourceId?'track-merge-dialog merge-detail-dialog':'track-merge-dialog merge-index-dialog'" :busy="busy" @update:model-value="emit('close')">
    <div class="merge-body">
      <template v-if="!source&&!sourceId">
        <form class="merge-search" @submit.prevent="searchList"><input v-model="filter" class="field" placeholder="搜索失效曲目" aria-label="搜索失效曲目"><button class="btn" :disabled="loading"><Search class="ic"/>搜索</button></form>
        <div class="merge-filters" role="group" aria-label="个人数据筛选"><button v-for="f in filters" :key="f.id" type="button" class="btn" :class="{active:personalFilter===f.id}" :aria-pressed="personalFilter===f.id" :disabled="loading" @click="setPersonal(f.id)">{{f.label}} <span>{{counts[f.id]}}</span></button></div>
        <div class="merge-selection"><UiCheckbox :model-value="pageSelected" :disabled="loading||!rows.length" @update:model-value="togglePage">全选本页</UiCheckbox><span class="muted small">已选 {{selected.length}} 首</span><button v-if="selected.length" class="btn" @click="selected=[]">取消选择</button></div>
        <div v-if="rows.length" class="merge-list"><div v-for="t in rows" :key="t.id" class="merge-index-row"><UiCheckbox :model-value="selected.includes(t.id)" :aria-label="'选择 '+t.title" :disabled="loading" @update:model-value="toggle(t.id,$event)"/><button class="merge-row" :disabled="loading" @click="openSource(t.id)"><Cover class="merge-art" :cover="t.cover"/><span class="merge-row-text"><strong>{{t.title}}</strong><small>{{t.artist}} · {{t.album}}</small><small :title="t.rel">{{t.rel}}</small><small v-if="reasons[t.unavailable_reason]">{{reasons[t.unavailable_reason]}}</small></span><span v-if="t.has_personal_data" class="pill">有个人数据</span><span class="pill">{{t.related_count||0}} 个版本</span><ArrowRight class="ic merge-arrow"/></button><button class="icon-btn merge-remove" type="button" :disabled="loading" :aria-label="'移除失效 '+t.title" title="移除失效" @click="openRemoval([t.id])"><Trash2 class="ic"/></button></div></div>
        <p v-else-if="!loading&&!error" class="empty-state">没有失效曲目</p>
        <div v-if="total" class="merge-pages"><span class="merge-total">共 {{total}} 首</span><button class="btn" :disabled="!page||loading" @click="list(page-1)">上一页</button><span>{{page+1}} / {{Math.ceil(total/limit)}}</span><button class="btn" :disabled="(page+1)*limit>=total||loading" @click="list(page+1)">下一页</button></div>
      </template>
      <template v-if="source">
        <button v-if="!sourceId" class="btn merge-back" :disabled="busy||loading" @click="list(page)"><ArrowLeft class="ic"/>失效曲目</button>
        <div class="merge-compare">
          <div v-for="(t,i) in [source,target]" :key="i" class="merge-card" :class="{'merge-target':i===1&&t}">
            <div class="merge-card-label"><span>{{i?'保留曲目':'失效曲目'}}</span><Check v-if="i&&t" class="ic"/></div>
            <template v-if="t">
              <div class="merge-identity"><Cover class="merge-cover" :cover="t.cover"/><div><strong>{{t.title}}</strong><small>{{t.artist}}</small><small>{{t.album}}</small></div></div>
              <dl><dt>音源 / 规格</dt><dd>{{t.source}} · {{quality(t)}}</dd><dt>时长 / 曲序</dt><dd>{{time(t.duration)}} · {{t.disc||1}}-{{t.track||0}}</dd><dt>音乐库</dt><dd>{{t.root_name}}</dd><dt class="merge-path-label">路径</dt><dd class="merge-path">{{t.rel}}</dd><dt>收藏 / 播放</dt><dd>{{t.favorite?'已收藏':'未收藏'}} · {{t.plays}} 次</dd><dt>歌单</dt><dd>{{t.playlists.map(p=>p.name).join('、')||'—'}}</dd><dt>歌词偏移</dt><dd>{{t.offset_ms==null?'—':t.offset_ms+' ms'}}</dd><template v-for="(label,key) in metadataLabels" :key="key"><template v-if="t.track_meta?.meta?.[key]"><dt>{{label}}</dt><dd>{{t.track_meta.meta[key].join('、')||'—'}}</dd></template></template></dl>
            </template>
            <div v-else class="merge-placeholder"><Music2 class="ic"/>选择下方的可用曲目</div>
          </div>
        </div>
        <form class="merge-search" @submit.prevent="find()"><input v-model="search" class="field" placeholder="搜索其他可用曲目" aria-label="搜索其他可用曲目" :disabled="busy"><button class="btn" :disabled="loading||busy"><Search class="ic"/>搜索</button><button v-if="searching" type="button" class="btn" :disabled="busy||loading" @click="openSource(source.id)">同名版本</button></form>
        <div v-if="rows.length" class="merge-list"><button v-for="t in rows" :key="t.id" class="merge-row" :class="{selected:target?.id===t.id}" :aria-pressed="target?.id===t.id" :disabled="busy||loading" @click="select(t.id)"><Cover class="merge-art" :cover="t.cover"/><span class="merge-row-text"><strong>{{t.title}}</strong><small>{{t.artist}} · {{t.album}} · {{t.source}} · {{quality(t)}} · {{t.disc||1}}-{{t.track||0}}</small><small :title="t.rel">{{t.rel}}</small></span><Check v-if="target?.id===t.id" class="ic merge-check"/><ArrowRight v-else class="ic merge-arrow"/></button></div>
        <p v-else-if="!loading&&!error" class="empty-state">没有可用候选，可搜索其他曲目</p>
        <div v-if="searching&&candidateTotal>limit" class="merge-pages"><button class="btn" :disabled="!candidatePage||loading||busy" @click="find(candidatePage-1)">上一页</button><span>{{candidatePage+1}} / {{Math.ceil(candidateTotal/limit)}}</span><button class="btn" :disabled="(candidatePage+1)*limit>=candidateTotal||loading||busy" @click="find(candidatePage+1)">下一页</button></div>
        <div v-if="conflict" class="merge-offset"><strong>选择保留的歌词偏移</strong><label><input v-model="choice" type="radio" value="source" :disabled="busy">失效曲目 · {{source.offset_ms}} ms</label><label><input v-model="choice" type="radio" value="target" :disabled="busy">保留曲目 · {{target.offset_ms}} ms</label></div>
        <div v-if="metadataConflicts.length" class="merge-offset"><strong>选择保留的冲突元数据</strong><label><input v-model="metadataChoice" @change="discardFields=false" type="radio" value="source" :disabled="busy">失效曲目 · {{conflictNames(source)}}</label><label><input v-model="metadataChoice" @change="discardFields=false" type="radio" value="target" :disabled="busy">保留曲目 · {{conflictNames(target)}}</label></div>
        <section v-if="albumPlan?.has_data" class="merge-album-plan">
          <strong>专辑资料 · {{source.album}} → {{target.album}}</strong>
          <p class="muted small">旧专辑有 {{Object.keys(albumPlan.source.meta).length}} 项元数据、{{Object.keys(albumPlan.source.identifiers).length}} 个商品关联{{albumPlan.source.favorite?'及专辑收藏':''}}。</p>
          <p v-if="albumPlan.remaining" class="muted small">旧专辑还有 {{albumPlan.remaining}} 首曲目，保留原专辑资料。</p>
          <template v-else>
            <div class="merge-offset"><label><input v-model="albumChoice" @change="discardFields=false" type="radio" value="keep" :disabled="busy">保留旧专辑资料，稍后处理</label><label v-if="albumPlan.can_merge"><input v-model="albumChoice" @change="discardFields=false" type="radio" value="merge" :disabled="busy">确认同一专辑，合并资料及收藏</label></div>
            <p v-if="(albumPlan.identifier_conflicts.length||albumPlan.evidence_conflicts?.length)" class="error-text small">以下商品关联不同，暂时保留旧专辑资料：{{[...new Set([...albumPlan.identifier_conflicts,...(albumPlan.evidence_conflicts||[])])].join('、')}}</p>
            <div v-if="albumChoice==='merge'&&albumPlan.conflicts.length" class="merge-offset"><strong>选择保留的冲突专辑元数据</strong><label v-for="side in ['source','target']" :key="side"><input v-model="albumMetadataChoice" type="radio" :value="side" :disabled="busy">{{side==='source'?'旧专辑':'目标专辑'}} · {{albumPlan.conflicts.map(k=>albumLabels[k]+': '+albumValue(albumPlan[side],k)).join(' · ')}}</label></div>
          </template>
          <details><summary>专辑资料明细</summary><div v-for="side in ['source','target']" :key="side" class="merge-album-values"><strong>{{side==='source'?'旧专辑':'目标专辑'}}</strong><div v-for="(v,k) in albumPlan[side].meta" :key="k" class="small">{{albumLabels[k]||k}}：{{albumValue(albumPlan[side],k)}} · {{albumPlan[side].sources[k]}}</div><div v-for="(v,k) in albumPlan[side].identifiers" :key="k" class="small muted">{{k}}：{{Object.values(v).join(' / ')}}</div></div></details>
        </section>
        <div v-if="associationActions.length&&albumPlan&&(albumPlan.identifier_conflicts.length||albumPlan.evidence_conflicts?.length||provenanceConflicts.length)" class="merge-offset"><template v-for="side in ['source','target']" :key="side"><template v-if="Object.keys(albumPlan[side].identifiers).length"><button v-for="action in associationActions" :key="action.key" class="btn" :disabled="busy||loading" @click="openAssociation(action,side)">{{side==='source'?'旧专辑':'目标专辑'}}商品关联</button></template></template></div>
        <div v-if="provenanceConflicts.length" class="merge-album-plan"><strong class="error-text">曲目元数据的商品关联不一致</strong><p class="small">{{provenanceConflicts.map(k=>metadataLabels[k]).join('、')}} 的旧值无法沿用当前商品关联。</p><UiCheckbox v-model="discardFields" :disabled="busy">舍弃上述旧字段，保留目标值</UiCheckbox></div>
      </template>
      <p v-if="loading" class="muted small" role="status">正在加载…</p><p v-if="error" class="error-text small" role="alert">{{error}}</p>
      <p v-if="target" class="muted small">将失效记录的收藏、歌单、播放记录、歌词偏移及已保存的曲目元数据合并到所选曲目，并移除失效索引。音乐文件不变。原文件若重新入库，将作为独立曲目。</p>
    </div>
    <template #footer><button v-if="!source&&!sourceId" class="btn" :disabled="loading" @click="openRemoval(null)">一键清除</button><button v-if="!source&&!sourceId" class="btn" :disabled="loading||!selected.length" @click="openRemoval(selected.slice())">移除所选</button><button class="btn" :disabled="busy" @click="emit('close')">{{source?'取消':'关闭'}}</button><button v-if="source" class="btn primary" :disabled="busy||loading||!target||(conflict&&!choice)||(metadataConflicts.length&&!metadataChoice)||mergeBlocked" @click="merge">{{busy?'合并中…':'合并记录'}}</button></template>
  </UiDialog>
  <TrackRemoveDialog v-if="removal" :ids="removal.ids" @close="removal=null" @removed="removed"/>
</template>
<style scoped>
/* More specific than the shared dialog rules, independent of CSS load order. */
:global(.ui-dialog.track-merge-dialog){width:min(1080px,calc(100vw - 32px));max-height:calc(100dvh - 32px);overflow:hidden}
:global(.ui-dialog.merge-index-dialog){height:min(880px,calc(100dvh - 48px))}
:global(.ui-dialog.track-merge-dialog .ui-dialog-inner){display:flex;flex-direction:column;max-height:calc(100dvh - 34px);min-height:0;gap:14px}
:global(.ui-dialog.merge-index-dialog .ui-dialog-inner){height:100%;max-height:100%}
:global(.ui-dialog.track-merge-dialog .ui-dialog-head),:global(.ui-dialog.track-merge-dialog .ui-dialog-footer){flex:none}
:global(.ui-dialog.track-merge-dialog .ui-dialog-content){display:flex;flex:1 1 auto;min-height:0;overflow:auto;scrollbar-width:thin;scrollbar-color:var(--line2) transparent}
.merge-body{display:flex;flex-direction:column;gap:12px;min-width:0;width:100%;min-height:0}.merge-body .merge-search{display:flex;gap:8px;align-items:center;flex:none}.merge-search .field{flex:1;min-width:0}.merge-search .btn{flex:none}.merge-list{display:flex;flex-direction:column;gap:2px;flex:none;min-height:0;max-height:min(320px,36dvh);overflow:auto;scrollbar-width:thin;scrollbar-color:var(--line2) transparent;border:1px solid var(--line);border-radius:9px;padding:4px}
:global(.merge-index-dialog .merge-list){flex:1 1 auto;max-height:none}
.merge-row{display:flex;gap:10px;align-items:center;text-align:left;padding:7px;border:1px solid transparent;border-radius:6px;background:none;color:var(--text);width:100%;min-width:0;cursor:pointer;flex:none}.merge-row:hover,.merge-row.selected{background:var(--surface2);border-color:var(--line2)}.merge-row.selected{border-color:var(--accent)}.merge-art{width:42px;height:42px;flex:none;border-radius:5px}.merge-row-text{flex:1;min-width:0;display:grid;gap:3px}.merge-row-text strong,.merge-row-text small{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.merge-row-text strong{font-size:13px}.merge-row-text small{font-size:11px;color:var(--muted)}.merge-arrow,.merge-check{flex:none;color:var(--muted);width:15px}.merge-check{color:var(--accent)}.merge-pages{display:flex;align-items:center;justify-content:flex-end;gap:12px;color:var(--muted);font-size:12px;flex:none}.merge-total{margin-right:auto}.merge-back{align-self:flex-start}.merge-compare{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;flex:none}.merge-card{border:1px solid var(--line);border-radius:10px;padding:12px;min-width:0;display:grid;align-content:start;gap:10px}.merge-card.merge-target{border-color:var(--accent)}.merge-card-label{display:flex;justify-content:space-between;align-items:center;font-size:12px;color:var(--muted)}.merge-target .merge-card-label{color:var(--accent)}.merge-card-label .ic{width:16px;height:16px}.merge-identity{display:flex;gap:10px;align-items:center;min-width:0}.merge-cover{width:58px;height:58px;flex:none;border-radius:6px}.merge-identity>div{display:grid;gap:4px;min-width:0;overflow-wrap:anywhere}.merge-identity strong{font-size:14px}.merge-identity small{color:var(--muted);font-size:12px}.merge-card dl{display:grid;grid-template-columns:auto minmax(0,1fr);gap:7px 12px;font-size:12px;margin:0}.merge-card dt{color:var(--muted)}.merge-card dd{margin:0;overflow-wrap:anywhere}.merge-card .merge-path-label,.merge-card .merge-path{grid-column:1/-1}.merge-path{font-size:11px;color:var(--muted);line-height:1.45}.merge-placeholder{display:grid;place-content:center;justify-items:center;gap:8px;color:var(--muted);font-size:12px;min-height:100px;height:100%}.merge-placeholder .ic{width:25px;height:25px}.merge-offset{display:flex;flex-wrap:wrap;align-items:center;gap:8px 14px;font-size:12px}.merge-offset label{display:flex;gap:5px;align-items:center}.merge-body p{margin:0}@media(max-width:640px){.merge-compare{grid-template-columns:1fr}.merge-card{padding:10px}.merge-body .merge-search{flex-wrap:wrap}.merge-row .pill{font-size:10px}.merge-pages{gap:6px;flex-wrap:wrap}.merge-row{gap:7px;padding:6px}.merge-art{width:36px;height:36px}}
.merge-filters,.merge-selection{display:flex;align-items:center;gap:8px;flex:none;flex-wrap:wrap}.merge-filters .btn{font-size:12px;padding:5px 10px}.merge-filters .btn.active{border-color:var(--accent);color:var(--accent);background:var(--surface2)}.merge-filters .btn span{color:var(--muted);font-size:11px}.merge-selection{justify-content:flex-start}.merge-selection>.btn{margin-left:auto}.merge-index-row{display:flex;align-items:center;gap:6px;padding:0 5px;min-width:0;flex:none}.merge-index-row>.ui-checkbox,.merge-index-row>.merge-remove{flex:none}.merge-index-row>.merge-row{flex:1;width:auto}.merge-index-row .pill{white-space:nowrap}.merge-index-row .merge-remove{color:var(--muted)}.merge-index-row .merge-remove:hover{color:var(--text)}
@media(max-width:640px){.merge-index-row{gap:3px;padding:0 2px}.merge-index-row .merge-row{gap:5px;flex-wrap:wrap}.merge-index-row .merge-row-text{flex:1 1 calc(100% - 46px)}.merge-index-row .pill{font-size:10px}.merge-index-row .merge-arrow{margin-left:auto}}
.merge-album-plan{display:grid;gap:8px;border:1px solid var(--line);border-radius:9px;padding:10px;overflow-wrap:anywhere}.merge-album-values{display:grid;gap:4px;padding:6px 0}
</style>
