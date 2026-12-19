<script setup>
import {formatTrackValue} from '../../features/metadata/track-value.js'
import UiProgress from '../../shared/ui/UiProgress.vue'
import UiSelect from '../../shared/ui/UiSelect.vue'
import {byteSize} from '../../shared/format/media.js'
import {useCacheMaintenance,productKey} from './cache-maintenance.js'
import UiChoiceGroup from '../../shared/ui/UiChoiceGroup.vue'
import UiSearchField from '../../shared/ui/UiSearchField.vue'
import UiPagination from '../../shared/ui/UiPagination.vue'
import {ID} from './index.js'
import {MetadataAction} from '../shared/catalog/contracts.js'
import {Mount} from '../extension-contracts.js'
import {ref,computed,watch,onMounted,onBeforeUnmount,inject} from 'vue'
import {Link2,List,RefreshCw,Settings,ChevronDown,Pencil} from 'lucide-vue-next'
import {dispatch} from '../dispatch.js'
import {useExtensions} from '../host.js'
import {useLibrary} from '../../features/library/library.js'
import Cover from '../../features/library/components/Cover.vue'
import UiCheckbox from '../../shared/ui/UiCheckbox.vue'
import UiTabs from '../../shared/ui/UiTabs.vue'
import AlbumMetaDialog from '../../features/metadata/components/AlbumMetaDialog.vue'
import {api,query} from '../../core/http/api.js'
import UiDialog from '../../shared/ui/UiDialog.vue'
import IsrcConfirmDialog from '../shared/catalog/IsrcConfirmDialog.vue'
import {useIsrcConfirmation} from '../shared/catalog/isrc-confirmation.js'
import {metadataFields} from '../shared/catalog/fields.js'
const host=useExtensions(),library=useLibrary(),headerActions=inject('extensionPageActions',null)
const controller=new AbortController(),alive=()=>!controller.signal.aborted
const call=(action,params={})=>dispatch(ID,action,params,controller.signal)
const CACHE_TAB='orphanCache'
const cache=useCacheMaintenance(call,alive,()=>reload())
const cacheDate=value=>{const date=new Date(value);return Number.isNaN(date.getTime())?'':date.toLocaleDateString()}
const cacheTitle=r=>r.title||r.ref
const providerDetails=ref([]),providers=computed(()=>providerDetails.value.filter(p=>p.enabled||p.storedOnly).map(p=>p.id)),providerNames=computed(()=>Object.fromEntries(providerDetails.value.map(p=>[p.id,p.sourceLabel||p.label])))
const statusNames={cached:'已缓存',bound:'缺缓存',unbound:'未关联',error:'读取失败'}
const scopes=['album','track'],scopeNames={album:'Album',track:'Track'}
const rows=ref([]),libraries=ref([]),profile=ref(null),selected=ref([]),loading=ref(false),error=ref('')
const tab=ref('fillable'),keyword=ref(''),page=ref(0),pageSize=25
const editing=ref(null),editorLoading=ref(false)
const dialogs=ref(false),preparing=ref(false),running=ref(false),stop=ref(false),plans=ref([]),fields=ref({album:[],track:[]}),previewFields=ref({album:[],track:[]}),failures=ref([]),progress=ref({done:0,total:0,title:''}),completed=ref(null)
const {conflicts:isrcConflicts,run:confirmIsrc,settle:finishIsrcConfirmation}=useIsrcConfirmation()
const confirming=ref(false)
const scopeExpanded=ref({album:false,track:false})
function toggleScopeExpanded(s){scopeExpanded.value={...scopeExpanded.value,[s]:!scopeExpanded.value[s]}}
const busy=computed(()=>loading.value||preparing.value||running.value||confirming.value||editorLoading.value||!!editing.value||cache.busy)
const cacheFailed=a=>Object.values(a.status).includes('error')
const cacheErrorCount=computed(()=>rows.value.filter(cacheFailed).length)
const isrcErrorCount=computed(()=>rows.value.filter(a=>Object.keys(a.isrcErrors||{}).length>0).length)
const originalErrorCount=computed(()=>rows.value.filter(a=>Object.keys(a.originalProductErrors||{}).length>0).length)
const storedAssociations=a=>Object.keys(a.storedIdentifiers||{}).filter(p=>!Object.hasOwn(a.status,p))
const count=a=>a.counts.album+a.counts.track
const missing=a=>a.missing.album+a.missing.track
const hasProcessingEvidence=a=>a.hasSavedResult===true||Object.values(a.status).includes('cached')
const processingFailed=a=>cacheFailed(a)||Object.keys(a.isrcErrors||{}).length>0
const isUnprocessed=a=>!processingFailed(a)&&missing(a)>0&&!hasProcessingEvidence(a)
const isProcessed=a=>!processingFailed(a)&&count(a)===0&&(missing(a)===0||hasProcessingEvidence(a))
const isPartial=a=>a.partial===true
const IsrcFilter=Object.freeze({ALL:'all',TAG:'tag',PROVIDER:'provider'})
const isrcFilter=ref(IsrcFilter.TAG)
const hasIsrcMismatch=a=>a.isrcMismatchCount>0
const isrcFilterOptions=computed(()=>[
  {id:IsrcFilter.ALL,label:'全部',n:rows.value.filter(hasIsrcMismatch).length},
  {id:IsrcFilter.TAG,label:'标签与已保存',n:rows.value.filter(a=>a.tagIsrcMismatchCount>0).length},
  {id:IsrcFilter.PROVIDER,label:'平台间',n:rows.value.filter(a=>a.providerIsrcMismatchCount>0).length}
])
function matchesIsrcFilter(a){
  if(isrcFilter.value===IsrcFilter.TAG)return a.tagIsrcMismatchCount>0
  if(isrcFilter.value===IsrcFilter.PROVIDER)return a.providerIsrcMismatchCount>0
  return hasIsrcMismatch(a)
}
const sum=(a,s)=>a.reduce((n,r)=>n+r.counts[s],0)
const tabs=computed(()=>[{id:'fillable',label:'可补全',n:rows.value.filter(a=>count(a)>0).length},{id:'unprocessed',label:'未处理',n:rows.value.filter(isUnprocessed).length},{id:'processed',label:'已处理',n:rows.value.filter(isProcessed).length},{id:'all',label:'全部专辑',n:rows.value.length}])
const hasOriginalDifference=a=>!!a.originalProductDifferences?.length
const checks=computed(()=>[{id:'partial',label:'Partial',n:rows.value.filter(isPartial).length},{id:'isrcMismatch',label:'ISRC 不一致',n:rows.value.filter(hasIsrcMismatch).length},{id:'originalProduct',label:'原商品差异',n:rows.value.filter(hasOriginalDifference).length}])
const navigationTabs=computed(()=>[...tabs.value,{id:CACHE_TAB,label:'未关联缓存',...(cache.loaded?{n:cache.totals.products}:{})},{id:'checks',label:'检查项',options:checks.value.map(item=>({value:item.id,label:`${item.label} (${item.n})`}))}])
const OriginalFilter=Object.freeze({ALL:'all',IDENTITY:'identity',AUDIO:'audio',UNMATCHED:'unmatched'})
const originalFilter=ref(OriginalFilter.ALL)
const originalGroups=[{id:OriginalFilter.IDENTITY,label:'商品身份差异'},{id:OriginalFilter.AUDIO,label:'音频规格差异'},{id:OriginalFilter.UNMATCHED,label:'曲目未匹配'}]
const differenceLabels={product:'商品身份',codec:'编码',bits:'位深 (bit)',rate:'采样率 (Hz)',channels:'声道数',unmatched:'曲目未匹配'}
function groupOriginal(a){
  const groups=new Map()
  for(const d of a.originalProductDifferences||[]){
    const key=JSON.stringify([d.provider,d.trackId||null])
    if(!groups.has(key))groups.set(key,{key,provider:d.provider,title:d.title||a.title,values:[]})
    groups.get(key).values.push(d)
  }
  return [...groups.values()].map(g=>({...g,type:g.values.some(d=>d.field==='unmatched')?OriginalFilter.UNMATCHED:g.values.some(d=>['codec','bits','rate','channels'].includes(d.field))?OriginalFilter.AUDIO:OriginalFilter.IDENTITY}))
}
const matchesOriginal=(a,type=originalFilter.value)=>type===OriginalFilter.ALL?hasOriginalDifference(a):groupOriginal(a).some(g=>g.type===type)
const originalFilterOptions=computed(()=>[{id:OriginalFilter.ALL,label:'全部',n:rows.value.filter(hasOriginalDifference).length},...originalGroups.map(g=>({...g,n:rows.value.filter(a=>matchesOriginal(a,g.id)).length}))])
const libraryNames=computed(()=>Object.fromEntries(libraries.value.map(r=>[r.id,r.name])))
const filtered=computed(()=>rows.value.filter(a=>{
  if(tab.value==='fillable'&&!count(a)||tab.value==='processed'&&!isProcessed(a)||tab.value==='unprocessed'&&!isUnprocessed(a))return false
  if(tab.value==='partial'&&!isPartial(a)||tab.value==='isrcMismatch'&&!matchesIsrcFilter(a)||tab.value==='originalProduct'&&!matchesOriginal(a))return false
  const q=keyword.value.trim().toLocaleLowerCase()
  return !q||`${a.title||''} ${a.artist||''}`.toLocaleLowerCase().includes(q)
}))
const pages=computed(()=>Math.max(1,Math.ceil(filtered.value.length/pageSize)))
const shown=computed(()=>filtered.value.slice(page.value*pageSize,(page.value+1)*pageSize))
const selectable=computed(()=>rows.value.filter(a=>count(a)>0))
const selectableIds=computed(()=>new Set(selectable.value.map(a=>a.albumId)))
const filteredSelectable=computed(()=>filtered.value.filter(a=>selectableIds.value.has(a.albumId)))
const shownSelectable=computed(()=>shown.value.filter(a=>selectableIds.value.has(a.albumId)))
const chosen=computed(()=>selectable.value.filter(a=>selected.value.includes(a.albumId)))
const hiddenCount=computed(()=>chosen.value.filter(a=>!filtered.value.includes(a)).length)
const pageAll=computed(()=>shownSelectable.value.length>0&&shownSelectable.value.every(a=>selected.value.includes(a.albumId)))
const pageMixed=computed(()=>!pageAll.value&&shownSelectable.value.some(a=>selected.value.includes(a.albumId)))
let lastAlbumTab=tab.value
watch(tab,(next,previous)=>{if(next===CACHE_TAB){cache.reload();return}if(previous!==CACHE_TAB||next!==lastAlbumTab)page.value=0;lastAlbumTab=next})
watch([keyword,isrcFilter,originalFilter],()=>{page.value=0})
function reloadCurrent(){return tab.value===CACHE_TAB?cache.reload():reload()}
function showAllChecks(){tab.value='all';keyword.value='';page.value=0}
watch(pages,n=>{page.value=Math.min(page.value,n-1)})
watch(()=>host.active?.value,(next,previous)=>{if(!next&&previous?.action?.extensionId===ID&&previous.action.id==='settings'){reload();if(tab.value===CACHE_TAB)cache.reload()}})
function toggle(ids,checked){const next=new Set(selected.value.filter(id=>selectableIds.value.has(id)));for(const id of ids)if(checked){if(selectableIds.value.has(id))next.add(id)}else next.delete(id);selected.value=[...next]}
async function reload(initial=false){
  if(loading.value||!alive())return
  loading.value=true;error.value=''
  try{const data=await call(MetadataAction.FILL_LIST);if(!alive())return;rows.value=data.albums;libraries.value=data.libraries;profile.value=data.profile;providerDetails.value=data.providerDetails||[]
    selected.value=initial?selectable.value.map(a=>a.albumId):selected.value.filter(id=>selectableIds.value.has(id))
  }catch(e){if(alive())error.value=e.message}finally{if(alive())loading.value=false}
}
function association(a,p){
  if(busy.value||dialogs.value)return
  const action=host.actions(Mount.ALBUM_META_IDENTIFIERS)[0]
  if(action)host.open(action,{albumId:a.albumId,field:'identifiers',name:a.title,source:a.source,initialProvider:p},async result=>{if(alive()){if(result?.notice)library.notify(result.notice);await reload()}},()=>{if(alive())reload()})
}
async function editAlbum(a){
  if(busy.value||dialogs.value)return
  editorLoading.value=true;error.value=''
  try{
    // Load the saved album overlay through the same query used by Album Detail.
    const data=await api('/tracks?'+query({album:a.albumId,limit:1}),'GET',undefined,controller.signal)
    if(!alive())return
    if(!data.items?.length)throw new Error('专辑不存在')
    editing.value={...data.items[0],album_meta:data.album_meta}
  }catch(e){if(alive())error.value=e.message}finally{if(alive())editorLoading.value=false}
}
async function closeEditor(saved=false){
  editing.value=null
  if(saved)library.revision++
  // Association changes can be saved independently inside the editor.
  await reload()
}
function settings(){const action=host.actions(Mount.EXTENSION_SETTINGS).find(a=>a.extensionId===ID);if(action)host.open(action,{})}
function copyFields(v){return Object.fromEntries(scopes.map(s=>[s,[...v[s]]]))}
function fieldName(s,k){return metadataFields[s].find(f=>f.key===k)?.label||k}
const planned=computed(()=>plans.value.map(p=>{
  const inScope=w=>fields.value[w.scope].includes(w.field)
  const visible=p.writes.filter(inScope),unfilled=p.skipped.filter(inScope)
  const used=new Set(visible.map(w=>w.source))
  const conflicts=(p.isrcConflicts||[]).filter(t=>used.has(t.provider)).map(t=>({...t,albumTitle:p.title,albumId:p.albumId,providerLabel:providerNames.value[t.provider]||t.provider}))
  return {...p,visible,unfilled,conflicts,groups:groupWrites(visible),missingGroups:groupWrites(unfilled)}
}))
const activePlans=computed(()=>planned.value.filter(p=>p.visible.length))
const previewConflictPlans=computed(()=>activePlans.value.filter(p=>p.conflicts.length))
const previewConflicts=computed(()=>previewConflictPlans.value.flatMap(p=>p.conflicts))
const previewCounts=computed(()=>Object.fromEntries(scopes.map(s=>[s,planned.value.reduce((n,p)=>n+p.visible.filter(w=>w.scope===s).length,0)])))
const totalWrites=computed(()=>previewCounts.value.album+previewCounts.value.track)
const totalSkipped=computed(()=>planned.value.reduce((n,p)=>n+p.unfilled.length,0))
function fieldCount(scope,key){return plans.value.reduce((n,p)=>n+p.writes.filter(w=>w.scope===scope&&w.field===key).length,0)}
function toggleField(s,k,checked){const next=new Set(fields.value[s]);checked?next.add(k):next.delete(k);fields.value={...fields.value,[s]:[...next]}}
function toggleScope(s,checked){fields.value={...fields.value,[s]:checked?[...previewFields.value[s]]:[]}}
async function preview(items=chosen.value){
  if(busy.value||!items.length||!profile.value)return
  const targets=[...items];previewFields.value=Object.fromEntries(scopes.map(s=>[s,metadataFields[s].map(f=>f.key).filter(k=>Object.hasOwn(profile.value[s],k))]))
  fields.value=copyFields(previewFields.value);scopeExpanded.value={album:false,track:false};plans.value=[];failures.value=[];completed.value=null;stop.value=false
  progress.value={done:0,total:targets.length,title:''};dialogs.value=true;preparing.value=true
  try{for(const a of targets){if(!alive()||stop.value)break;progress.value.title=a.title
    try{const p=await call(MetadataAction.FILL_PREVIEW,{albumId:a.albumId,fields:previewFields.value});if(alive())plans.value=[...plans.value,p]}
    catch(e){if(alive())failures.value=[...failures.value,{title:a.title,message:e.message}]}
    if(alive())progress.value.done++
  }}finally{if(alive())preparing.value=false}
}
async function execute(){
  if(busy.value||!totalWrites.value||completed.value)return
  const conflicts=previewConflicts.value,applyFields=copyFields(fields.value)
  const confirmedAlbums=new Set(conflicts.map(t=>t.albumId))
  const targets=activePlans.value.map(p=>({albumId:p.albumId,title:p.title,signature:p.signature,fields:p.fields}))
  confirming.value=true
  try{if(!await confirmIsrc(conflicts,()=>true)||!alive())return}finally{confirming.value=false}
  stop.value=false;running.value=true;progress.value={done:0,total:targets.length,title:''}
  const result={album:0,track:0,albums:0,failed:0,stopped:false}
  try{for(const p of targets){if(!alive()||stop.value)break;progress.value.title=p.title
    try{const response=await call(MetadataAction.FILL_APPLY,{albumId:p.albumId,signature:p.signature,fields:p.fields,applyFields,...(confirmedAlbums.has(p.albumId)?{confirmIsrc:true}:{})});if(alive()){result.album+=response.counts.album;result.track+=response.counts.track;result.albums++;toggle([p.albumId],false);library.revision++}}
    catch(e){if(alive()){result.failed++;failures.value=[...failures.value,{title:p.title,message:e.message}]}}
    if(alive())progress.value.done++
  }}finally{if(alive()){result.stopped=stop.value;completed.value=result;running.value=false;await reload()}}
}
function closePreview(){if(!preparing.value&&!running.value&&!confirming.value)dialogs.value=false}
function displayValue(value){return value&&typeof value==='object'?formatTrackValue(value):value}
// Group only the presentation of the selected writes; the signed plan is unchanged.
function groupWrites(writes){
  const album=[],discs=new Map(),tracks=new Map()
  for(const w of writes){
    if(w.scope==='album'){album.push(w);continue}
    const disc=w.disc||1
    if(!discs.has(disc))discs.set(disc,{disc,tracks:[],count:0})
    const group=discs.get(disc)
    if(!tracks.has(w.trackId)){
      const track={id:w.trackId,number:w.track,title:w.title,writes:[]}
      tracks.set(w.trackId,track);group.tracks.push(track)
    }
    tracks.get(w.trackId).writes.push(w);group.count++
  }
  return {album,discs:[...discs.values()],trackCount:tracks.size,writeCount:writes.length-album.length}
}
onMounted(()=>reload(true));onBeforeUnmount(()=>{stop.value=true;finishIsrcConfirmation(false);controller.abort()})
</script>
<template>
  <Teleport v-if="headerActions" :to="headerActions"><div class="batch-inline batch-header-actions"><button class="btn batch-settings" title="来源获取规范" aria-label="来源获取规范" :disabled="busy" @click="settings"><Settings class="ic"/><span>来源获取规范</span></button><button class="icon-btn" title="刷新列表" aria-label="刷新列表" :disabled="busy" @click="reloadCurrent()"><RefreshCw class="ic"/></button></div></Teleport>
  <div class="batch-page">
    <template v-if="tab===CACHE_TAB">
      <p class="muted batch-intro">清理未被音乐库引用的商品缓存。</p>
      <div class="batch-stats"><div><small>未关联商品</small><strong>{{cache.totals.products}}</strong></div><div><small>缓存记录</small><strong>{{cache.totals.snapshots}}</strong></div><div><small>可清理空间</small><strong>{{byteSize(cache.totals.bytes)}}</strong></div><div><small>待确认关联</small><strong>{{cache.unverified.length}}</strong></div></div>

    </template>
    <template v-else>
    <p class="muted batch-intro">补全专辑和曲目信息。</p>
    <div class="batch-stats"><div><small>未处理专辑</small><strong>{{tabs[1].n}}</strong></div><div><small>可补全专辑</small><strong>{{tabs[0].n}}</strong></div><div><small>Album 可补全</small><strong>{{sum(rows,'album')}}</strong></div><div><small>Track 可补全</small><strong>{{sum(rows,'track')}}</strong></div></div>

    </template>
    <UiTabs class="batch-tabs" :items="navigationTabs" v-model="tab" id-prefix="batch" label="专辑筛选" :disabled="busy"/>
    <template v-if="tab===CACHE_TAB">
      <div :id="'batch-panel-'+CACHE_TAB" role="tabpanel" :aria-labelledby="'batch-tab-'+CACHE_TAB" class="cache-panel">
        <div class="batch-toolbar">
          <div class="batch-query"><UiSearchField v-model="cache.keyword" class="batch-search" :input-attrs="{class:'field search-field',placeholder:'搜索商品、艺术家或商品 ID',disabled:busy,'aria-label':'搜索商品缓存'}" :show-clear="!!cache.keyword" :clear-attrs="{class:'icon-btn batch-search-clear',title:'清除搜索','aria-label':'清除搜索',disabled:busy}" @clear="cache.keyword=''"/><UiSelect v-model="cache.provider" :options="cache.providerOptions" aria-label="来源筛选" :disabled="busy"/></div>
          <div class="batch-select"><UiCheckbox :model-value="cache.pageAll" :indeterminate="cache.pageMixed" :disabled="busy||!cache.loaded||!cache.shown.length" @update:model-value="v=>cache.toggle(cache.shown,v)">选择本页</UiCheckbox><button class="btn" :disabled="busy||!cache.loaded||!cache.filtered.length" @click="cache.toggle(cache.filtered,true)">全选结果</button><button class="btn" :disabled="busy||!cache.selected.length" @click="cache.selected=[]">取消选择</button></div>
        </div>
        <p v-if="cache.loading" class="muted small" role="status">正在加载…</p>
        <p v-if="cache.error" class="error-text" role="alert">{{cache.error}}</p>
        <p v-if="cache.notice" class="muted small" role="status">已清理 {{cache.notice.products}} 个商品、{{cache.notice.snapshots}} 份缓存，共 {{byteSize(cache.notice.bytes)}}。</p>
        <p v-if="cache.unverified.length" class="muted small" role="status">{{cache.unverified.length}} 个商品缓存关联待确认 · {{[...new Set(cache.unverified.map(r=>r.label))].join('、')}}（已有专辑关联或下载任务无法核验）</p>
        <div class="batch-table cache-table"><table><thead><tr><th aria-label="选择"></th><th>商品</th><th>来源</th><th>缓存</th><th>最近获取</th></tr></thead><tbody>
          <template v-for="r in cache.shown" :key="productKey(r)">
            <tr class="batch-list-row cache-list-row" :class="{selected:cache.selected.includes(productKey(r))}"><td class="batch-row-check"><UiCheckbox :model-value="cache.selected.includes(productKey(r))" :disabled="busy||!cache.loaded" :aria-label="'选择 '+cacheTitle(r)" @update:model-value="v=>cache.toggle([r],v)"/></td><td class="batch-row-album"><div class="batch-album"><Cover :cover="''"/><div><strong :title="cacheTitle(r)">{{cacheTitle(r)}}</strong><small v-if="r.title||r.artist" :title="r.ref">{{r.artist?`${r.artist} · `:''}}{{r.ref}}</small><small v-if="r.reason" class="muted">{{r.reason}}</small></div></div></td><td class="batch-row-provider"><span class="batch-mobile-label muted">来源</span><span class="cache-metric-value">{{r.label}}</span></td><td class="batch-row-metric"><span class="batch-mobile-label">缓存</span><span class="cache-metric-value">{{r.snapshotCount}} 份</span><small class="muted cache-row-size">{{byteSize(r.bytes)}}</small></td><td class="batch-row-metric cache-row-date"><span class="batch-mobile-label">最近获取</span><span class="cache-metric-value" :title="r.retrievedAt">{{cacheDate(r.retrievedAt)}}</span></td></tr>

          </template>
          <tr v-if="!cache.shown.length&&!cache.loading&&!cache.error"><td colspan="5" class="batch-empty muted">{{cache.keyword||cache.provider?'未找到商品缓存':'暂无未关联缓存'}}</td></tr>
        </tbody></table></div>
        <div class="batch-inline batch-pagination"><small class="muted">{{cache.filtered.length}} 个商品<span v-if="cache.shown.length"> · {{cache.page*cache.pageSize+1}}–{{cache.page*cache.pageSize+cache.shown.length}}</span></small><UiPagination class="batch-inline" variant="icon" :page="cache.page+1" :pages="cache.pages" :disabled="busy" @change="cache.page=$event-1"/></div>
        <div class="batch-bottom cache-bottom"><div class="cache-selected-summary"><strong>已选 {{cache.chosenTotals.products}} 个商品</strong><small class="muted">{{cache.chosenTotals.snapshots}} 份 · {{byteSize(cache.chosenTotals.bytes)}}<span v-if="cache.hiddenCount"> · 筛选外 {{cache.hiddenCount}} 个</span></small></div><div class="batch-bottom-actions"><button class="btn primary" :disabled="busy||!cache.loaded||!cache.chosen.length" @click="cache.preview()">清理所选</button></div></div>
      </div>
    </template>
    <template v-else>
    <UiChoiceGroup v-if="tab==='isrcMismatch'" class="batch-isrc-filters" label="ISRC 不一致类型" :items="isrcFilterOptions" v-model="isrcFilter" :disabled="busy"><template #default="{item}">{{item.label}} <small>{{item.n}}</small></template></UiChoiceGroup>
    <UiChoiceGroup v-if="tab==='originalProduct'" class="batch-isrc-filters" label="原商品差异类型" :items="originalFilterOptions" v-model="originalFilter" :disabled="busy"><template #default="{item}">{{item.label}} <small>{{item.n}}</small></template></UiChoiceGroup>
    <div class="batch-toolbar"><div class="batch-query"><UiSearchField v-model="keyword" class="batch-search" :input-attrs="{class:'field search-field',placeholder:'搜索专辑、艺术家',disabled:busy,'aria-label':'搜索专辑、艺术家'}" :show-clear="!!keyword" :clear-attrs="{class:'icon-btn batch-search-clear',title:'清除搜索','aria-label':'清除搜索',disabled:busy}" @clear="keyword=''"/></div><div class="batch-select"><UiCheckbox :model-value="pageAll" :indeterminate="pageMixed" :disabled="busy||!shownSelectable.length" aria-label="选择本页" @update:model-value="v=>toggle(shownSelectable.map(a=>a.albumId),v)">选择本页</UiCheckbox><button class="btn" :disabled="busy||!filteredSelectable.length" @click="toggle(filteredSelectable.map(a=>a.albumId),true)">全选结果</button><button class="btn" :disabled="busy||!chosen.length" @click="selected=[]">取消选择</button><span class="muted">已选 {{chosen.length}} 张<span v-if="hiddenCount"> · 其他范围 {{hiddenCount}} 张</span></span></div></div>
    <p v-if="error" class="error-text" role="alert">{{error}}</p><div v-if="cacheErrorCount||isrcErrorCount||originalErrorCount" class="batch-inline"><p v-if="cacheErrorCount" class="error-text" role="alert">{{cacheErrorCount}} 张专辑缓存读取失败。</p><p v-if="isrcErrorCount" class="error-text" role="alert">{{isrcErrorCount}} 张专辑 ISRC 比较失败。</p><p v-if="originalErrorCount" class="error-text" role="alert">{{originalErrorCount}} 张专辑原商品检查失败。</p><button class="btn" :disabled="busy" @click="showAllChecks">查看全部专辑</button></div><p v-if="loading||editorLoading" class="muted" role="status">{{editorLoading?'正在打开元数据编辑器…':'正在加载专辑…'}}</p>
    <div class="batch-table" :id="'batch-panel-'+tab" role="tabpanel" :aria-labelledby="'batch-tab-'+(checks.some(c=>c.id===tab)?'checks':tab)" :class="{'batch-many-providers':providers.length>3}"><table role="table"><thead role="rowgroup"><tr role="row"><th role="columnheader" aria-label="选择"></th><th role="columnheader">专辑</th><th role="columnheader" v-for="p in providers" :key="p">{{providerNames[p]}}</th><th role="columnheader">Album 缺失</th><th role="columnheader">Track 缺失</th><th role="columnheader">可补全</th><th role="columnheader">操作</th></tr></thead><tbody role="rowgroup">
      <tr role="row" class="batch-list-row" v-for="a in shown" :key="a.albumId" :class="{selected:selected.includes(a.albumId)}"><td role="cell" class="batch-row-check"><UiCheckbox :model-value="selected.includes(a.albumId)" :disabled="busy||!selectableIds.has(a.albumId)" :aria-label="`选择 ${a.title}`" @update:model-value="v=>toggle([a.albumId],v)"/></td><td role="cell" class="batch-row-album"><div class="batch-album"><Cover :cover="a.cover||''"/><div><strong :title="a.title">{{a.title||'—'}}</strong><small :title="a.artist">{{a.artist}} · {{a.tracks}}<template v-if="tab==='partial'"> / {{a.remoteTrackCount}}</template> 首 · {{libraryNames[a.library_id]||a.library_id}}<span v-if="a.source"> · {{a.source}}</span><span v-if="tab==='isrcMismatch'"> · {{a.isrcMismatchCount}} 首 ISRC 不一致</span></small><div v-if="tab==='isrcMismatch'" class="batch-isrc-counts muted"><span v-if="a.tagIsrcMismatchCount">标签与已保存：{{a.tagIsrcMismatchCount}} 首</span><span v-if="a.providerIsrcMismatchCount">平台间：{{a.providerIsrcMismatchCount}} 首</span></div><small v-if="tab==='originalProduct'">{{a.originalProductDifferences?.length||0}} 项原商品差异</small><div v-if="tab==='originalProduct'" class="batch-isrc-counts muted"><template v-for="g in originalGroups" :key="g.id"><span v-if="matchesOriginal(a,g.id)">{{g.label}}：{{groupOriginal(a).filter(t=>t.type===g.id).length}} 项</span></template></div><small v-for="(message,p) in a.originalProductErrors" :key="'original-'+p" class="error-text" :title="message">{{providerNames[p]||p}}：原商品检查失败</small><small v-for="(message,p) in a.isrcErrors" :key="p" class="error-text" :title="message">{{providerNames[p]||p}}：{{message}}</small><button v-for="p in storedAssociations(a)" :key="p" type="button" class="batch-status error" :disabled="busy" :title="JSON.stringify(a.storedIdentifiers[p])" @click="association(a,p)">{{providerNames[p]||p}}：关联配置不可用</button></div></div></td><td role="cell" class="batch-row-provider" v-for="p in providers" :key="p"><button class="batch-status" :class="a.status[p]" :disabled="busy" :title="`${providerNames[p]}：${statusNames[a.status[p]]}${a.links[p]?' · '+a.links[p]:a.storedIdentifiers?.[p]?' · '+JSON.stringify(a.storedIdentifiers[p]):''}${a.cacheErrors?.[p]?' · '+a.cacheErrors[p]:''}`" @click="association(a,p)"><span class="batch-mobile-label">{{providerNames[p]}}</span><span class="batch-status-value"><i/>{{statusNames[a.status[p]]}}</span></button></td><td role="cell" class="batch-num batch-row-metric"><span class="batch-mobile-label">Album 缺失</span>{{a.missing.album}}</td><td role="cell" class="batch-num batch-row-metric"><span class="batch-mobile-label">Track 缺失</span>{{a.missing.track}}</td><td role="cell" class="batch-num batch-fillable batch-row-metric"><span class="batch-mobile-label">可补全</span>{{count(a)||'—'}}</td><td role="cell" class="batch-row-actions"><div class="batch-inline"><button class="icon-btn" title="编辑专辑元数据" :aria-label="`编辑 ${a.title} 元数据`" :disabled="busy" @click="editAlbum(a)"><Pencil class="ic"/><span class="batch-mobile-label">编辑</span></button><button class="icon-btn" title="查看字段明细" :aria-label="`查看 ${a.title} 字段明细`" :disabled="busy" @click="preview([a])"><List class="ic"/><span class="batch-mobile-label">明细</span></button><button class="icon-btn" title="平台商品关联" :aria-label="`关联 ${a.title}`" :disabled="busy" @click="association(a)"><Link2 class="ic"/><span class="batch-mobile-label">关联</span></button></div></td></tr>
      <tr role="row" v-if="!shown.length&&!loading"><td role="cell" :colspan="6+providers.length" class="batch-empty muted">{{tab==='fillable'&&!keyword?'暂无可补全的专辑':'未找到专辑'}}</td></tr>
    </tbody></table></div>
    <div class="batch-inline batch-pagination"><small class="muted">{{filtered.length}} 张专辑<span v-if="shown.length"> · {{page*pageSize+1}}–{{page*pageSize+shown.length}}</span></small><UiPagination class="batch-inline" variant="icon" :page="page+1" :pages="pages" :disabled="busy" @change="page=$event-1"/></div>
    <div class="batch-bottom"><div><strong>已选 {{chosen.length}} 张专辑</strong><small class="muted">可补全 · Album {{sum(chosen,'album')}} / Track {{sum(chosen,'track')}}</small></div><div class="batch-bottom-actions"><button class="btn primary" :disabled="busy||!chosen.some(a=>count(a)>0)" @click="preview()">预览补全</button></div></div>
    </template>
  </div>
  <UiDialog v-if="cache.pending.length" :model-value="true" title="清理商品缓存" dialog-class="bounded-confirm-dialog" :busy="cache.cleaning" @update:model-value="cache.cancel()">
    <div class="cache-confirm"><p>删除 {{cache.pendingTotals.products}} 个商品的 {{cache.pendingTotals.snapshots}} 份缓存（{{byteSize(cache.pendingTotals.bytes)}}）？</p><p class="muted small">再次获取时可能需要联网。</p><p v-if="cache.pending.some(r=>r.reason)" class="muted small">所选包含来源缺失或内容无法读取的缓存，确认后将删除这些缓存。</p><div class="cache-preview-list"><div v-for="r in cache.pending.slice(0,5)" :key="productKey(r)"><strong>{{cacheTitle(r)}}</strong><small class="muted">{{r.label}} · {{r.snapshotCount}} 份 · {{byteSize(r.bytes)}}<template v-if="r.reason"> · {{r.reason}}</template></small></div></div><p v-if="cache.pending.length>5" class="muted small">其余 {{cache.pending.length-5}} 个商品</p></div>
    <template #footer><button class="btn" :disabled="cache.cleaning" @click="cache.cancel()">取消</button><button class="btn primary" :disabled="cache.cleaning" @click="cache.clean()">{{cache.cleaning?'正在清理…':'确认清理'}}</button></template>
  </UiDialog>
  <AlbumMetaDialog v-if="editing" :key="editing.album_id" :album="editing" @close="closeEditor()" @saved="closeEditor(true)"/>
  <UiDialog :model-value="dialogs" title="补全预览" description="补齐缺失字段，保留已有信息。" dialog-class="metadata-fill-dialog" :busy="preparing||running||confirming" @update:model-value="v=>{if(!v)closePreview()}">
    <div v-if="preparing||running" class="batch-progress" role="status"><strong>{{running?'正在写入':'正在预览'}} · {{progress.done}} / {{progress.total}}</strong><UiProgress :max="Math.max(1,progress.total)" :value="progress.done"/><small>{{progress.title}}</small></div>
    <template v-else-if="completed"><h2>{{completed.stopped?'已停止':'补全结束'}}</h2><p>已处理 {{completed.albums}} 张专辑，写入 Album {{completed.album}} 项、Track {{completed.track}} 项；失败 {{completed.failed}} 张。</p><p v-if="completed.stopped" class="muted">已保存本次完成的补全结果。</p></template>
    <template v-else>
      <div class="batch-scopes"><section v-for="s in scopes" :key="s" :class="{'batch-scope-open':scopeExpanded[s]}"><div class="batch-scope-head"><UiCheckbox :model-value="previewFields[s].length>0&&fields[s].length===previewFields[s].length" :indeterminate="fields[s].length>0&&fields[s].length<previewFields[s].length" @update:model-value="v=>toggleScope(s,v)"><strong>{{scopeNames[s]}}</strong></UiCheckbox><button class="batch-scope-toggle icon-btn" type="button" :aria-expanded="scopeExpanded[s]" :aria-label="`${scopeExpanded[s]?'收起':'展开'} ${scopeNames[s]} 字段`" @click="toggleScopeExpanded(s)"><small>{{fields[s].length}} / {{previewFields[s].length}}</small><ChevronDown class="ic"/></button></div><div class="batch-fields"><UiCheckbox v-for="k in previewFields[s]" :key="k" :model-value="fields[s].includes(k)" @update:model-value="v=>toggleField(s,k,v)"><span class="batch-choice-name">{{fieldName(s,k)}}</span><small class="muted batch-choice-count">{{fieldCount(s,k)}}</small></UiCheckbox></div></section></div>
      <p class="batch-preview-total"><strong>{{activePlans.length}} 张专辑 · {{totalWrites}} 个字段</strong> <span class="muted">Album {{previewCounts.album}} · Track {{previewCounts.track}}<template v-if="totalSkipped"> · 未补全 {{totalSkipped}} 项</template></span></p>
      <div v-if="previewConflicts.length" class="batch-conflict-banner" role="status">
        <strong class="batch-conflict-warning">ISRC 不一致（{{previewConflicts.length}} 项），写入前需确认。</strong>
        <small>{{previewConflictPlans.length}} 张专辑：<template v-for="(p,i) in previewConflictPlans" :key="p.albumId">{{i?'、':''}}{{p.title}}（{{p.conflicts.length}} 项）</template></small>
      </div>
      <details v-for="p in planned" :key="p.albumId" class="batch-detail batch-album-detail" :class="{'batch-album-conflict':p.conflicts.length}" :open="planned.length===1">
        <summary class="batch-album-summary"><span class="batch-summary-title"><strong>{{p.title}}</strong><small class="muted">{{p.artist}}</small><small v-if="p.conflicts.length" class="batch-conflict-label batch-conflict-warning">ISRC 不一致 · {{p.conflicts.length}} 项</small></span><span class="batch-summary-count"><small>{{p.visible.length}} 项可补全</small><small v-if="p.unfilled.length">{{p.unfilled.length}} 项未补全</small></span></summary>
        <section v-if="p.conflicts.length" class="batch-conflict-detail" aria-label="写入前需确认的 ISRC 不一致">
          <header><strong class="batch-conflict-warning">ISRC 不一致</strong><small class="muted">写入前需确认</small></header>
          <div v-for="(t,i) in p.conflicts" :key="i" class="batch-conflict-track">
            <div class="batch-track-heading"><span class="batch-track-number">{{t.disc||1}}-{{t.track||'—'}}</span><strong>{{t.title||'—'}}</strong></div>
            <dl class="batch-conflict-values"><dt>原始标签</dt><dd>{{t.tagIsrc}}</dd><dt>{{t.providerLabel}}</dt><dd>{{t.remoteIsrc}}</dd></dl>
          </div>
        </section>
        <p v-for="(message,provider) in p.isrcErrors" :key="provider" class="error-text" role="alert">{{providerNames[provider]||provider}}：{{message}}</p>
        <details v-if="p.isrcDiagnostics?.length" class="batch-isrc-detail batch-result-section" :open="planned.length===1&&tab==='isrcMismatch'">
          <summary class="batch-result-title"><strong>ISRC 比较</strong><small>{{p.isrcDiagnostics.length}} 首</small></summary>
          <div v-for="t in p.isrcDiagnostics" :key="t.id" class="batch-isrc-track">
            <div class="batch-track-heading"><span class="batch-track-number">{{t.disc||1}}-{{t.track||'—'}}</span><strong>{{t.title||'—'}}</strong></div>
            <dl class="batch-isrc-values">
              <dt>原始标签</dt><dd>{{t.tagIsrc||'—'}}</dd>
              <dt>已保存<span v-if="t.savedSource"> · {{providerNames[t.savedSource]||t.savedSource}}</span></dt><dd>{{t.savedIsrc||'—'}}</dd>
              <template v-for="(value,provider) in t.providers" :key="provider"><dt>{{providerNames[provider]||provider}}</dt><dd>{{value}}</dd></template>
            </dl>
            <div class="batch-isrc-counts muted"><span v-if="t.tagMismatch">标签与已保存不一致</span><span v-if="t.providerMismatch">平台间不一致</span></div>
          </div>
        </details>
        <details v-if="p.originalProductDifferences?.length||Object.keys(p.originalProductErrors||{}).length" class="batch-isrc-detail batch-result-section" :open="planned.length===1&&tab==='originalProduct'">
          <summary class="batch-result-title"><strong>原商品差异</strong><small>{{p.originalProductDifferences?.length||0}} 项</small></summary>
          <template v-for="category in originalGroups" :key="category.id">
            <section v-if="matchesOriginal(p,category.id)" class="batch-original-category"><h4>{{category.label}}</h4>
              <div v-for="group in groupOriginal(p).filter(g=>g.type===category.id)" :key="group.key" class="batch-isrc-track"><strong>{{providerNames[group.provider]||group.provider}} · {{group.title||p.title}}</strong>
                <table class="batch-original-values"><thead><tr><th>字段</th><th>本地</th><th>关联商品</th></tr></thead><tbody><tr v-for="difference in group.values" :key="difference.field"><td>{{difference.field==='unmatched'?'商品身份':differenceLabels[difference.field]||difference.field}}</td><td>{{difference.original??'—'}}</td><td>{{difference.linked??'—'}}<small v-if="difference.linkedMaximum">（曲目最大规格）</small></td></tr></tbody></table>
              </div>
            </section>
          </template>
          <p v-for="(message,provider) in p.originalProductErrors" :key="provider" class="error-text">{{providerNames[provider]||provider}}：{{message}}</p>
        </details>
        <div v-if="p.visible.length||p.unfilled.length" class="batch-preview-groups">
          <template v-for="part in [{key:'fill',groups:p.groups,count:p.visible.length},{key:'missing',groups:p.missingGroups,count:p.unfilled.length}]" :key="part.key">
            <details v-if="part.count" class="batch-result-section" :open="part.key==='fill'||planned.length===1||!p.visible.length">
              <summary class="batch-result-title"><strong>{{part.key==='fill'?'可补全':'未补全明细'}}</strong><small>{{part.count}} 项</small></summary>
              <div class="batch-result-body">
                <section v-if="part.groups.album.length" class="batch-preview-group">
                  <header class="batch-group-head"><strong>Album</strong><small>{{part.groups.album.length}} 项</small></header>
                  <div class="batch-group-values"><div v-for="w in part.groups.album" :key="w.field" class="batch-write" :class="{'batch-diagnostic':part.key==='missing'}"><span class="batch-field-label">{{fieldName(w.scope,w.field)}}</span><template v-if="part.key==='fill'"><span v-if="Object.hasOwn(w,'value')" class="batch-field-value">{{displayValue(w.value)}}</span><small class="batch-field-source">{{providerNames[w.source]||w.source}}</small></template><div v-else class="batch-attempts"><div v-for="a in w.attempts" :key="a.provider"><small>{{providerNames[a.provider]||a.provider}}</small><span>{{a.reason}}</span></div></div></div></div>
                </section>
                <section v-if="part.groups.trackCount" class="batch-preview-group">
                  <header class="batch-group-head"><strong>Track</strong><small>{{part.groups.trackCount}} 首 · {{part.groups.writeCount}} 项</small></header>
                  <div v-for="d in part.groups.discs" :key="d.disc" class="batch-disc">
                    <div class="batch-disc-head"><span>Disc {{d.disc}}</span><small>{{d.tracks.length}} 首 · {{d.count}} 项</small></div>
                    <div v-for="t in d.tracks" :key="t.id" class="batch-track-group">
                      <div class="batch-track-heading"><span class="batch-track-number">{{t.number||'—'}}</span><strong>{{t.title||'—'}}</strong></div>
                      <div class="batch-track-values"><div v-for="w in t.writes" :key="w.field" class="batch-write" :class="{'batch-diagnostic':part.key==='missing'}"><span class="batch-field-label">{{fieldName(w.scope,w.field)}}</span><template v-if="part.key==='fill'"><span v-if="Object.hasOwn(w,'value')" class="batch-field-value">{{displayValue(w.value)}}</span><small class="batch-field-source">{{providerNames[w.source]||w.source}}</small></template><div v-else class="batch-attempts"><div v-for="a in w.attempts" :key="a.provider"><small>{{providerNames[a.provider]||a.provider}}</small><span>{{a.reason}}</span></div></div></div></div>
                    </div>
                  </div>
                </section>
              </div>
            </details>
          </template>
        </div><p v-else class="muted">{{fields.album.length||fields.track.length?'所选字段已齐全。':'请选择要查看的字段。'}}</p>
      </details>
    </template>
    <div v-if="failures.length" class="batch-errors"><strong>未完成的专辑</strong><p v-for="(f,i) in failures" :key="i" class="error-text">{{f.title}}：{{f.message}}</p></div>
    <template #footer><button v-if="preparing||running" class="btn" :disabled="stop" @click="stop=true">{{stop?'正在停止…':'停止'}}</button><template v-else><button class="btn" @click="closePreview">{{completed?'关闭':'取消'}}</button><button v-if="!completed" class="btn primary" :disabled="!totalWrites||confirming" @click="execute">确认写入 {{totalWrites}} 项</button></template></template>
  </UiDialog>
  <IsrcConfirmDialog :conflicts="isrcConflicts" @decision="finishIsrcConfirmation"/>
</template>
<style scoped>
:global(.ui-dialog.metadata-fill-dialog){width:min(850px,calc(100vw - 32px));overflow:hidden}:global(.metadata-fill-dialog .ui-dialog-inner){display:flex;flex-direction:column;box-sizing:border-box;max-height:calc(100dvh - 34px)}:global(.metadata-fill-dialog .ui-dialog-head),:global(.metadata-fill-dialog .ui-dialog-footer){flex:none}:global(.metadata-fill-dialog .ui-dialog-content){min-height:0;overflow:auto}

.batch-page{min-width:0;display:flex;flex-direction:column;gap:12px}.batch-intro{font-size:12px;line-height:1.6}.batch-inline{display:flex;align-items:center;gap:6px;flex-wrap:wrap}.batch-header-actions{gap:8px;flex-wrap:nowrap}.batch-header-actions .btn,.batch-header-actions .icon-btn{height:36px;min-height:36px}.batch-header-actions .icon-btn{width:36px}.batch-header-actions .ic{width:18px;height:18px}.batch-stats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));border:1px solid var(--line);border-radius:9px;background:var(--surface)}.batch-stats>div{padding:12px 14px;border-right:1px solid var(--line)}.batch-stats>div:last-child{border:0}.batch-stats small,.batch-stats strong{display:block}.batch-stats small{color:var(--muted);font-size:11px}.batch-stats strong{font-size:25px;font-weight:620;margin-top:5px;font-variant-numeric:tabular-nums}.batch-filters{display:flex;flex-wrap:wrap;align-items:center;gap:8px}.batch-search{flex:1;min-width:180px;position:relative;display:flex;align-items:center}.batch-search>:deep(.ic){position:absolute;left:10px;width:16px;color:var(--muted);pointer-events:none}.batch-search :deep(input){width:100%;height:38px;min-height:38px;padding:0 38px 0 33px;min-width:0;font-size:13px;line-height:1.4}:deep(.batch-search-clear.icon-btn){position:absolute;right:3px;top:50%;transform:translateY(-50%);width:32px;height:32px}.batch-select{justify-content:flex-start;font-size:12px}.batch-select :deep(.ui-checkbox){margin-right:4px;min-height:32px}.batch-select>.muted{margin-left:auto}.batch-table{overflow-x:auto;max-width:100%;border:1px solid var(--line);border-radius:9px;background:var(--surface)}.batch-table table{width:100%;border-collapse:collapse;min-width:790px;font-size:12px}.batch-table td,.batch-table th{text-align:left;padding:9px 8px;border-bottom:1px solid var(--line);white-space:nowrap}.batch-table th{font-size:11px;color:var(--muted);font-weight:550;background:var(--surface2)}.batch-table tr:last-child td{border-bottom:0}.batch-table tr.selected{background:color-mix(in srgb,var(--accent) 6%,var(--surface))}.batch-table td:first-child,.batch-table th:first-child{padding-left:12px}.batch-album{display:flex;align-items:center;gap:9px;min-width:160px;max-width:290px}.batch-album :deep(.art){width:36px;height:36px;flex:none}.batch-album :deep(.cover-empty svg){width:22px;height:22px}.batch-album>div{min-width:0}.batch-album strong,.batch-album small{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.batch-album small{color:var(--muted);font-size:10px;margin-top:4px}.batch-status{display:inline-flex;align-items:center;gap:5px;border:0;background:transparent;color:var(--muted);padding:5px 0;font-size:11px;cursor:pointer}.batch-status i{width:6px;height:6px;border-radius:50%;background:var(--line2)}.batch-status.cached{color:var(--green)}.batch-status.cached i{background:var(--green)}.batch-status.bound i{background:#b08346}.batch-status.error{color:var(--text)}.batch-status.error i{background:#b08346}.batch-status:hover{text-decoration:underline}.batch-num{font-variant-numeric:tabular-nums;text-align:right!important}.batch-fillable{color:var(--accent);font-weight:650}.batch-table .batch-inline{flex-wrap:nowrap;gap:2px}.batch-table .batch-empty{text-align:center;padding:28px}.batch-pagination{justify-content:space-between}.batch-bottom{position:sticky;bottom:0;display:flex;justify-content:space-between;align-items:center;gap:10px;padding:12px 14px;border:1px solid var(--line2);border-radius:9px;background:var(--surface);z-index:1}.batch-bottom-actions{display:flex;align-items:center;gap:8px;flex:none}.batch-bottom small{display:block;margin-top:4px;font-size:11px}.batch-scopes{display:grid;grid-template-columns:1fr 1fr;gap:10px}.batch-scopes section{border:1px solid var(--line);padding:12px;border-radius:8px}.batch-fields{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px 12px;margin-top:10px}.batch-fields :deep(.ui-checkbox){min-width:0;overflow-wrap:anywhere}.batch-preview-total{display:flex;align-items:baseline;flex-wrap:wrap;gap:4px 12px;margin:14px 0}.batch-detail{border:1px solid var(--line);border-radius:7px;margin:7px 0;padding:9px 10px}.batch-detail summary{cursor:pointer;overflow-wrap:anywhere}.batch-detail p{margin-top:8px;font-size:12px;overflow-wrap:anywhere}.batch-album-detail{padding:0;overflow:hidden}.batch-album-summary{display:flex;gap:10px;align-items:center;padding:13px 14px;list-style:none}.batch-album-summary::-webkit-details-marker{display:none}.batch-album-summary::before{content:'';width:7px;height:7px;border-right:1.5px solid var(--muted);border-bottom:1.5px solid var(--muted);transform:rotate(-45deg);flex:none;margin-right:3px}.batch-album-detail[open]>.batch-album-summary::before{transform:rotate(45deg)}.batch-summary-title{display:grid;gap:3px;flex:1;min-width:0}.batch-summary-title strong{font-size:14px}.batch-summary-title small{font-size:11px}.batch-summary-count{display:grid;gap:3px;text-align:right;font-size:11px;color:var(--muted);flex:none;font-variant-numeric:tabular-nums}.batch-album-detail[open]>.batch-album-summary{border-bottom:1px solid var(--line)}.batch-preview-groups{display:grid;gap:12px;padding:12px}.batch-result-section{min-width:0}.batch-result-title{display:flex;align-items:center;gap:8px;padding:7px 0;list-style:none;font-size:13px}.batch-result-title::-webkit-details-marker{display:none}.batch-result-title::before{content:"";width:6px;height:6px;border-right:1.5px solid var(--muted);border-bottom:1.5px solid var(--muted);transform:rotate(-45deg);margin-right:2px}.batch-result-section[open]>.batch-result-title::before{transform:rotate(45deg)}.batch-result-title small{color:var(--muted);margin-left:auto;font-size:11px}.batch-result-body{display:grid;gap:9px;padding-top:5px}.batch-attempts{grid-column:2/-1;display:grid;gap:5px;min-width:0}.batch-attempts>div{display:grid;grid-template-columns:minmax(68px,.8fr) minmax(0,2fr);gap:8px;align-items:baseline}.batch-attempts small{color:var(--muted);font-size:11px}.batch-attempts span{font-size:12px;overflow-wrap:anywhere}.batch-preview-group{min-width:0;border:1px solid var(--line);border-radius:8px;overflow:hidden}.batch-group-head{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:9px 12px;background:var(--surface2);border-bottom:1px solid var(--line);font-size:12px}.batch-group-head small,.batch-disc-head small{font-size:11px;color:var(--muted);font-variant-numeric:tabular-nums}.batch-group-values{padding:3px 12px}.batch-disc-head{display:flex;justify-content:space-between;align-items:center;gap:8px;padding:8px 12px;color:var(--muted);font-size:11px;border-bottom:1px solid var(--line)}.batch-disc+.batch-disc{border-top:1px solid var(--line2)}.batch-track-group{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,2.4fr);gap:12px;padding:10px 12px;align-items:start}.batch-track-group+.batch-track-group{border-top:1px solid var(--line)}.batch-track-heading{display:flex;gap:7px;align-items:baseline;min-width:0;font-size:12px;line-height:1.5}.batch-track-heading strong{font-weight:550;overflow-wrap:anywhere;min-width:0}.batch-track-number{color:var(--muted);font-variant-numeric:tabular-nums;min-width:20px;flex:none}.batch-track-values{display:grid;gap:2px;min-width:0}.batch-write{display:grid;grid-template-columns:minmax(70px,.9fr) minmax(0,2.2fr) minmax(58px,.7fr);align-items:baseline;gap:8px;font-size:12px;padding:4px 0;overflow-wrap:anywhere;line-height:1.5}.batch-group-values .batch-write+.batch-write{border-top:1px solid var(--line)}.batch-field-label,.batch-field-source{color:var(--muted)}.batch-field-value{white-space:pre-wrap;min-width:0}.batch-field-source{font-size:10px;text-align:right}.batch-album-detail>p{padding:0 14px 12px}.batch-progress{display:grid;gap:8px}.batch-errors{margin-top:12px;display:grid;gap:6px}.batch-errors p{overflow-wrap:anywhere}.batch-page button:disabled,.batch-search :deep(button:disabled),.batch-isrc-filters :deep(button:disabled),.batch-pagination :deep(button:disabled){cursor:default;opacity:.55}.batch-scope-head{display:flex;align-items:center;justify-content:space-between;gap:6px}.batch-scope-toggle{display:none}.batch-mobile-label{display:none}.batch-status-value{display:inline-flex;align-items:center;gap:5px}.batch-choice-count{margin-left:4px;font-variant-numeric:tabular-nums}
.batch-isrc-filters{display:flex;flex-wrap:wrap;gap:6px}.batch-isrc-filters :deep(.btn){gap:5px;white-space:normal}.batch-isrc-filters :deep(.btn.active){color:var(--accent);border-color:var(--accent)}.batch-isrc-filters :deep(small){font-variant-numeric:tabular-nums}.batch-isrc-counts{display:flex;flex-wrap:wrap;gap:4px 12px;font-size:11px;line-height:1.5;margin-top:4px}.batch-isrc-detail{margin:8px 12px;min-width:0}.batch-isrc-track{padding:10px 12px;border-top:1px solid var(--line)}.batch-isrc-values{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:5px 12px;margin:8px 0;font-size:12px;line-height:1.5}.batch-isrc-values dt{color:var(--muted);overflow-wrap:anywhere;min-width:0}.batch-isrc-values dd{margin:0;text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
/* Mobile: one album card per row, using the same cells and actions as the table. */
@media(max-width:740px){
  :global(.extension-page:has(.batch-page)>.section-head){flex-wrap:nowrap;align-items:center;gap:8px;margin-bottom:14px}
  :global(.extension-page:has(.batch-page)>.section-head h1){font-size:clamp(22px,6vw,26px);line-height:1.2;letter-spacing:-.025em}
  :global(.extension-page:has(.batch-page) .extension-page-actions){align-self:center}
  .batch-header-actions{gap:4px}.batch-header-actions .btn,.batch-header-actions .icon-btn{width:38px;height:38px;min-height:38px;min-width:38px;padding:0}.batch-header-actions .batch-settings{border:0;background:transparent;color:var(--muted)}.batch-header-actions .batch-settings span{display:none}.batch-header-actions .ic{width:19px;height:19px}
  .batch-page{gap:16px}.batch-page .btn,.batch-isrc-filters :deep(.btn){min-height:40px}.batch-mobile-label{display:block}.batch-intro{font-size:13px;line-height:1.55}
  .batch-stats{grid-template-columns:repeat(2,minmax(0,1fr))}.batch-stats>div{display:grid;grid-template-rows:auto auto;align-content:center;justify-content:start;gap:3px;padding:8px 10px;min-height:58px}.batch-stats>div:nth-child(2){border-right:0}.batch-stats>div:nth-child(-n+2){border-bottom:1px solid var(--line)}.batch-stats small{font-size:12px;line-height:1.4}.batch-stats strong{font-size:18px;margin:0;white-space:nowrap;min-width:0}
  
  .batch-filters{display:flex;flex-wrap:wrap}.batch-search{min-width:0}.batch-search :deep(input){height:36px;min-height:36px;max-height:36px;padding-block:0;box-sizing:border-box}:deep(.batch-search-clear.icon-btn){height:30px;width:30px;min-height:30px}
  .batch-select{display:grid;grid-template-columns:1fr auto auto;gap:8px}.batch-select>.muted{grid-column:1/-1;margin:0;font-size:12px;line-height:1.4}.batch-select .btn{padding:0 10px;min-height:36px;min-width:0;font-size:12px}.batch-select :deep(.ui-checkbox){margin-right:0;gap:6px;font-size:12px;min-height:36px}
  .batch-table{overflow:visible;border:0;border-radius:0;background:transparent}.batch-table table,.batch-table thead,.batch-table tbody{display:block;width:100%;min-width:0}.batch-table thead{display:none}.batch-table th{display:none}.batch-table td{padding:0;border:0;white-space:normal;min-width:0}.batch-table td:first-child{padding:0}
  .batch-table .batch-list-row{position:relative;display:grid;grid-template-columns:repeat(3,minmax(0,1fr));align-items:center;gap:12px 8px;padding:13px 12px;margin-bottom:12px;border:1px solid var(--line);border-radius:10px;background:var(--surface)}.batch-table .batch-list-row.selected{border-color:color-mix(in srgb,var(--accent) 45%,var(--line));background:color-mix(in srgb,var(--accent) 3%,var(--surface))}
  .batch-row-check{position:absolute;top:13px;left:6px;width:36px;height:48px}.batch-row-check :deep(.ui-checkbox){display:flex;align-items:center;justify-content:center;width:36px;height:48px;min-height:0;gap:0}.batch-row-check :deep(.ui-checkbox-mark){width:17px;height:17px}.batch-row-check :deep(.ui-checkbox input){left:9px}.batch-row-album{grid-column:1/-1;padding-left:34px!important}.batch-album{min-width:0;max-width:none;gap:10px;min-height:48px}.batch-album :deep(.art){width:48px;height:48px}.batch-album strong,.batch-album small{white-space:normal;overflow-wrap:anywhere;text-overflow:clip}.batch-album strong{font-size:14px;line-height:1.4}.batch-album small{font-size:12px;line-height:1.45;margin-top:4px}
  .batch-row-provider{grid-column:span 1;border-top:1px solid var(--line)!important;padding-top:9px!important}.batch-status{width:100%;min-height:38px;display:flex;flex-direction:column;justify-content:center;align-items:flex-start;gap:4px;padding:0 2px;border:0;background:transparent;text-align:left;overflow-wrap:anywhere}.batch-status>.batch-mobile-label{color:var(--text);font-size:12px;font-weight:550}.batch-status-value{font-size:12px;gap:5px}.batch-status-value i{flex:none}
  .batch-row-metric{grid-column:span 1;border-top:1px solid var(--line)!important;padding:9px 2px 0!important;text-align:left!important;font-size:18px;line-height:1.3}.batch-row-metric .batch-mobile-label{font-size:12px;color:var(--muted);font-weight:400;white-space:normal;line-height:1.35;margin-bottom:4px}.batch-row-metric.batch-fillable{grid-column:span 1}.batch-row-actions{grid-column:1/-1;border-top:1px solid var(--line)!important;padding-top:5px!important;width:100%}.batch-row-actions .batch-inline{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:6px}.batch-row-actions .icon-btn{width:100%;height:40px;padding:0 4px;gap:6px;flex:none;font-size:12px}.batch-row-actions .ic{width:18px;height:18px}.batch-pagination :deep(.icon-btn){width:38px;height:38px}.batch-table .batch-empty{display:block}
  .batch-bottom{position:sticky;bottom:0;gap:12px;padding:12px;box-shadow:0 -3px 12px #0001}.batch-bottom>div{min-width:0;font-size:13px}.batch-bottom-actions{display:flex;align-items:center;gap:8px;flex:none}.batch-bottom small{line-height:1.45;font-size:11px}.batch-bottom-actions .btn{flex:none;padding:0 12px;min-height:42px}.batch-bottom{flex-wrap:wrap}.batch-bottom-actions{margin-left:auto}
  /* Full-height preview avoids a narrow nested modal, with a single scroll region. */
  :global(.ui-dialog.metadata-fill-dialog){inset:0;margin:0;width:100%;height:100dvh;max-height:none;border:0;border-radius:0}
  :global(.metadata-fill-dialog .ui-dialog-inner){height:100%;max-height:none;gap:10px;padding:0}
  :global(.metadata-fill-dialog .ui-dialog-head){padding:calc(12px + env(safe-area-inset-top,0px)) max(14px,env(safe-area-inset-right,0px)) 10px max(14px,env(safe-area-inset-left,0px));border-bottom:1px solid var(--line);align-items:center}
  :global(.metadata-fill-dialog .ui-dialog-head>.icon-btn){width:44px;height:44px}
  :global(.metadata-fill-dialog .ui-dialog-content){flex:1;min-height:0;padding:0 max(12px,env(safe-area-inset-right,0px)) 8px max(12px,env(safe-area-inset-left,0px));overscroll-behavior:contain}
  :global(.metadata-fill-dialog .ui-dialog-footer){padding:10px max(14px,env(safe-area-inset-right,0px)) calc(10px + env(safe-area-inset-bottom,0px)) max(14px,env(safe-area-inset-left,0px));background:var(--surface);gap:8px;flex-wrap:nowrap}
  :global(.metadata-fill-dialog .ui-dialog-footer .btn){min-height:44px;flex:1;min-width:0}
  :global(.metadata-fill-dialog .ui-dialog-footer .primary){flex:2}
  .batch-scopes{grid-template-columns:minmax(0,1fr);gap:8px}.batch-scopes section{padding:8px 10px}.batch-fields{gap:0 8px;margin-top:2px}.batch-scopes :deep(.ui-checkbox){min-height:36px;width:100%;font-size:12px;gap:6px}.batch-fields :deep(.ui-checkbox-label){display:flex;align-items:baseline;justify-content:space-between;gap:4px;flex:1;min-width:0}.batch-choice-name{overflow-wrap:anywhere}.batch-choice-count{margin:0;flex:none}
  .batch-scope-toggle{display:flex;gap:5px;min-height:44px;min-width:64px;padding:0 5px;color:var(--muted)}.batch-scope-toggle small{font-size:11px;white-space:nowrap}.batch-scope-open .batch-scope-toggle .ic{transform:rotate(180deg)}.batch-scopes section:not(.batch-scope-open) .batch-fields{display:none}.batch-scope-head :deep(.ui-checkbox){flex:1;min-height:44px}.batch-scopes section{padding:0 10px}.batch-scope-open .batch-fields{padding-bottom:8px}
  .batch-preview-total{display:grid;gap:3px;margin:12px 0;font-size:13px}.batch-album-summary{padding:11px 10px;min-height:48px;gap:8px}.batch-summary-count{max-width:92px;text-align:right}.batch-preview-groups{padding:7px;gap:9px}.batch-group-head{padding:9px 10px}.batch-group-values{padding:2px 10px}.batch-disc-head{padding:8px 10px}.batch-track-group{grid-template-columns:minmax(0,1fr);gap:5px;padding:10px}.batch-track-heading{font-size:13px}.batch-track-values{padding-left:0;gap:0}.batch-track-values .batch-write+.batch-write{border-top:1px solid var(--line)}
  .batch-attempts{grid-column:1/-1;grid-row:2}.batch-attempts>div{grid-template-columns:minmax(66px,.9fr) minmax(0,2fr)}
  .batch-write{grid-template-columns:minmax(0,1fr) auto;gap:2px 8px;padding:7px 0;font-size:12px}.batch-field-label{grid-column:1;grid-row:1;font-size:11px}.batch-field-source{grid-column:2;grid-row:1;font-size:10px}.batch-field-value{grid-column:1/-1;grid-row:2;font-size:13px;line-height:1.5}
}
@media(max-width:360px){.batch-stats>div{padding:10px 8px}.batch-select .btn{padding-inline:7px}.batch-row-actions .icon-btn{gap:4px}}
@media(max-width:740px){.batch-many-providers .batch-row-provider{grid-column:1/-1!important}.batch-many-providers .batch-row-provider .batch-status{width:100%;justify-content:space-between}}
.batch-tabs{border-bottom:1px solid var(--line)}.batch-original-category h4{margin:10px 12px 4px;font-size:12px;color:var(--muted)}.batch-original-values{width:100%;table-layout:fixed;border-collapse:collapse;margin:8px 0;font-size:12px;text-align:left}.batch-original-values th,.batch-original-values td{padding:5px 4px;overflow-wrap:anywhere;vertical-align:top}.batch-original-values th{color:var(--muted);font-weight:500}.batch-original-values td:nth-child(n+2){font-variant-numeric:tabular-nums}.batch-original-values small{display:block;color:var(--muted)}
@media(max-width:740px){.batch-tabs{flex-wrap:nowrap;overflow-x:auto;overflow-y:hidden;scrollbar-width:none}.batch-tabs::-webkit-scrollbar{display:none}.batch-tabs :deep(.ui-tab),.batch-tabs :deep(.ui-tab.ui-tab-dropdown){display:inline-flex;flex:0 0 auto;flex-direction:row;align-items:center;justify-content:center;gap:4px;white-space:nowrap;height:36px;min-height:36px;padding:0 8px;font-size:12px;box-sizing:border-box}.batch-tabs :deep(.ui-tab small){margin:0;white-space:nowrap;font-size:11px}}
.cache-panel{display:flex;flex-direction:column;gap:12px;min-width:0}.cache-table table{min-width:520px}.cache-table .batch-album{max-width:340px}.cache-table .batch-album>div{min-width:0}.cache-row-size{display:block;margin-top:3px;font-size:11px}.cache-preview-list>div{display:grid;gap:3px;padding:8px 0;border-bottom:1px solid var(--line);overflow-wrap:anywhere}.cache-preview-list>div:last-child{border:0}.cache-confirm{display:grid;gap:10px}.cache-confirm p{margin:0}.cache-preview-list{border:1px solid var(--line);border-radius:8px;padding:0 10px}.cache-preview-list strong{font-size:13px}.cache-preview-list small{font-size:11px}

@media(max-width:740px){
  .cache-table table{min-width:0}.cache-table .cache-list-row{align-items:stretch;grid-template-columns:minmax(0,1.2fr) minmax(0,1fr) minmax(0,1fr);column-gap:0;row-gap:10px}
  .cache-table .batch-row-provider,.cache-table .batch-row-metric{border-top:1px solid var(--line)!important;padding:8px 4px 0!important;font-size:13px;line-height:1.4;overflow-wrap:anywhere;align-self:stretch;min-width:0}
  .cache-table .batch-row-provider{padding-left:0!important}.cache-table .cache-row-date{padding-right:0!important;font-size:12px}.cache-table .batch-mobile-label{font-size:11px;line-height:16px;font-weight:400;color:var(--muted);margin:0 0 4px;white-space:nowrap}.cache-table .cache-metric-value{display:block;line-height:18px}.cache-table .cache-row-size{margin:0;line-height:16px;white-space:nowrap}.cache-table .batch-album{max-width:none}
}

.batch-toolbar{display:flex;align-items:center;flex-wrap:wrap;gap:8px 12px;min-width:0}.batch-query{display:flex;align-items:center;gap:8px;flex:1 1 280px;min-width:0}.batch-query .batch-search{min-width:0;flex:1 1 120px}.batch-query :deep(.ui-select){width:auto;flex:0 1 138px;min-width:100px;max-width:40%;height:38px;min-height:38px;gap:6px;padding-inline:9px;font-size:13px}.batch-query :deep(.ui-select>span){overflow:hidden;white-space:nowrap;text-overflow:ellipsis}.batch-toolbar .batch-select{display:flex;align-items:center;flex-wrap:wrap;gap:6px;flex:0 1 auto;min-width:0}.batch-toolbar .batch-select>.muted{margin:0;white-space:nowrap}.batch-toolbar .batch-select .btn,.batch-toolbar .batch-select :deep(.ui-checkbox){white-space:nowrap;flex:none}.cache-bottom{flex-wrap:nowrap}.cache-selected-summary{display:flex;align-items:baseline;flex-wrap:wrap;gap:3px 10px;min-width:0}.cache-selected-summary small{margin:0;white-space:normal}.cache-bottom .batch-bottom-actions{margin-left:auto}
@media(max-width:740px){.batch-toolbar{gap:6px 8px}.batch-query{gap:6px;flex-basis:240px}.batch-query :deep(.ui-select){height:36px;min-height:36px;max-height:36px;padding-block:0;box-sizing:border-box}.batch-toolbar .batch-select{gap:6px}.batch-toolbar .batch-select .btn,.batch-toolbar .batch-select :deep(.ui-checkbox){height:34px;min-height:34px}.batch-toolbar .batch-select>.muted{font-size:11px}.cache-bottom{flex-wrap:nowrap}.cache-selected-summary{gap:2px 8px}}

.batch-conflict-banner{display:grid;gap:5px;padding:10px 12px;margin:10px 0 12px;border:1px solid color-mix(in srgb,#c34d47 45%,var(--line));background:color-mix(in srgb,#c34d47 6%,var(--surface));border-radius:8px;overflow-wrap:anywhere;font-size:13px}
.batch-conflict-warning{color:#a52e2b;color:light-dark(#a52e2b,#ff9b98)}.batch-conflict-banner small{color:var(--muted);line-height:1.5}.batch-album-conflict{border-color:color-mix(in srgb,#c34d47 50%,var(--line));border-left:3px solid #c34d47}.batch-conflict-label{justify-self:start;font-weight:600;line-height:1.5}.batch-conflict-detail{margin:10px 12px;border:1px solid color-mix(in srgb,#c34d47 28%,var(--line));border-radius:7px;overflow:hidden}.batch-conflict-detail header{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:9px 10px;background:color-mix(in srgb,#c34d47 5%,var(--surface));font-size:12px}.batch-conflict-track{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.1fr);align-items:start;gap:8px 16px;padding:10px;border-top:1px solid var(--line);min-width:0}.batch-conflict-track .batch-track-heading{flex-wrap:wrap}.batch-conflict-values{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:4px 10px;margin:0;font-size:12px}.batch-conflict-values dt{color:var(--muted);overflow-wrap:anywhere}.batch-conflict-values dd{margin:0;text-align:right;font-variant-numeric:tabular-nums;overflow-wrap:anywhere;user-select:text}
@media(max-width:600px){.batch-conflict-track{grid-template-columns:minmax(0,1fr);gap:6px}}
</style>

