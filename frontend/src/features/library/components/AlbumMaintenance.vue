<script setup>
import {computed,ref,onMounted,onBeforeUnmount} from 'vue'
import {ArrowRight,Check,ChevronDown,ChevronRight,Disc3,Music2,Trash2} from 'lucide-vue-next'
import {api,query} from '../../../core/http/api'
import {useLibrary} from '../library'
import UiChoiceGroup from '../../../shared/ui/UiChoiceGroup.vue'
import UiSelect from '../../../shared/ui/UiSelect.vue'
import UiCheckbox from '../../../shared/ui/UiCheckbox.vue'
import UiPagination from '../../../shared/ui/UiPagination.vue'
import UiSearchField from '../../../shared/ui/UiSearchField.vue'
import UiDialog from '../../../shared/ui/UiDialog.vue'
import Cover from './Cover.vue'
import TrackRemoveDialog from './TrackRemoveDialog.vue'
import {albumFields,trackFields} from '../../metadata/metadata-fields.js'
import {formatTrackValue} from '../../metadata/track-value.js'

const emit=defineEmits(['merge-track'])
const l=useLibrary(),rows=ref([]),total=ref(0),page=ref(0),search=ref(''),term=ref(''),selected=ref(null)
const personalFilter=ref('all'),albumCounts=ref({all:0,personal:0,empty:0}),unassigned=ref({total:0,counts:{all:0,personal:0,empty:0}})
const expanded=ref([]),groupTracks=ref({}),groupKnownIds=ref({}),selectedTrackIds=ref([]),groupAllSelected=ref({}),selectionBusy=ref(false),removal=ref(null)
const targetId=ref(''),autoTargetId=ref(''),targetCandidates=ref([]),manualSearch=ref(''),manualCandidates=ref([]),targetSearching=ref(false)
const plan=ref(null),manualTargets=ref({}),trackChoices=ref({}),metadataChoice=ref(''),identifierChoices=ref({})
const loading=ref(false),busy=ref(false),error=ref('')
const limit=100,selectLimit=500,endpoint='/library/maintenance/albums',labels=Object.fromEntries(albumFields.map(f=>[f.key,f.label])),trackLabels=Object.fromEntries(trackFields.map(f=>[f.key,f.label]))
const filters=[{id:'all',label:'全部'},{id:'personal',label:'有个人数据'},{id:'empty',label:'无个人数据'}]
const reasons={missing:'文件不存在',removed:'音乐库已移除',offline:'音乐库离线',present:'原文件仍存在',unknown:'无法确认文件状态'}
const choiceOptions=[{value:'source',label:'源记录'},{value:'target',label:'目标记录'}]
const identifierValue=value=>JSON.stringify(value)
const metadataValue=value=>value&&typeof value==='object'?formatTrackValue(value)||'—':value==null||value===''?'—':String(value)
const albumPlan=computed(()=>plan.value?.album_plan)
const unassignedRow=computed(()=>({id:null,album:'未归属专辑',artist:'',source:'',cover:'',unavailable_tracks:unassigned.value.total,total_tracks:unassigned.value.total}))
const panelBusy=computed(()=>busy.value||selectionBusy.value)
const panelLoading=computed(()=>loading.value||Object.values(groupTracks.value).some(group=>group.loading))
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
let serial=0,controller,groupSerial=0
const groupControllers=new Map()
function groupKey(row){return row?.id==null?'__unassigned__':String(row.id)}
function groupEndpoint(key){return key==='__unassigned__'?'/library/maintenance/unassigned-tracks':endpoint+'/'+encodeURIComponent(key)+'/tracks'}
function groupPersonal(key){return key==='__unassigned__'?personalFilter.value:'all'}
function groupItems(key){return groupTracks.value[key]?.items||[]}
function groupTotal(key){return groupTracks.value[key]?.total||0}
function groupPage(key){return groupTracks.value[key]?.page||0}
function groupLoading(key){return !!groupTracks.value[key]?.loading}
function groupError(key){return groupTracks.value[key]?.error||''}
function groupExpanded(key){return expanded.value.includes(key)}
function groupPageSelected(key){const items=groupItems(key);return items.length>0&&items.every(item=>selectedTrackIds.value.includes(item.id))}
function groupPageMixed(key){const items=groupItems(key);return items.some(item=>selectedTrackIds.value.includes(item.id))&&!groupPageSelected(key)}
function groupSelected(key){if(groupAllSelected.value[key])return true;const ids=groupKnownIds.value[key]||[];return ids.length>0&&ids.length===groupTotal(key)&&ids.every(id=>selectedTrackIds.value.includes(id))}
function groupIndeterminate(key){return !groupSelected(key)&&(groupKnownIds.value[key]||groupItems(key).map(item=>item.id)).some(id=>selectedTrackIds.value.includes(id))}
function abortGroups(){for(const request of groupControllers.values())request.controller.abort();groupControllers.clear()}
function clearGroups(){abortGroups();groupTracks.value={};groupKnownIds.value={};expanded.value=[];selectedTrackIds.value=[];groupAllSelected.value={}}
async function load(next=0){
  controller?.abort();controller=new AbortController();const n=++serial,signal=controller.signal
  loading.value=true;error.value=''
  try{
    const data=await api(endpoint+'?'+query({q:term.value,personal:personalFilter.value,limit,offset:next*limit}),'GET',undefined,signal)
    if(n!==serial||signal.aborted)return
    rows.value=data.items;total.value=data.total;page.value=next;albumCounts.value=data.counts||{all:0,personal:0,empty:0}
    unassigned.value=data.unassigned||{total:0,counts:{all:0,personal:0,empty:0}}
    if(!rows.value.length&&next>0&&next*limit>=data.total){await load(Math.max(0,Math.ceil(data.total/limit)-1));return}
  }catch(e){if(n===serial&&!signal.aborted)error.value=e.message}
  finally{if(n===serial)loading.value=false}
}
function searchList(){term.value=search.value.trim();clearGroups();return load(0)}
function setPersonal(value){if(personalFilter.value===value)return;personalFilter.value=value;clearGroups();return load(0)}
async function loadGroup(key,next=0){
  const previous=groupControllers.get(key);previous?.controller.abort()
  const request={controller:new AbortController(),serial:++groupSerial};groupControllers.set(key,request)
  const signal=request.controller.signal,current=groupTracks.value[key]||{}
  groupTracks.value={...groupTracks.value,[key]:{...current,loading:true,error:''}}
  const personal=groupPersonal(key),params={q:term.value,personal,limit,offset:next*limit}
  try{
    const result=await api(groupEndpoint(key)+'?'+query(params),'GET',undefined,signal)
    if(groupControllers.get(key)!==request||signal.aborted)return
    groupTracks.value={...groupTracks.value,[key]:{items:result.items||[],total:result.total||0,counts:result.counts||{},page:next,loading:false,error:'',query:term.value,personal}}
    groupKnownIds.value={...groupKnownIds.value,[key]:[...new Set([...(groupKnownIds.value[key]||[]),...(result.items||[]).map(item=>item.id)])]}
    if(!(result.items||[]).length&&next>0&&next*limit>=result.total)await loadGroup(key,Math.max(0,Math.ceil(result.total/limit)-1))
  }catch(e){if(groupControllers.get(key)===request&&!signal.aborted)groupTracks.value={...groupTracks.value,[key]:{...groupTracks.value[key],loading:false,error:e.message}}}
  finally{if(groupControllers.get(key)===request)groupControllers.delete(key)}
}
async function toggleExpanded(row){
  if(loading.value||selectionBusy.value||busy.value)return
  const key=groupKey(row)
  if(groupExpanded(key)){expanded.value=expanded.value.filter(item=>item!==key);return}
  expanded.value=[...expanded.value,key]
  const current=groupTracks.value[key]
  if(!current||current.query!==term.value||current.personal!==groupPersonal(key))await loadGroup(key,0)
}
async function fetchGroupIds(key,searchTerm=term.value,remember=true){
  const ids=[];let offset=0,totalCount=0
  do{
    const params={q:searchTerm,personal:groupPersonal(key),limit:selectLimit,offset}
    const result=await api(groupEndpoint(key)+'?'+query(params))
    ids.push(...(result.items||[]).map(item=>item.id));totalCount=result.total||0;offset+=(result.items||[]).length
  }while(offset<totalCount)
  if(remember&&searchTerm===term.value)groupKnownIds.value={...groupKnownIds.value,[key]:ids}
  return ids
}
async function toggleGroupSelection(row,value){
  if(selectionBusy.value||panelLoading.value||busy.value)return
  const key=groupKey(row);selectionBusy.value=true;error.value=''
  try{
    const ids=await fetchGroupIds(key)
    const next=new Set(selectedTrackIds.value)
    if(value)for(const id of ids)next.add(id)
    else for(const id of ids)next.delete(id)
    selectedTrackIds.value=[...next]
    groupAllSelected.value={...groupAllSelected.value,[key]:!!value}
  }catch(e){error.value=e.message}
  finally{selectionBusy.value=false}
}
function toggleTrack(id,value,key){
  const next=new Set(selectedTrackIds.value)
  if(value)next.add(id);else next.delete(id)
  selectedTrackIds.value=[...next]
  if(!value&&groupAllSelected.value[key])groupAllSelected.value={...groupAllSelected.value,[key]:false}
}
function toggleGroupPage(key,value){
  const next=new Set(selectedTrackIds.value)
  for(const item of groupItems(key)){if(value)next.add(item.id);else next.delete(item.id)}
  selectedTrackIds.value=[...next]
  if(!value&&groupAllSelected.value[key])groupAllSelected.value={...groupAllSelected.value,[key]:false}
}
function openRemoval(ids){if(!panelBusy.value&&!panelLoading.value)removal.value={ids}}
async function cleanAlbum(row){
  if(panelBusy.value||panelLoading.value)return
  const key=String(row.id);selectionBusy.value=true;error.value=''
  let ids=[]
  try{ids=await fetchGroupIds(key,'',false)}
  catch(e){error.value=e.message}
  finally{selectionBusy.value=false}
  if(ids.length)openRemoval(ids)
}
async function removed(ids){
  const removedIds=new Set(ids||[])
  selectedTrackIds.value=selectedTrackIds.value.filter(id=>!removedIds.has(id));groupAllSelected.value={};removal.value=null
  await refresh()
}
function trackMerged(id){selectedTrackIds.value=selectedTrackIds.value.filter(value=>value!==id);groupAllSelected.value={};groupKnownIds.value=Object.fromEntries(Object.entries(groupKnownIds.value).map(([key,ids])=>[key,ids.filter(value=>value!==id)]))}
async function refresh(){
  if(panelBusy.value||selected.value||removal.value)return
  const openKeys=expanded.value.slice()
  await load(page.value)
  const valid=new Set(rows.value.map(row=>String(row.id)))
  if(unassigned.value.total)valid.add('__unassigned__')
  expanded.value=openKeys.filter(key=>valid.has(key))
  for(const key of expanded.value){const state=groupTracks.value[key];await loadGroup(key,state?.page||0)}
}
function currentTarget(id){return plan.value?.source_tracks?.find(t=>t.id===id)?.target_id||''}
function setTrackChoice(id,key,value){trackChoices.value={...trackChoices.value,[id]:{...trackChoices.value[id],[key]:value}}}
function resetPlan(){plan.value=null;manualTargets.value={};trackChoices.value={};metadataChoice.value='';identifierChoices.value={}}
async function open(row){
  if(loading.value||busy.value||selectionBusy.value)return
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
async function setMapping(sourceId,value){manualTargets.value={...manualTargets.value,[sourceId]:value||null};await preview()}
async function searchTargets(){
  const q=manualSearch.value.trim();if(!q||targetSearching.value||busy.value)return
  const sourceId=selected.value?.id
  targetSearching.value=true;error.value='';manualCandidates.value=[]
  try{
    const result=await api(endpoint+'/search?'+query({q,limit:50,offset:0}),'GET')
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
    const movedIds=new Set((current.pairs||[]).filter(pair=>!pair.blocked_reason&&!pair.hidden_conflict).map(pair=>pair.source.id))
    selectedTrackIds.value=selectedTrackIds.value.filter(id=>!movedIds.has(id));groupAllSelected.value={};groupKnownIds.value=Object.fromEntries(Object.entries(groupKnownIds.value).map(([key,ids])=>[key,ids.filter(id=>!movedIds.has(id))]))
    selected.value=null;resetPlan()
    const message=result.album_data_pending?'曲目已迁移，专辑资料保留，存在未解决的字段冲突':result.album_data_transferred?'专辑及曲目已迁移':`已迁移 ${result.moved_tracks||0} 首曲目`
    l.notify(message)
    try{await l.refresh()}catch(e){l.fail(e)}
    busy.value=false
    await refresh()
  }catch(e){error.value=e.message;plan.value=null;busy.value=false}
}
function close(){
  if(busy.value)return
  controller?.abort();serial++;selected.value=null;resetPlan();targetId.value='';autoTargetId.value='';targetCandidates.value=[];manualCandidates.value=[];error.value='';loading.value=false
}
onMounted(()=>load())
onBeforeUnmount(()=>{serial++;controller?.abort();abortGroups()})
defineExpose({refresh,trackMerged,loading:panelLoading,busy:panelBusy,hasDialog:computed(()=>!!selected.value||!!removal.value)})
</script>
<template>
  <div class="album-maintenance">
    <UiSearchField v-model="search" layout="text" class="album-search" :input-attrs="{class:'field',placeholder:'搜索专辑、曲目或艺术家','aria-label':'搜索专辑、曲目或艺术家'}" :submit-attrs="{class:'btn',disabled:loading||selectionBusy||busy}" :show-clear="!!search" :clear-attrs="{class:'btn','aria-label':'清除搜索'}" @submit="searchList" @clear="search='';searchList()"/>
    <UiChoiceGroup class="album-filters" label="个人数据筛选" :items="filters" :model-value="personalFilter" :disabled="loading||selectionBusy||busy" @update:model-value="setPersonal"><template #default="{item}">{{item.label}} <span>{{albumCounts[item.id]||0}}</span></template></UiChoiceGroup>
    <div class="album-selection">
      <span class="muted small">已选 {{selectedTrackIds.length}} 首曲目</span>
      <button v-if="selectedTrackIds.length" class="btn" :disabled="selectionBusy||busy" @click="selectedTrackIds=[];groupAllSelected={}">取消选择</button>
      <button class="btn" :disabled="panelLoading||selectionBusy||busy" @click="openRemoval(null)">一键清除</button>
      <button v-if="selectedTrackIds.length" class="btn primary" :disabled="selectionBusy||busy" @click="openRemoval(selectedTrackIds.slice())">移除所选</button>
    </div>
    <div v-if="rows.length||unassigned.total" class="album-tree">
      <section v-if="unassigned.total" class="album-group album-group-unassigned">
        <div class="album-row">
          <UiCheckbox :model-value="groupSelected('__unassigned__')" :indeterminate="groupIndeterminate('__unassigned__')" :disabled="panelLoading||selectionBusy||busy" aria-label="选择未归属专辑中的曲目" @update:model-value="toggleGroupSelection(unassignedRow,$event)"/>
          <button type="button" class="album-row-main" :aria-expanded="groupExpanded('__unassigned__')" :disabled="loading||selectionBusy||busy" @click="toggleExpanded(unassignedRow)">
            <span class="album-cover album-placeholder"><Music2 class="ic"/></span>
            <span class="album-label"><strong>未归属专辑</strong><small>{{unassigned.total}} 首符合筛选的失效曲目 · 没有专辑关联</small></span>
            <ChevronDown v-if="groupExpanded('__unassigned__')" class="album-arrow"/><ChevronRight v-else class="album-arrow"/>
          </button>
        </div>
        <div v-if="groupExpanded('__unassigned__')" class="album-children">
          <div class="album-child-head"><UiCheckbox :model-value="groupPageSelected('__unassigned__')" :indeterminate="groupPageMixed('__unassigned__')" :disabled="groupLoading('__unassigned__')||!groupItems('__unassigned__').length" @update:model-value="toggleGroupPage('__unassigned__',$event)">全选本页</UiCheckbox><span class="muted small">共 {{groupTotal('__unassigned__')}} 首</span></div>
          <div v-for="t in groupItems('__unassigned__')" :key="t.id" class="album-track-row">
            <UiCheckbox :model-value="selectedTrackIds.includes(t.id)" :disabled="groupLoading('__unassigned__')||selectionBusy||busy" :aria-label="'选择 '+t.title" @update:model-value="toggleTrack(t.id,$event,'__unassigned__')"/>
            <button type="button" class="album-track-main" :disabled="groupLoading('__unassigned__')||selectionBusy||busy||!t.has_personal_data" :title="t.has_personal_data?'单曲精细迁移':'没有需要迁移的个人数据'" @click="emit('merge-track',t.id)"><Cover class="album-track-cover" :cover="t.cover"/><span class="album-track-label"><strong>{{t.title}}</strong><small>{{t.artist}} · {{t.source||'Unknown'}} · {{t.disc||1}}-{{t.track||'—'}}</small><small :title="t.rel">{{t.rel}}</small><small v-if="reasons[t.unavailable_reason]" :class="t.unavailable_reason==='offline'||t.unavailable_reason==='unknown'||t.unavailable_reason==='present'?'error-text':''">{{reasons[t.unavailable_reason]}}</small></span><span v-if="t.has_personal_data" class="pill">有个人数据</span><span class="pill">{{t.related_count||0}} 个版本</span><ArrowRight class="ic album-arrow"/></button>
            <button class="icon-btn album-track-remove" type="button" :disabled="groupLoading('__unassigned__')||selectionBusy||busy" :aria-label="'移除失效 '+t.title" title="移除失效" @click="openRemoval([t.id])"><Trash2 class="ic"/></button>
          </div>
          <p v-if="groupLoading('__unassigned__')" class="muted small" role="status">正在加载曲目…</p><p v-else-if="groupError('__unassigned__')" class="error-text small" role="alert">{{groupError('__unassigned__')}}</p><p v-else-if="!groupItems('__unassigned__').length" class="muted small">没有符合条件的失效曲目</p>
          <UiPagination v-if="groupTotal('__unassigned__')>limit" class="album-child-pages" :page="groupPage('__unassigned__')+1" :pages="Math.ceil(groupTotal('__unassigned__')/limit)" :disabled="groupLoading('__unassigned__')" @change="loadGroup('__unassigned__',$event-1)"/>
        </div>
      </section>
      <section v-for="r in rows" :key="r.id" class="album-group">
        <div class="album-row">
          <UiCheckbox :model-value="groupSelected(String(r.id))" :indeterminate="groupIndeterminate(String(r.id))" :disabled="panelLoading||selectionBusy||busy||!r.filtered_unavailable_tracks" :aria-label="'选择 ' + r.album + ' 的失效曲目'" @update:model-value="toggleGroupSelection(r,$event)"/>
          <button type="button" class="album-row-main" :aria-expanded="groupExpanded(String(r.id))" :disabled="loading||selectionBusy||busy" @click="toggleExpanded(r)">
            <Cover v-if="r.cover" class="album-cover" :cover="r.cover"/><span v-else class="album-cover album-placeholder"><Disc3 class="ic"/></span>
            <span class="album-label"><strong>{{r.album||'未知专辑'}}</strong><small>{{r.artist||'未知艺术家'}} · {{r.source||'Unknown'}}</small><small>{{r.unavailable_tracks}} 首失效 · {{r.available_tracks}} 首仍可用 · 共 {{r.total_tracks}} 首</small><small>{{r.personal_tracks}} 首曲目有个人数据 · {{r.metadata_count}} 项专辑资料 · {{r.identifier_count}} 个商品关联<span v-if="r.favorite"> · 已收藏</span><span v-if="r.hidden"> · 含未启用字段</span><span v-if="r.has_data&&r.available_tracks"> · 专辑资料保留在现有曲目</span></small></span>
            <ChevronDown v-if="groupExpanded(String(r.id))" class="album-arrow"/><ChevronRight v-else class="album-arrow"/>
          </button>
          <button v-if="r.has_personal_data" type="button" class="btn album-transfer-button" :disabled="panelLoading||busy||selectionBusy" @click="open(r)">整专辑迁移</button>
          <button v-else type="button" class="btn album-transfer-button" :disabled="panelLoading||busy||selectionBusy" @click="cleanAlbum(r)">清理</button>
        </div>
        <div v-if="groupExpanded(String(r.id))" class="album-children">
          <div class="album-child-head"><UiCheckbox :model-value="groupPageSelected(String(r.id))" :indeterminate="groupPageMixed(String(r.id))" :disabled="groupLoading(String(r.id))||!groupItems(String(r.id)).length" @update:model-value="toggleGroupPage(String(r.id),$event)">全选本页</UiCheckbox><span class="muted small">共 {{groupTotal(String(r.id))}} 首</span></div>
          <div v-for="t in groupItems(String(r.id))" :key="t.id" class="album-track-row">
            <UiCheckbox :model-value="selectedTrackIds.includes(t.id)" :disabled="groupLoading(String(r.id))||selectionBusy||busy" :aria-label="'选择 '+t.title" @update:model-value="toggleTrack(t.id,$event,String(r.id))"/>
            <button type="button" class="album-track-main" :disabled="groupLoading(String(r.id))||selectionBusy||busy||!t.has_personal_data" :title="t.has_personal_data?'单曲精细迁移':'没有需要迁移的个人数据'" @click="emit('merge-track',t.id)"><Cover class="album-track-cover" :cover="t.cover"/><span class="album-track-label"><strong>{{t.title}}</strong><small>{{t.artist}} · {{t.source||r.source||'Unknown'}} · {{t.disc||1}}-{{t.track||'—'}}</small><small :title="t.rel">{{t.rel}}</small><small v-if="reasons[t.unavailable_reason]" :class="t.unavailable_reason==='offline'||t.unavailable_reason==='unknown'||t.unavailable_reason==='present'?'error-text':''">{{reasons[t.unavailable_reason]}}</small></span><span v-if="t.has_personal_data" class="pill">有个人数据</span><span class="pill">{{t.related_count||0}} 个版本</span><ArrowRight class="ic album-arrow"/></button>
            <button class="icon-btn album-track-remove" type="button" :disabled="groupLoading(String(r.id))||selectionBusy||busy" :aria-label="'移除失效 '+t.title" title="移除失效" @click="openRemoval([t.id])"><Trash2 class="ic"/></button>
          </div>
          <p v-if="groupLoading(String(r.id))" class="muted small" role="status">正在加载曲目…</p><p v-else-if="groupError(String(r.id))" class="error-text small" role="alert">{{groupError(String(r.id))}}</p><p v-else-if="!groupItems(String(r.id)).length" class="muted small">没有符合条件的失效曲目</p>
          <UiPagination v-if="groupTotal(String(r.id))>limit" class="album-child-pages" :page="groupPage(String(r.id))+1" :pages="Math.ceil(groupTotal(String(r.id))/limit)" :disabled="groupLoading(String(r.id))" @change="loadGroup(String(r.id),$event-1)"/>
        </div>
      </section>
    </div>
    <p v-else-if="!loading&&!error" class="empty-state">没有失效专辑或曲目</p>
    <UiPagination v-if="total" class="album-pages" :page="page+1" :pages="Math.ceil(total/limit)" :disabled="loading||busy||selectionBusy" @change="load($event-1)"><template #prefix><span class="muted small" style="margin-right:auto">共 {{total}} 张专辑</span></template></UiPagination>
    <p v-if="loading&&!selected" class="muted small" role="status">正在加载…</p><p v-if="error&&!selected" class="error-text small" role="alert">{{error}}</p>
    <UiDialog v-if="selected" :model-value="true" title="专辑迁移" dialog-class="album-transfer-dialog" :busy="busy" @update:model-value="close">
      <div class="album-transfer">
        <section class="album-transfer-overview">
          <div class="album-transfer-heading">
            <strong>{{selected.album||'未知专辑'}}</strong>
            <small>{{selected.artist||selected.id}}<span v-if="selected.source"> · {{selected.source}}</span></small>
          </div>
          <div v-if="!plan" class="album-transfer-stats">
            <span class="album-stat"><strong>{{selected.unavailable_tracks}}</strong><small>失效曲目</small></span>
            <span class="album-stat"><strong>{{selected.available_tracks}}</strong><small>仍可用</small></span>
            <span class="album-stat"><strong>{{selected.personal_tracks}}</strong><small>有个人数据</small></span>
            <span class="album-stat"><strong>{{selected.metadata_count}}</strong><small>项专辑资料</small></span>
            <span class="album-stat"><strong>{{selected.identifier_count}}</strong><small>个商品关联</small></span>
            <span v-if="selected.favorite" class="album-stat"><strong>已收藏</strong></span>
            <span v-if="selected.hidden" class="album-stat"><strong>有</strong><small>未启用字段</small></span>
          </div>
          <div v-if="!plan" class="album-location-list">
            <div v-for="location in selected.locations||[]" :key="location.library_id+':'+location.path" class="album-location-item">
              <span class="album-location-library">音乐库：{{location.library_name}}</span>
              <div class="album-location-path-row"><span class="album-location-path-label">路径</span><span class="album-location-path" :title="location.path">{{location.path}}</span></div>
              <details class="album-location-full"><summary>完整路径</summary><code>{{location.path}}</code></details>
            </div>
            <small v-if="!selected.locations?.length" class="muted">未找到所属音乐库目录</small>
          </div>
        </section>
        <section class="album-target-section">
          <div class="album-target-heading"><strong>目标专辑</strong><span v-if="targetId" class="pill">{{targetId===autoTargetId?'自动匹配':'已选择'}}</span></div>
          <p v-if="loading&&!plan" class="muted small" role="status">正在匹配现有专辑…</p>
          <div v-if="targetCandidates.length" class="album-target-candidates">
            <button v-for="t in targetCandidates" :key="t.id" type="button" class="album-target-candidate" :class="{selected:targetId===t.id}" :aria-pressed="targetId===t.id" :disabled="busy||loading" @click="chooseTarget(t)">
              <Cover v-if="t.cover" :cover="t.cover" class="album-cover"/>
              <span v-else class="album-cover album-placeholder">♪</span>
              <span class="album-target-candidate-copy">
                <strong>{{t.album}}</strong>
                <small>{{t.albumartist||t.artist||'未知艺术家'}} · {{t.source||'Unknown'}} · {{t.tracks}} 首</small>
                <small>{{t.id===selected.id?'当前专辑内的可用曲目':t.album_identity_match?'专辑名与艺术家一致':t.albumartist_match?'专辑艺术家一致':'按曲目名称、艺人及曲序匹配'}} · 自动匹配 {{t.matched_tracks}} / {{selected.unavailable_tracks}} 首曲目</small>
                <div v-if="!plan" class="album-location-list album-location-compact">
                  <div v-for="location in t.locations||[]" :key="location.library_id+':'+location.path" class="album-location-item">
                    <span class="album-location-library">音乐库：{{location.library_name}}</span>
                    <div class="album-location-path-row"><span class="album-location-path-label">路径</span><span class="album-location-path" :title="location.path">{{location.path}}</span></div>
                  </div>
                </div>
              </span>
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
                  <span class="album-target-candidate-copy">
                    <strong>{{t.album}}</strong>
                    <small>{{t.albumartist||t.artist||'未知艺术家'}} · {{t.source||'Unknown'}}</small>
                    <div class="album-location-list album-location-compact">
                      <div v-for="location in t.locations||[]" :key="location.library_id+':'+location.path" class="album-location-item">
                        <span class="album-location-library">音乐库：{{location.library_name}}</span>
                        <div class="album-location-path-row"><span class="album-location-path-label">路径</span><span class="album-location-path" :title="location.path">{{location.path}}</span></div>
                          </div>
                    </div>
                  </span>
                  <ArrowRight class="ic"/>
                </button>
              </div>
            </div>
          </details>
        </section>
        <template v-if="plan">
          <p v-if="plan.album_has_data&&plan.remaining>0" class="warning-text small">源专辑仍有 {{plan.remaining}} 首曲目保留，专辑资料不会迁移，仍留在原专辑。</p>
          <div class="album-compare">
              <section class="album-side">
                <div class="album-side-heading"><span class="muted small">源专辑</span><strong>{{plan.source.album||'未知专辑'}}</strong><small>{{plan.source.artist||plan.source.id}} · {{plan.source.source||'Unknown'}}</small></div>
                <div class="album-side-stats">
                  <span class="album-stat"><strong>{{plan.source.unavailable_tracks}}</strong><small>失效曲目</small></span>
                  <span class="album-stat"><strong>{{plan.source.available_tracks}}</strong><small>仍可用</small></span>
                  <span class="album-stat"><strong>{{plan.source.personal_tracks}}</strong><small>有个人数据</small></span>
                  <span class="album-stat"><strong>{{Object.keys(plan.source.meta||{}).length}}</strong><small>项资料</small></span>
                  <span class="album-stat"><strong>{{Object.keys(plan.source.identifiers||{}).length}}</strong><small>个商品关联</small></span>
                  <span class="album-stat album-stat-status"><strong>{{plan.source.favorite?'已收藏':'未收藏'}}</strong></span>
                  <span v-if="plan.source.hidden" class="album-stat"><strong>有</strong><small>未启用字段</small></span>
                </div>
                <div class="album-location-list">
                  <div v-for="location in plan.source.locations||[]" :key="location.library_id+':'+location.path" class="album-location-item">
                    <span class="album-location-library">音乐库：{{location.library_name}}</span>
                    <div class="album-location-path-row"><span class="album-location-path-label">路径</span><span class="album-location-path" :title="location.path">{{location.path}}</span></div>
                    <details class="album-location-full"><summary>完整路径</summary><code>{{location.path}}</code></details>
                  </div>
                  <small v-if="!plan.source.locations?.length" class="muted">未找到所属音乐库目录</small>
                </div>
              </section>
              <section class="album-side">
                <div class="album-side-heading"><span class="muted small">目标专辑</span><strong>{{plan.target.album||'未知专辑'}}</strong><small>{{plan.target.artist||'未知艺术家'}} · {{plan.target.source||'Unknown'}}</small></div>
                <div class="album-side-stats">
                  <span class="album-stat"><strong>{{plan.target.tracks}}</strong><small>可用曲目</small></span>
                  <span class="album-stat"><strong>{{plan.target.personal_tracks}}</strong><small>有个人数据</small></span>
                  <span class="album-stat"><strong>{{Object.keys(plan.target.meta||{}).length}}</strong><small>项资料</small></span>
                  <span class="album-stat"><strong>{{Object.keys(plan.target.identifiers||{}).length}}</strong><small>个商品关联</small></span>
                  <span class="album-stat album-stat-status"><strong>{{plan.target.favorite?'已收藏':'未收藏'}}</strong></span>
                  <span v-if="plan.target.hidden" class="album-stat"><strong>有</strong><small>未启用字段</small></span>
                </div>
                <div class="album-location-list">
                  <div v-for="location in plan.target.locations||[]" :key="location.library_id+':'+location.path" class="album-location-item">
                    <span class="album-location-library">音乐库：{{location.library_name}}</span>
                    <div class="album-location-path-row"><span class="album-location-path-label">路径</span><span class="album-location-path" :title="location.path">{{location.path}}</span></div>
                    <details class="album-location-full"><summary>完整路径</summary><code>{{location.path}}</code></details>
                  </div>
                  <small v-if="!plan.target.locations?.length" class="muted">未找到所属音乐库目录</small>
                </div>
              </section>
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
    <TrackRemoveDialog v-if="removal" :ids="removal.ids" @close="removal=null" @removed="removed"/>
  </div>
</template>
<style scoped>
.album-maintenance{display:flex;flex:1 1 auto;flex-direction:column;gap:12px;min-height:0;min-width:0}
.album-search,.album-pages{display:flex;align-items:center;gap:8px;flex:none;flex-wrap:wrap}
.album-search :deep(.field){flex:1;min-width:0}
.album-cover{width:48px;height:48px;flex:none;border-radius:5px}.album-placeholder{display:grid;place-items:center;background:var(--surface2);color:var(--muted);font-size:20px}
.album-label{display:grid;gap:3px;flex:1;min-width:0}.album-label strong,.album-label small{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.album-label strong{font-size:13px}.album-label small{font-size:11px;color:var(--muted)}
.album-pages{justify-content:flex-end}
/* Album transfer dialog: clear hierarchy, compact metadata and a stable action footer. */
.album-transfer{display:grid;align-self:flex-start;flex:0 0 auto;width:100%;gap:12px;min-width:0}
.album-transfer p{margin:0}
.album-transfer-overview{display:grid;gap:8px;padding:10px 12px;border:1px solid var(--line);border-radius:9px;min-width:0}
.album-transfer-heading{display:grid;gap:3px;min-width:0}
.album-transfer-heading strong{font-size:16px;line-height:1.3;overflow-wrap:anywhere}
.album-transfer-heading small{font-size:12px;color:var(--muted)}
.album-transfer-stats,.album-side-stats{display:flex;align-items:center;flex-wrap:wrap;gap:5px}
.album-stat{display:inline-flex;align-items:baseline;gap:5px;min-height:27px;padding:4px 7px;border-radius:6px;background:var(--surface2);white-space:nowrap}
.album-stat strong{font-size:12px;font-variant-numeric:tabular-nums}
.album-stat small{font-size:10px;color:var(--muted)}
.album-location-list{display:grid;gap:5px;min-width:0}
.album-location-item{display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:center;gap:2px 8px;min-width:0;padding:6px 8px;border:1px solid var(--line);border-radius:6px;background:var(--surface2)}
.album-location-library{grid-column:1/-1;min-width:0;font-size:11px;color:var(--muted);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.album-location-path-row{display:flex;align-items:baseline;gap:5px;min-width:0}
.album-location-path-label{flex:none;font-size:10px;color:var(--muted)}
.album-location-path{display:block;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:11px;direction:ltr;text-align:left}
.album-location-full{align-self:center;font-size:10px;white-space:nowrap}
.album-location-full summary{cursor:pointer;color:var(--muted)}
.album-location-full[open]{grid-column:1/-1}
.album-location-full code{display:block;margin-top:4px;white-space:normal;overflow-wrap:anywhere;word-break:break-word;font-size:10px;color:var(--muted)}
.album-target-section{display:grid;gap:8px;min-width:0}
.album-target-heading{display:flex;align-items:center;justify-content:space-between;gap:8px}
.album-target-candidates{display:grid;gap:4px;max-height:190px;overflow:auto;border:1px solid var(--line);border-radius:8px;padding:4px}
.album-target-candidate{display:flex;align-items:center;gap:9px;min-width:0;padding:8px;border:1px solid transparent;border-radius:6px;background:none;color:var(--text);text-align:left;cursor:pointer}
.album-target-candidate:hover,.album-target-candidate.selected{background:var(--surface2);border-color:var(--line2)}
.album-target-candidate>.album-cover{width:44px;height:44px;flex:0 0 44px}
.album-target-candidate-copy{display:grid;gap:3px;flex:1;min-width:0}
.album-target-candidate-copy>strong{font-size:13px;line-height:1.25;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.album-target-candidate-copy>small{font-size:11px;color:var(--muted);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.album-location-compact{margin-top:2px}
.album-location-compact .album-location-item{padding:4px 6px}
.album-manual-search{font-size:12px}
.album-manual-search summary{cursor:pointer;color:var(--muted)}
.album-manual-search-body{display:grid;gap:8px;padding-top:8px}
.album-compare{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;min-width:0}
.album-side{display:grid;align-content:start;gap:8px;min-width:0;padding:10px;border:1px solid var(--line);border-radius:8px}
.album-side-heading{display:grid;gap:3px;min-width:0}
.album-side-heading>strong{font-size:14px;line-height:1.3;overflow-wrap:anywhere}
.album-side-heading>small{font-size:11px;color:var(--muted)}
.album-side-stats{gap:4px}
.album-side-stats .album-stat{min-height:24px;padding:3px 6px}
.album-side-stats .album-stat strong{font-size:11px}
.album-side-stats .album-stat small{font-size:10px}.album-side-stats .album-stat-status strong{font-size:10px}
.album-match-summary{margin:0;line-height:1.4;align-self:start}
.album-track-matches{display:grid;gap:6px;max-height:min(34vh,360px);overflow:auto;overscroll-behavior:contain}
.album-track-match{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);align-items:center;gap:6px 10px;padding:9px 10px;border:1px solid var(--line);border-radius:7px;min-width:0}
.album-track-source{display:grid;gap:3px;min-width:0}
.album-track-source strong{font-size:12px;line-height:1.35;overflow-wrap:anywhere}
.album-track-source small{font-size:11px;color:var(--muted)}
.album-track-target{min-width:0;width:100%;font-size:12px}
.album-track-choices{grid-column:1/-1;display:grid;gap:6px;font-size:11px}
.album-track-choices label{display:flex;align-items:center;gap:8px}
.album-track-choices label span{color:var(--muted)}
.album-conflict-group{display:grid;gap:8px;padding:10px;border:1px solid var(--line);border-radius:8px;font-size:12px}
.album-identifier-conflict{display:grid;gap:6px;padding:8px;border:1px solid var(--line);border-radius:7px}
.album-details{font-size:12px}
.album-detail-side{display:grid;gap:4px;padding:8px 0;border-bottom:1px solid var(--line);overflow-wrap:anywhere}
.album-detail-side:last-child{border-bottom:0}
:global(.ui-dialog.album-transfer-dialog){width:min(1000px,calc(100vw - 32px));max-height:calc(100dvh - 32px);overflow:hidden}
:global(.ui-dialog.album-transfer-dialog .ui-dialog-inner){display:flex;flex-direction:column;max-height:calc(100dvh - 34px);min-height:0;gap:12px;padding:18px 20px}
:global(.ui-dialog.album-transfer-dialog .ui-dialog-head),:global(.ui-dialog.album-transfer-dialog .ui-dialog-footer){flex:none}
:global(.ui-dialog.album-transfer-dialog .ui-dialog-content){display:flex;flex:1 1 auto;min-height:0;overflow:auto;overscroll-behavior:contain;scrollbar-width:thin;scrollbar-color:var(--line2) transparent}
@media(max-width:680px){
 .album-compare{grid-template-columns:1fr}
 .album-track-match{grid-template-columns:minmax(0,1fr)}
 .album-track-choices{grid-column:1}
}
@media(max-width:460px){
 .album-side{padding:8px}
 .album-transfer-overview{padding:8px}
 .album-stat{padding:3px 5px}
 :global(.ui-dialog.album-transfer-dialog .ui-dialog-inner){padding:14px;gap:10px}
}
/* Album tree: keep each album row at its natural content height.
   The list is the only vertical scroll container; groups must never shrink. */
.album-tree{
 display:flex;
 flex-direction:column;
 align-items:stretch;
 gap:8px;
 flex:1 1 auto;
 min-height:180px;
 min-width:0;
 overflow:auto;
 overscroll-behavior:contain;
 scrollbar-width:thin;
 scrollbar-color:var(--line2) transparent
}
.album-group{
 flex:0 0 auto;
 min-width:0;
 border:1px solid var(--line);
 border-radius:9px;
 overflow:hidden;
 background:var(--surface)
}
.album-row{
 display:grid;
 grid-template-columns:20px minmax(0,1fr) auto;
 align-items:center;
 column-gap:12px;
 width:100%;
 min-height:92px;
 box-sizing:border-box;
 padding:10px 14px;
 border:0;
 border-bottom:1px solid var(--line);
 border-radius:0;
 background:var(--surface);
 color:var(--text);
 text-align:left
}
.album-row-main{
 display:flex;
 align-items:center;
 gap:12px;
 flex:1 1 auto;
 min-width:0;
 min-height:70px;
 padding:4px 0;
 border:0;
 background:none;
 color:inherit;
 text-align:left;
 cursor:pointer
}
.album-row-main:hover{color:var(--text)}
.album-row-main:focus-visible,.album-track-main:focus-visible{
 outline:2px solid var(--accent);
 outline-offset:2px;
 border-radius:6px
}
.album-row-main>.album-cover{
 width:56px;
 height:56px;
 flex:0 0 56px;
 border-radius:6px
}
.album-label{
 display:grid;
 align-content:center;
 gap:3px;
 flex:1 1 auto;
 min-width:0
}
.album-label strong{
 min-width:0;
 font-size:14px;
 line-height:1.3;
 overflow:hidden;
 text-overflow:ellipsis;
 white-space:nowrap
}
.album-label small{
 min-width:0;
 font-size:12px;
 line-height:1.3;
 color:var(--muted);
 overflow:hidden;
 text-overflow:ellipsis;
 white-space:nowrap
}
.album-transfer-button{
 flex:none;
 align-self:center;
 min-height:36px;
 padding:8px 12px;
 white-space:nowrap;
 font-size:12px
}
.album-arrow{width:15px;flex:none;color:var(--muted)}
.album-placeholder .ic{width:22px;height:22px}
.album-filters{display:flex;align-items:center;gap:8px;flex:none;flex-wrap:wrap}
.album-filters :deep(.btn){font-size:12px;padding:5px 10px}
.album-filters :deep(.btn.active){border-color:var(--accent);color:var(--accent);background:var(--surface2)}
.album-filters :deep(.btn span){color:inherit;font-size:11px}
.album-location-list{display:grid;gap:3px;min-width:0}
.album-location-list small{font-size:10px;color:var(--muted);line-height:1.4;overflow-wrap:anywhere}
.album-selection{display:flex;align-items:center;gap:8px;flex:none;flex-wrap:wrap}
.album-selection>.muted{margin-right:auto}
.album-children{
 display:grid;
 gap:4px;
 padding:8px 10px 10px 38px;
 background:var(--surface2);
 min-width:0
}
.album-child-head{display:flex;align-items:center;gap:10px;min-height:30px;font-size:12px}
.album-child-head>.muted{margin-left:auto}
.album-track-row{
 display:flex;
 align-items:center;
 gap:7px;
 min-width:0;
 padding:4px 0;
 border-bottom:1px solid var(--line)
}
.album-track-main{
 display:flex;
 align-items:center;
 gap:8px;
 flex:1;
 min-width:0;
 padding:4px;
 border:1px solid transparent;
 border-radius:6px;
 background:none;
 color:var(--text);
 text-align:left;
 cursor:pointer
}
.album-track-main:hover:not(:disabled){background:var(--surface);border-color:var(--line2)}
.album-track-main:disabled{opacity:.6;cursor:default}
.album-track-cover{width:36px;height:36px;flex:none;border-radius:4px}
.album-track-label{display:grid;gap:2px;flex:1;min-width:0}
.album-track-label strong,.album-track-label small{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.album-track-label strong{font-size:12px}
.album-track-label small{font-size:10px;color:var(--muted)}
.album-track-remove{flex:none;color:var(--muted)}
.album-child-pages{display:flex;align-items:center;justify-content:flex-end;gap:8px}
.album-group-unassigned{border-style:dashed}
@media(max-width:740px){
 .album-row{grid-template-columns:20px minmax(0,1fr);gap:8px;min-height:0;padding:10px}
 .album-row-main{grid-column:2;min-height:56px;gap:8px}
 .album-row-main>.album-cover{width:44px;height:44px;flex-basis:44px}
 .album-transfer-button{grid-column:2;justify-self:start;min-height:32px;margin-top:2px;padding:6px 9px;font-size:11px}
 .album-label strong{font-size:13px}
 .album-label small{font-size:11px}
 .album-children{padding:6px 6px 8px 16px}
 .album-track-row{gap:3px}
 .album-track-main{gap:5px;padding:3px}
 .album-track-cover{width:32px;height:32px}
 .album-track-label small{font-size:9px}
 .album-track-row .pill{font-size:9px;padding:2px 4px}
}
</style>
