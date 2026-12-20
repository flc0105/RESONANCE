<script setup>
import {computed,ref,onMounted,onBeforeUnmount} from 'vue'
import {ArrowRight,Check} from 'lucide-vue-next'
import {api,query} from '../../../core/http/api'
import {useLibrary} from '../library'
import UiChoiceGroup from '../../../shared/ui/UiChoiceGroup.vue'
import UiSelect from '../../../shared/ui/UiSelect.vue'
import UiPagination from '../../../shared/ui/UiPagination.vue'
import UiSearchField from '../../../shared/ui/UiSearchField.vue'
import UiDialog from '../../../shared/ui/UiDialog.vue'
import Cover from './Cover.vue'
import {albumFields,trackFields} from '../../metadata/metadata-fields.js'
import {formatTrackValue} from '../../metadata/track-value.js'

const l=useLibrary(),rows=ref([]),total=ref(0),page=ref(0),search=ref(''),term=ref(''),selected=ref(null)
const targetId=ref(''),autoTargetId=ref(''),targetCandidates=ref([]),manualSearch=ref(''),manualCandidates=ref([]),targetSearching=ref(false)
const plan=ref(null),manualTargets=ref({}),trackChoices=ref({}),metadataChoice=ref(''),identifierChoices=ref({})
const loading=ref(false),busy=ref(false),error=ref('')
const limit=100,endpoint='/library/maintenance/albums',labels=Object.fromEntries(albumFields.map(f=>[f.key,f.label])),trackLabels=Object.fromEntries(trackFields.map(f=>[f.key,f.label]))
const choiceOptions=[{value:'source',label:'源记录'},{value:'target',label:'目标记录'}]
let serial=0,controller
const identifierValue=value=>JSON.stringify(value)
const metadataValue=value=>value&&typeof value==='object'?formatTrackValue(value)||'—':value==null||value===''?'—':String(value)
const albumPlan=computed(()=>plan.value?.album_plan)
const canTransfer=computed(()=>{
  if(!plan.value)return false
  const pairs=(plan.value.pairs||[]).filter(pair=>!pair.blocked_reason&&!pair.hidden_conflict)
  if(!pairs.length)return false
  for(const pair of pairs){
    const choice=trackChoices.value[pair.source.id]||{}
    if(pair.metadata_conflicts.length&&!choice.metadata_choice)return false
    if(pair.offset_conflict&&!choice.offset_choice)return false
  }
  if(albumPlan.value?.has_data&&!albumPlan.value.has_hidden_conflict){
    if(albumPlan.value.conflicts.length&&!metadataChoice.value)return false
    if((albumPlan.value.identifier_conflicts||[]).some(key=>!identifierChoices.value[key]))return false
  }
  return true
})
const targetOptions=sourceId=>{
  const used=new Set((plan.value?.source_tracks||[]).filter(t=>t.id!==sourceId&&t.target_id).map(t=>t.target_id))
  const current=plan.value?.source_tracks?.find(t=>t.id===sourceId)?.target_id
  return (plan.value?.target_tracks||[]).filter(t=>!used.has(t.id)||t.id===current)
}
const trackTargetOptions=sourceId=>[
  {value:'',label:'不迁移此曲目'},
  ...targetOptions(sourceId).map(t=>({value:t.id,label:`${t.disc||1}-${t.track||'—'} · ${t.title||'未知曲目'}`})),
]
function currentTarget(id){return plan.value?.source_tracks?.find(t=>t.id===id)?.target_id||''}
function setTrackChoice(id,key,value){
  trackChoices.value={...trackChoices.value,[id]:{...trackChoices.value[id],[key]:value}}
}
async function load(next=0){
  controller?.abort();controller=new AbortController();const n=++serial,signal=controller.signal
  loading.value=true;error.value=''
  try{
    const data=await api(endpoint+'?'+query({q:term.value,limit,offset:next*limit}),'GET',undefined,signal)
    if(n!==serial||signal.aborted)return
    rows.value=data.items;total.value=data.total;page.value=next
    if(!rows.value.length&&next>0&&next*limit>=data.total){await load(Math.max(0,Math.ceil(data.total/limit)-1));return}
  }catch(e){if(n===serial&&!signal.aborted)error.value=e.message}
  finally{if(n===serial)loading.value=false}
}
function searchList(){term.value=search.value.trim();return load()}
function refresh(){if(!busy.value&&!selected.value)return load(page.value)}
function resetPlan(){
  plan.value=null;manualTargets.value={};trackChoices.value={};metadataChoice.value='';identifierChoices.value={}
}
async function open(row){
  if(loading.value||busy.value)return
  selected.value=row;resetPlan();error.value='';targetId.value='';autoTargetId.value='';targetCandidates.value=[]
  manualSearch.value='';manualCandidates.value=[]
  controller?.abort();controller=new AbortController();const n=++serial,signal=controller.signal
  loading.value=true
  try{
    const result=await api(endpoint+'/'+encodeURIComponent(row.id)+'/targets','GET',undefined,signal)
    if(n!==serial||signal.aborted)return
    targetCandidates.value=result.items||[]
    const suggested=targetCandidates.value.find(item=>item.id===result.suggested_target_id)
    if(suggested){loading.value=false;await chooseTarget(suggested,true);return}
  }catch(e){if(n===serial&&!signal.aborted)error.value=e.message}
  finally{if(n===serial)loading.value=false}
}
async function preview(){
  if(!selected.value||!targetId.value||busy.value)return
  controller?.abort();controller=new AbortController();const n=++serial,signal=controller.signal
  loading.value=true;error.value='';plan.value=null;trackChoices.value={};metadataChoice.value='';identifierChoices.value={}
  const mappings=Object.entries(manualTargets.value).map(([source_id,target_id])=>({source_id,target_id}))
  try{
    const data=await api(endpoint+'/preview','POST',{old_id:selected.value.id,target_id:targetId.value,mappings},signal)
    if(n!==serial||signal.aborted)return
    plan.value=data
    trackChoices.value=Object.fromEntries((data.pairs||[]).map(pair=>[pair.source.id,{}]))
  }catch(e){if(n===serial&&!signal.aborted)error.value=e.message}
  finally{if(n===serial)loading.value=false}
}
async function setMapping(sourceId,value){
  manualTargets.value={...manualTargets.value,[sourceId]:value||null}
  await preview()
}
async function searchTargets(){
  const q=manualSearch.value.trim();if(!q||targetSearching.value||busy.value)return
  const sourceId=selected.value?.id
  targetSearching.value=true;error.value='';manualCandidates.value=[]
  try{
    const result=await api('/albums?'+query({q,limit:50,offset:0}),'GET')
    if(selected.value?.id!==sourceId)return
    manualCandidates.value=(result.items||[]).filter(item=>item.id!==sourceId)
  }catch(e){if(selected.value?.id===sourceId)error.value=e.message}
  finally{targetSearching.value=false}
}
async function chooseTarget(target,automatic=false){
  if(!target?.id||busy.value)return
  targetId.value=target.id;autoTargetId.value=automatic?target.id:'';manualTargets.value={};manualCandidates.value=[]
  await preview()
}
async function transfer(){
  if(!canTransfer.value||busy.value||!plan.value)return
  const current=plan.value;busy.value=true;error.value=''
  const mappings=Object.entries(manualTargets.value).map(([source_id,target_id])=>({source_id,target_id}))
  try{
    const result=await api(endpoint+'/transfer','POST',{old_id:current.source.id,target_id:current.target.id,signature:current.signature,
      metadata_choice:metadataChoice.value||null,identifier_choices:identifierChoices.value,mappings,choices:trackChoices.value})
    selected.value=null;resetPlan()
    const message=result.album_data_pending?'曲目已迁移，专辑资料保留，存在未解决的字段冲突':result.album_data_transferred?'专辑及曲目已迁移':`已迁移 ${result.moved_tracks||0} 首曲目`
    l.notify(message)
    try{await l.refresh()}catch(e){l.fail(e)}
    await load(page.value)
  }catch(e){error.value=e.message;plan.value=null}
  finally{busy.value=false}
}
function close(){
  if(busy.value)return
  controller?.abort();serial++;selected.value=null;resetPlan();targetId.value='';autoTargetId.value='';targetCandidates.value=[];manualCandidates.value=[];error.value='';loading.value=false
}
onMounted(()=>load())
onBeforeUnmount(()=>{serial++;controller?.abort()})
defineExpose({refresh,loading,busy,hasDialog:computed(()=>!!selected.value)})
</script>
<template>
  <div class="album-maintenance">
    <UiSearchField v-model="search" layout="text" class="album-search" :input-attrs="{class:'field',placeholder:'搜索专辑或艺术家', 'aria-label':'搜索专辑或艺术家'}" :submit-attrs="{class:'btn',disabled:loading||busy}" @submit="searchList"/>
    <div v-if="rows.length" class="album-list">
      <button v-for="r in rows" :key="r.id" type="button" class="album-row" :disabled="loading||busy" @click="open(r)">
        <Cover v-if="r.cover" class="album-cover" :cover="r.cover"/>
        <span v-else class="album-cover album-placeholder">♪</span>
        <span class="album-label">
          <strong>{{r.album||'未知专辑'}}</strong>
          <small>{{r.artist||'未知艺术家'}} · {{r.source||'Unknown'}}</small>
          <small>{{r.unavailable_tracks}} 首失效 · {{r.available_tracks}} 首仍可用 · 共 {{r.total_tracks}} 首</small>
          <small>{{r.metadata_count}} 项资料 · {{r.identifier_count}} 个商品关联<span v-if="r.favorite"> · 已收藏</span><span v-if="r.hidden"> · 含未启用字段</span></small>
        </span>
        <ArrowRight class="ic album-arrow"/>
      </button>
    </div>
    <p v-else-if="!loading&&!error" class="empty-state">没有失效专辑</p>
    <UiPagination v-if="total" class="album-pages" :page="page+1" :pages="Math.ceil(total/limit)" :disabled="loading||busy" @change="load($event-1)"><template #prefix><span class="muted small" style="margin-right:auto">共 {{total}} 张专辑</span></template></UiPagination>
    <p v-if="loading&&!selected" class="muted small" role="status">正在加载…</p><p v-if="error&&!selected" class="error-text small" role="alert">{{error}}</p>
    <UiDialog v-if="selected" :model-value="true" title="专辑迁移" dialog-class="album-transfer-dialog" :busy="busy" @update:model-value="close">
      <div class="album-transfer">
        <div class="album-transfer-source">
          <div><strong>{{selected.album||'未知专辑'}}</strong><small>{{selected.artist||selected.id}}<span v-if="selected.source"> · {{selected.source}}</span></small></div>
          <p class="muted small">{{selected.unavailable_tracks}} 首失效曲目，{{selected.available_tracks}} 首仍可用。</p>
        </div>
        <section class="album-target-section">
          <div class="album-target-heading"><strong>目标专辑</strong><span v-if="targetId" class="pill">{{targetId===autoTargetId?'自动匹配':'已选择'}}</span></div>
          <p v-if="loading&&!plan" class="muted small" role="status">正在匹配现有专辑…</p>
          <div v-if="targetCandidates.length" class="album-target-candidates">
            <button v-for="t in targetCandidates" :key="t.id" type="button" class="album-target-candidate" :class="{selected:targetId===t.id}" :aria-pressed="targetId===t.id" :disabled="busy||loading" @click="chooseTarget(t)">
              <Cover v-if="t.cover" :cover="t.cover" class="album-cover"/>
              <span v-else class="album-cover album-placeholder">♪</span>
              <span><strong>{{t.album}}</strong><small>{{t.albumartist||t.artist||'未知艺术家'}} · {{t.source||'Unknown'}} · {{t.tracks}} 首</small><small>{{t.id===selected.id?'当前专辑内的可用曲目':t.album_identity_match?'专辑名与艺术家一致':t.albumartist_match?'专辑艺术家一致':'按曲目名称、艺人及曲序匹配'}} · 自动匹配 {{t.matched_tracks}} / {{selected.unavailable_tracks}} 首曲目</small></span>
              <Check v-if="targetId===t.id" class="ic"/>
              <ArrowRight v-else class="ic"/>
            </button>
          </div>
          <p v-else-if="!loading" class="muted small">没有找到同名、同艺术家的可用专辑。</p>
          <details class="album-manual-search">
            <summary>手动查找其他目标专辑</summary>
            <div class="album-manual-search-body">
              <UiSearchField v-model="manualSearch" layout="text" :input-attrs="{class:'field',placeholder:'搜索现有专辑', 'aria-label':'搜索现有专辑'}" :submit-attrs="{class:'btn',disabled:targetSearching||busy||!manualSearch.trim()}" @submit="searchTargets"/>
              <p v-if="targetSearching" class="muted small">正在搜索…</p>
              <div v-if="manualCandidates.length" class="album-target-candidates">
                <button v-for="t in manualCandidates" :key="t.id" type="button" class="album-target-candidate" :disabled="busy||loading" @click="chooseTarget(t)">
                  <Cover v-if="t.cover" :cover="t.cover" class="album-cover"/>
                  <span v-else class="album-cover album-placeholder">♪</span>
                  <span><strong>{{t.album}}</strong><small>{{t.albumartist||t.artist||'未知艺术家'}} · {{t.source||'Unknown'}}</small></span>
                  <ArrowRight class="ic"/>
                </button>
              </div>
            </div>
          </details>
        </section>
        <template v-if="plan">
          <div class="album-compare">
            <div class="album-side"><span class="muted small">源专辑</span><strong>{{plan.source.album||'未知专辑'}}</strong><small>{{plan.source.artist||plan.source.id}} · {{plan.source.source||'Unknown'}}</small><small>{{Object.keys(plan.source.meta||{}).length}} 项资料 · {{Object.keys(plan.source.identifiers||{}).length}} 个商品关联</small></div>
            <div class="album-side"><span class="muted small">目标专辑</span><strong>{{plan.target.album||'未知专辑'}}</strong><small>{{plan.target.artist||'未知艺术家'}} · {{plan.target.source||'Unknown'}}</small><small>{{Object.keys(plan.target.meta||{}).length}} 项资料 · {{Object.keys(plan.target.identifiers||{}).length}} 个商品关联</small></div>
          </div>
          <p class="muted small">自动匹配 {{plan.matched}} 首 · 未匹配 {{plan.unmatched.length}} 首 · 阻止迁移 {{plan.blocked}} 首。未匹配曲目会留在源专辑。</p>
          <div class="album-track-matches">
            <div v-for="t in plan.source_tracks" :key="t.id" class="album-track-match">
              <span class="album-track-source"><strong>{{t.disc||1}}-{{t.track||'—'}} · {{t.title||'未知曲目'}}</strong><small>{{t.artist||'未知艺术家'}}</small></span>
              <UiSelect class="album-track-target" :model-value="currentTarget(t.id)" :options="trackTargetOptions(t.id)" :disabled="busy||loading" :aria-label="t.title+' 的目标曲目'" @update:model-value="setMapping(t.id,$event)"/>
              <small v-if="t.blocked_reason" class="error-text">{{t.blocked_reason}}</small>
              <small v-else-if="t.hidden_conflict" class="error-text">存在未启用元数据冲突</small>
              <div v-else-if="t.target_id&&(t.metadata_conflicts.length||t.offset_conflict)" class="album-track-choices">
                <strong v-if="t.metadata_conflicts.length">曲目元数据冲突：{{t.metadata_conflicts.map(k=>trackLabels[k]||k).join('、')}}</strong>
                <label v-if="t.metadata_conflicts.length"><span>保留</span><UiSelect :model-value="trackChoices[t.id]?.metadata_choice||''" :options="[{value:'',label:'请选择'},...choiceOptions]" :disabled="busy" :aria-label="t.title+' 元数据保留来源'" @update:model-value="setTrackChoice(t.id,'metadata_choice',$event)"/></label>
                <strong v-if="t.offset_conflict">歌词偏移不同</strong>
                <label v-if="t.offset_conflict"><span>保留</span><UiSelect :model-value="trackChoices[t.id]?.offset_choice||''" :options="[{value:'',label:'请选择'},...choiceOptions]" :disabled="busy" :aria-label="t.title+' 歌词偏移保留来源'" @update:model-value="setTrackChoice(t.id,'offset_choice',$event)"/></label>
              </div>
            </div>
          </div>
          <p v-if="plan.remaining" class="muted small">迁移后仍有 {{plan.remaining}} 首曲目留在源专辑，专辑自身资料会继续保留。</p>
          <template v-if="albumPlan?.has_data">
            <p v-if="plan.album_data_blocked" class="error-text small">专辑自身存在未启用字段冲突，曲目可以迁移，专辑资料会保留。</p>
            <template v-else>
              <div v-if="albumPlan.conflicts.length" class="album-conflict-group">
                <strong>专辑元数据冲突</strong>
                <p class="muted small">选择冲突字段的保留来源，其他无冲突字段自动合并。</p>
                <UiChoiceGroup label="专辑元数据保留来源" :items="[{id:'source',label:'保留源专辑'},{id:'target',label:'保留目标专辑'}]" :model-value="metadataChoice" :disabled="busy" @update:model-value="metadataChoice=$event"/>
              </div>
              <div v-if="albumPlan.identifier_conflicts.length" class="album-conflict-group">
                <strong>平台商品关联冲突</strong>
                <div v-for="provider in albumPlan.identifier_conflicts" :key="provider" class="album-identifier-conflict">
                  <strong>{{provider}}</strong>
                  <UiChoiceGroup :label="provider+' 商品关联保留来源'" :items="[{id:'source',label:'源专辑 · '+identifierValue(albumPlan.source.identifiers[provider])},{id:'target',label:'目标专辑 · '+identifierValue(albumPlan.target.identifiers[provider])}]" :model-value="identifierChoices[provider]||''" :disabled="busy" @update:model-value="identifierChoices={...identifierChoices,[provider]:$event}"/>
                </div>
              </div>
            </template>
          </template>
          <details class="album-details"><summary>专辑资料明细</summary><div v-for="side in ['source','target']" :key="side" class="album-detail-side"><strong>{{side==='source'?'源专辑':'目标专辑'}}</strong><div v-for="(value,key) in plan[side].meta" :key="key" class="small">{{labels[key]||key}}：{{metadataValue(value)}} · {{plan[side].sources[key]||'—'}}</div><div v-for="(value,key) in plan[side].identifiers" :key="'id-'+key" class="small">商品关联 · {{key}}：{{identifierValue(value)}}</div><p v-if="plan[side].favorite" class="small">已收藏</p></div></details>
        </template>
        <p v-if="loading&&plan" class="muted small" role="status">正在读取专辑资料…</p><p v-if="error" class="error-text small" role="alert">{{error}}</p>
      </div>
      <template #footer><button class="btn" :disabled="busy" @click="close">取消</button><button class="btn primary" :disabled="busy||loading||!canTransfer" @click="transfer">{{busy?'迁移中…':'确认迁移'}}</button></template>
    </UiDialog>
  </div>
</template>
<style scoped>
.album-maintenance{display:flex;flex:1 1 auto;flex-direction:column;gap:12px;min-height:0;min-width:0}
.album-search,.album-pages{display:flex;align-items:center;gap:8px;flex:none;flex-wrap:wrap}
.album-search :deep(.field){flex:1;min-width:0}
.album-list{border:1px solid var(--line);border-radius:9px;padding:4px;flex:1 1 auto;min-height:0;overflow:auto;scrollbar-width:thin;scrollbar-color:var(--line2) transparent}
.album-row{display:flex;align-items:center;gap:10px;width:100%;padding:8px;border:1px solid transparent;border-bottom-color:var(--line);border-radius:6px;background:none;color:var(--text);text-align:left;cursor:pointer}
.album-row:last-child{border-bottom-color:transparent}.album-row:hover:not(:disabled){background:var(--surface2);border-color:var(--line2)}.album-row:disabled{opacity:.6;cursor:default}
.album-cover{width:48px;height:48px;flex:none;border-radius:5px}.album-placeholder{display:grid;place-items:center;background:var(--surface2);color:var(--muted);font-size:20px}
.album-label{display:grid;gap:3px;flex:1;min-width:0}.album-label strong,.album-label small{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.album-label strong{font-size:13px}.album-label small{font-size:11px;color:var(--muted)}
.album-arrow{width:15px;flex:none;color:var(--muted)}.album-pages{justify-content:flex-end}
.album-transfer{display:grid;gap:12px;min-width:0}.album-transfer-source{display:grid;gap:5px}.album-transfer-source>div{display:grid;gap:3px}.album-transfer-source small{color:var(--muted);font-size:12px}.album-transfer p{margin:0}
.album-target-section{display:grid;gap:8px}.album-target-heading{display:flex;align-items:center;justify-content:space-between;gap:8px}.album-target-candidates{display:grid;gap:3px;max-height:240px;overflow:auto;border:1px solid var(--line);border-radius:8px;padding:4px}
.album-target-candidate{display:flex;align-items:center;gap:8px;padding:7px;border:1px solid transparent;border-radius:6px;background:none;color:var(--text);text-align:left;cursor:pointer}.album-target-candidate:hover,.album-target-candidate.selected{background:var(--surface2);border-color:var(--line2)}.album-target-candidate>span{display:grid;gap:3px;flex:1;min-width:0}.album-target-candidate strong{font-size:12px}.album-target-candidate small{font-size:11px;color:var(--muted)}
.album-manual-search{font-size:12px}.album-manual-search summary{cursor:pointer;color:var(--muted)}.album-manual-search-body{display:grid;gap:8px;padding-top:8px}
.album-compare{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}.album-side{display:grid;gap:4px;min-width:0;padding:10px;border:1px solid var(--line);border-radius:8px;overflow-wrap:anywhere}.album-side strong{font-size:13px}.album-side small{font-size:11px;color:var(--muted)}
.album-track-matches{display:grid;gap:6px;max-height:360px;overflow:auto}.album-track-match{display:grid;grid-template-columns:minmax(0,1fr) minmax(180px,1fr);gap:6px 10px;padding:8px;border:1px solid var(--line);border-radius:7px}
.album-track-source{display:grid;gap:3px;min-width:0}.album-track-source strong{font-size:12px;overflow-wrap:anywhere}.album-track-source small{font-size:11px;color:var(--muted)}.album-track-target{min-width:0;width:100%;font-size:12px}
.album-track-choices{grid-column:1/-1;display:grid;gap:6px;font-size:11px}.album-track-choices label{display:flex;align-items:center;gap:8px}.album-track-choices label span{color:var(--muted)}
.album-conflict-group{display:grid;gap:8px;padding:10px;border:1px solid var(--line);border-radius:8px;font-size:12px}.album-identifier-conflict{display:grid;gap:6px;padding:8px;border:1px solid var(--line);border-radius:7px}
.album-details{font-size:12px}.album-detail-side{display:grid;gap:4px;padding:8px 0;border-bottom:1px solid var(--line);overflow-wrap:anywhere}.album-detail-side:last-child{border-bottom:0}
@media(max-width:640px){.album-row{gap:6px;padding:6px}.album-cover{width:38px;height:38px}.album-compare{grid-template-columns:1fr}.album-track-match{grid-template-columns:1fr}}
</style>
