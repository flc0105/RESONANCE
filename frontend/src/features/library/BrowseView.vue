<script setup>
import {ref,computed,watch,onBeforeUnmount} from 'vue'
import {useRoute,useRouter} from 'vue-router'
import {Building2,Disc3,PenLine,MicVocal,UserRound,Shapes,Music,Users,Calendar,Tag,Guitar,AudioLines,Database,SlidersHorizontal,ChevronRight,ChevronUp,ChevronDown,ListStart,ListPlus,Plus} from 'lucide-vue-next'
import {api,query} from '../../core/http/api'
import {browserStorage} from '../../app/session/session-state.js'
import {useLibrary} from './library'
import {usePlayer} from '../playback/player'
import {fetchLibraryPages} from './library-position.js'
import {trackSortOptions} from './track-sort.js'
import {selectableBrowseFields,selectedBrowseFields,readBrowseFields,saveBrowseFields,browseValues,browseLocation,browseScope} from './browse-state.js'
import UiChoiceGroup from '../../shared/ui/UiChoiceGroup.vue'
import UiSearchField from '../../shared/ui/UiSearchField.vue'
import UiSelect from '../../shared/ui/UiSelect.vue'
import UiDialog from '../../shared/ui/UiDialog.vue'
import UiCheckbox from '../../shared/ui/UiCheckbox.vue'
import IconButton from '../../shared/ui/IconButton.vue'
import PlayMenu from '../../shared/ui/PlayMenu.vue'
import UiActionMenu from '../../shared/ui/UiActionMenu.vue'
import AlbumCard from './components/AlbumCard.vue'
import TrackTable from './components/TrackTable.vue'
import TrackDisplaySettings from './components/TrackDisplaySettings.vue'

const route=useRoute(),router=useRouter(),l=useLibrary(),p=usePlayer(),storage=browserStorage()
const icons={Building2,Disc3,PenLine,MicVocal,UserRound,Shapes,Music,Users,Calendar,Tag,Guitar,AudioLines,Database}
const fieldIcon=f=>Object.hasOwn(icons,f?.icon)?icons[f.icon]:Shapes
const catalog=ref(null),preferred=ref(readBrowseFields(storage)),catalogError=ref(''),catalogBusy=ref(false)
const selectable=computed(()=>selectableBrowseFields(catalog.value))
const chosen=computed(()=>catalog.value?selectedBrowseFields(catalog.value,preferred.value):[])
const requestedField=computed(()=>catalog.value?.fields.find(f=>f.id===route.query.field))
const fieldId=computed(()=>requestedField.value?.id??chosen.value[0]??selectable.value[0]?.id)
const field=computed(()=>catalog.value?.fields.find(f=>f.id===fieldId.value))
const tabs=computed(()=>{const ids=[...chosen.value];if(field.value&&!ids.includes(fieldId.value))ids.push(fieldId.value);return ids.map(id=>catalog.value.fields.find(f=>f.id===id))})
const value=computed(()=>requestedField.value&&typeof route.query.value==='string'?route.query.value:null)
const scope=computed(()=>['albums','tracks'].includes(route.query.scope)?route.query.scope:browseScope(field.value))
const unit=computed(()=>browseScope(field.value)==='albums'?'专辑':'曲目')
const search=ref(''),valueSort=ref('count'),resultSort=ref(''),items=ref([]),total=ref(0),counts=ref(null),busy=ref(false),error=ref(''),acting=ref(false)
const filtered=computed(()=>browseValues(items.value,search.value,valueSort.value,browseScope(field.value)))
const resultSortOptions=computed(()=>scope.value==='albums'?[{value:'',label:'艺术家名称'},{value:'album',label:'专辑名称'},{value:'recent',label:'最近添加时间'}]:[{value:'',label:'默认排序'},...trackSortOptions])
const valueSortOptions=[{value:'count',label:'数量排序'},{value:'name',label:'名称排序'}]
const actions=[{key:'next',label:'添加为下一首',icon:ListStart},{key:'queue',label:'添加到队列末尾',icon:ListPlus},{key:'playlist',label:'加入歌单',icon:Plus}]
let catalogRequest,request,serial=0,disposed=false
async function loadCatalog(){
 catalogRequest?.abort();const controller=catalogRequest=new AbortController();catalogBusy.value=true;catalogError.value=''
 try{const data=await api('/browse/fields','GET',undefined,controller.signal);if(!controller.signal.aborted)catalog.value=data}
 catch(e){if(!controller.signal.aborted)catalogError.value=e.message}
 finally{if(!controller.signal.aborted)catalogBusy.value=false}
}
function resultPath(offset=0,limit=100,kind=scope.value){return '/browse/results?'+query({field:fieldId.value,value:value.value,scope:kind,sort:kind===scope.value?resultSort.value:'',offset,limit})}
async function load(more=false){
 request?.abort();const controller=request=new AbortController(),n=++serial;error.value='';busy.value=true
 if(!more){items.value=[];total.value=0;counts.value=null}
 try{
  if(!field.value)return
  if(value.value===null){const rows=await api('/browse/values?'+query({field:fieldId.value}),'GET',undefined,controller.signal);if(n!==serial||disposed)return;items.value=rows;total.value=rows.length}
  else{const data=await api(resultPath(more?items.value.length:0),'GET',undefined,controller.signal);if(n!==serial||disposed)return;items.value=more?[...items.value,...data.items]:data.items;total.value=data.total;counts.value=data.counts}
 }catch(e){if(n===serial&&!controller.signal.aborted&&!disposed)error.value=e.message}
 finally{if(n===serial&&!disposed)busy.value=false}
}
function selectField(id){if(id!==fieldId.value||value.value!==null)router.push(browseLocation(id))}
function selectScope(kind){if(kind!==scope.value)router.replace(browseLocation(fieldId.value,value.value,kind))}
watch([fieldId,value,scope,()=>!!catalog.value,()=>!!field.value],()=>{search.value='';resultSort.value='';load()},{immediate:true})
function changeResultSort(sort){if(sort!==resultSort.value){resultSort.value=sort;load()}}
watch(()=>l.revision,()=>{loadCatalog();if(field.value)load()})
loadCatalog()
async function act(kind){
 if(acting.value||busy.value||!counts.value?.tracks)return
 const n=serial,current=()=>!disposed&&serial===n;acting.value=true
 try{
  if(kind==='shuffle'){
   await p.startRandom({browse_field:fieldId.value,browse_value:value.value},current,scope.value==='tracks'&&items.value.length===total.value?items.value:null);return
  }
  const result=await fetchLibraryPages((offset,limit)=>api(resultPath(offset,limit,'tracks')),{count:Infinity,pageSize:500,isCurrent:current})
  if(!result?.items.length||!current())return
  if(kind==='play')await p.playList(result.items,0,false)
  else if(kind==='playlist')l.choose(result.items)
  else if(await p.add(result.items,kind==='next'))l.notify(kind==='next'?'已添加为下一首':'已添加到队列末尾')
 }catch(e){if(current())l.fail(e)}finally{acting.value=false}
}
const settingsOpen=ref(false),draft=ref([]),fieldSearch=ref('')
const fieldSource=f=>f.roles?.length ? f.path+' · '+f.roles.join(' / ') : f.path
const availableFields=computed(()=>{const q=fieldSearch.value.trim().toLocaleLowerCase();return selectable.value.filter(f=>!draft.value.includes(f.id)&&[f.label,fieldSource(f)].some(s=>s.toLocaleLowerCase().includes(q)))})
const draftFields=computed(()=>draft.value.map(id=>selectable.value.find(f=>f.id===id)).filter(Boolean))
function openSettings(){draft.value=[...chosen.value];fieldSearch.value='';settingsOpen.value=true}
function toggleField(id,enabled){draft.value=enabled?[...draft.value,id]:draft.value.filter(x=>x!==id)}
function moveField(index,delta){const next=draftFields.value.map(f=>f.id),target=index+delta;if(target<0||target>=next.length)return;[next[index],next[target]]=[next[target],next[index]];draft.value=next}
function saveSettings(){
 if(!draftFields.value.length)return
 const ids=draftFields.value.map(f=>f.id);preferred.value=ids
 if(!saveBrowseFields(storage,ids))l.notify('无法保存浏览偏好，本次会话仍然有效。')
 settingsOpen.value=false
 if(field.value?.selectable&&!ids.includes(fieldId.value))router.replace(browseLocation(ids[0]))
}
onBeforeUnmount(()=>{disposed=true;serial++;catalogRequest?.abort();request?.abort()})
</script>
<template>
<section class="view runtime-view browse-view" id="browse">
  <div v-if="value!==null" class="breadcrumb"><RouterLink :to="browseLocation(fieldId)">分类浏览</RouterLink><ChevronRight class="ic"/><span>{{field?.label}}</span><ChevronRight class="ic"/><span>{{value}}</span></div>
  <div class="section-head browse-heading"><div><div class="eyebrow">BROWSE</div><div class="track-heading-line"><h1>{{value===null?'分类浏览':value}}</h1></div></div><IconButton :icon="SlidersHorizontal" label="分类设置" :disabled="!catalog" @click="openSettings"/></div>
  <div v-if="catalog" class="browse-tabs-wrap">
    <UiChoiceGroup class="browse-tabs" label="浏览分类" variant="primary" :items="tabs" :model-value="fieldId||''" @update:model-value="selectField"><template #default="{item}"><component :is="fieldIcon(item)" class="ic"/>{{item.label}}</template></UiChoiceGroup>
  </div>
  <div v-if="catalogError" class="notice error-text">{{catalogError}} <button class="btn" @click="loadCatalog">重试</button></div>
  <template v-if="field&&value===null">
    <div class="browse-toolbar">
      <UiSearchField v-model="search" class="browse-search" :input-attrs="{type:'search',placeholder:'搜索当前分类…','aria-label':'搜索当前分类'}" :show-clear="!!search" :clear-attrs="{class:'icon-btn','aria-label':'清除搜索'}" @clear="search=''"/>
      <UiSelect v-model="valueSort" :options="valueSortOptions" aria-label="分类排序"/>
    </div>
    <div class="browse-list-head"><span>{{fieldSource(field)}}</span><span>{{unit}}</span></div>
    <div class="browse-list">
      <RouterLink v-for="row in filtered" :key="row.value" class="browse-row" :to="browseLocation(fieldId,row.value)">
        <span class="browse-row-icon"><component :is="fieldIcon(field)" class="ic"/></span><span class="browse-name">{{row.value}}</span><span class="browse-count">{{row[browseScope(field)]}}</span><ChevronRight class="ic browse-chevron"/>
      </RouterLink>
    </div>
    <p v-if="!busy&&!error&&!filtered.length" class="empty-state">{{search?'没有匹配的分类':'暂无分类数据'}}</p>
  </template>
  <template v-else-if="field&&value!==null">
    <div class="browse-toolbar browse-detail-toolbar"><UiChoiceGroup class="browse-tabs" label="结果范围" variant="primary" :items="[{id:'albums',label:'专辑'+(counts?' · '+counts.albums:'')},{id:'tracks',label:'曲目'+(counts?' · '+counts.tracks:'')}]" :model-value="scope" @update:model-value="selectScope"/>
      <div class="browse-actions"><UiSelect :model-value="resultSort" :options="resultSortOptions" aria-label="结果排序" @update:model-value="changeResultSort"/><TrackDisplaySettings v-if="scope==='tracks'" scope="library"/><PlayMenu :disabled="busy||acting||!counts?.tracks" @play="act('play')" @shuffle="act('shuffle')"/><UiActionMenu outlined :items="actions" label="分类曲目操作" :disabled="busy||acting||!counts?.tracks" @select="act"/></div>
    </div>
    <div v-if="scope==='albums'" class="album-grid"><AlbumCard v-for="a in items" :key="a.id" :album="a"/></div><TrackTable v-else-if="items.length" :items="items"/>
    <p v-if="!busy&&!error&&!items.length" class="empty-state">{{scope==='albums'?'暂无专辑':'暂无曲目'}}</p>
    <button v-if="items.length<total&&!busy&&!error" class="btn load-more" @click="load(true)">加载更多 · {{items.length}} / {{total}}</button>
  </template>
  <div v-if="error" class="notice error-text">{{error}} <button class="btn" @click="load()">重试</button></div><div v-else-if="busy||catalogBusy&&!catalog" class="empty-state">正在加载…</div>
  <UiDialog v-model="settingsOpen" title="分类设置" dialog-class="browse-settings-dialog">
    <div v-if="settingsOpen" class="browse-settings">
      <section class="browse-settings-group">
        <div class="browse-settings-title"><strong>常用分类</strong><button class="btn" @click="draft=[...catalog.defaults]">恢复默认</button></div>
        <div class="browse-settings-list">
          <div v-for="(f,i) in draftFields" :key="f.id" class="browse-setting-row"><UiCheckbox :model-value="true" :aria-label="f.label" @update:model-value="toggleField(f.id,$event)"/><component :is="fieldIcon(f)" class="ic"/><div class="browse-setting-copy"><strong>{{f.label}}</strong><small>{{fieldSource(f)}}</small></div><IconButton :icon="ChevronUp" :label="'上移 '+f.label" :disabled="i===0" @click="moveField(i,-1)"/><IconButton :icon="ChevronDown" :label="'下移 '+f.label" :disabled="i===draftFields.length-1" @click="moveField(i,1)"/></div>
          <p v-if="!draftFields.length" class="muted small">至少选择一个分类。</p>
        </div>
      </section>
      <section class="browse-settings-group">
        <div class="browse-settings-title"><strong>可选分类</strong><UiSearchField v-model="fieldSearch" class="browse-search" :input-attrs="{type:'search',placeholder:'搜索字段或 Credits 职责','aria-label':'搜索可选分类'}"/></div>
        <div class="browse-settings-list">
          <div v-for="f in availableFields" :key="f.id" class="browse-setting-row"><UiCheckbox :model-value="false" :aria-label="f.label" @update:model-value="toggleField(f.id,$event)"/><component :is="fieldIcon(f)" class="ic"/><div class="browse-setting-copy"><strong>{{f.label}}</strong><small>{{fieldSource(f)}}</small></div></div>
          <p v-if="!availableFields.length" class="muted small">没有其他匹配字段。</p>
        </div>
      </section>
    </div>
    <template #footer><button class="btn" @click="settingsOpen=false">取消</button><button class="btn primary" :disabled="!draftFields.length" @click="saveSettings">保存</button></template>
  </UiDialog>
</section>
</template>
<style scoped>
.browse-heading{align-items:center}.browse-heading h1,.browse-view .breadcrumb span{overflow-wrap:anywhere;min-width:0}.browse-heading>div{min-width:0}.browse-tabs-wrap{margin-bottom:20px}.browse-tabs{display:flex;align-items:center;gap:8px;flex-wrap:wrap}.browse-tabs :deep(.btn){gap:6px;white-space:normal;max-width:100%;overflow-wrap:anywhere}.browse-tabs :deep(.ic){flex:none}.browse-toolbar,.browse-actions{display:flex;align-items:center;gap:10px;flex-wrap:wrap}.browse-toolbar{margin-bottom:10px;justify-content:space-between}.browse-toolbar :deep(.ui-select){width:auto;min-width:124px;max-width:100%;flex:none}.browse-search{display:flex;align-items:center;gap:8px;min-width:0;flex:1 1 180px;max-width:420px;min-height:36px;padding:0 10px;border:1px solid var(--line2);border-radius:var(--radius);background:var(--search-bg)}.browse-search:focus-within{border-color:var(--accent)}.browse-search :deep(input){min-width:0;width:100%;flex:1;border:0;background:transparent;outline:none;color:var(--text);font:inherit}.browse-search :deep(.ic){flex:none;color:var(--muted)}.browse-search :deep(.icon-btn){width:26px;height:26px;flex:none}.browse-list-head{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:8px 34px 8px 12px;color:var(--muted);font-size:12px;overflow-wrap:anywhere}.browse-list{border-top:1px solid var(--line)}.browse-row{display:grid;grid-template-columns:34px minmax(0,1fr) auto 16px;align-items:center;gap:12px;padding:10px 12px;min-height:58px;border-bottom:1px solid var(--line);text-decoration:none;color:var(--text)}.browse-row:hover{background:var(--surface2)}.browse-row:focus-visible{outline:2px solid var(--accent);outline-offset:-2px}.browse-row-icon{display:grid;place-items:center;width:34px;height:34px;border-radius:8px;background:var(--surface2);color:var(--muted)}.browse-row-icon .ic{width:19px;height:19px}.browse-name{font-weight:550;overflow-wrap:anywhere}.browse-count{font-variant-numeric:tabular-nums;color:var(--muted);text-align:right}.browse-chevron{width:16px;height:16px;color:var(--muted)}.browse-detail-toolbar{margin-bottom:20px}
:global(.ui-dialog.browse-settings-dialog){width:min(860px,calc(100vw - 32px))}
:global(.browse-settings-dialog .ui-dialog-content){container-type:size;height:380px}
.browse-settings{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));grid-template-rows:minmax(0,1fr);gap:20px;height:100%}
.browse-settings-group{min-width:0;display:grid;grid-template-rows:auto minmax(0,1fr);gap:8px}
.browse-settings-group+.browse-settings-group{border-left:1px solid var(--line);padding-left:20px}
.browse-settings-title{display:flex;align-items:center;justify-content:space-between;gap:12px;min-height:36px}
.browse-settings-title>strong{flex:none}
.browse-settings .browse-search{flex:1;max-width:260px}
.browse-settings-list{min-width:0;overflow:auto;overscroll-behavior:contain;scrollbar-width:thin;scrollbar-color:var(--line2) transparent}
.browse-setting-row{display:flex;align-items:center;gap:8px;min-height:48px;padding:5px 4px}
.browse-setting-row+.browse-setting-row{border-top:1px solid var(--line)}
.browse-setting-row>.ic{flex:none;color:var(--muted)}
.browse-setting-copy{min-width:0;flex:1;overflow-wrap:anywhere}
.browse-setting-copy strong,.browse-setting-copy small{display:block}
.browse-setting-copy small{font-size:11px;color:var(--muted);margin-top:3px}
.browse-setting-row :deep(.icon-btn){flex:none;width:28px;height:28px}
@media(max-width:640px){
  :global(.browse-settings-dialog .ui-dialog-content){height:520px}
  .browse-settings{grid-template-columns:minmax(0,1fr);grid-template-rows:repeat(2,minmax(0,1fr));gap:12px}
  .browse-settings-group+.browse-settings-group{border-left:0;padding-left:0;border-top:1px solid var(--line);padding-top:12px}
  .browse-settings-title{min-height:40px}
  .browse-setting-row{gap:6px}
  @container (max-height:280px){
    .browse-settings{height:auto;grid-template-rows:auto auto}
    .browse-settings-group{grid-template-rows:auto auto}
    .browse-settings-list{overflow:visible}
    .browse-settings-title{position:sticky;top:0;background:var(--surface);z-index:1}
  }
}
@media(max-width:740px){.browse-tabs-wrap{margin-bottom:14px}.browse-tabs{gap:6px}.browse-tabs :deep(.btn){padding:7px 9px}.browse-row{padding:8px 6px;gap:9px;grid-template-columns:30px minmax(0,1fr) auto 14px;min-height:52px}.browse-row-icon{width:30px;height:30px}.browse-list-head{padding-right:26px}.browse-toolbar{gap:8px}.browse-search{max-width:none;flex-basis:130px;min-height:40px}.browse-toolbar :deep(.ui-select){min-width:112px}.browse-actions{gap:6px}.browse-heading h1{font-size:26px}}
</style>
