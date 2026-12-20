<script setup>
import {formatTrackValue} from '../../metadata/track-value.js'
import UiTabs from '../../../shared/ui/UiTabs.vue'
import AlbumMaintenance from './AlbumMaintenance.vue'
import PeopleMaintenance from './PeopleMaintenance.vue'
import MediaCacheMaintenance from './MediaCacheMaintenance.vue'
import UiChoiceGroup from '../../../shared/ui/UiChoiceGroup.vue'
import UiPagination from '../../../shared/ui/UiPagination.vue'
import {ref,computed,onMounted,onBeforeUnmount} from 'vue'
import {ArrowLeft,ArrowRight,Search,Check,Music2,RefreshCw} from 'lucide-vue-next'
import {api,query} from '../../../core/http/api';import {quality,time} from '../../../shared/format/media.js'
import {useLibrary} from '../library'
import UiDialog from '../../../shared/ui/UiDialog.vue'
import Cover from './Cover.vue'
import {albumFields,trackFields} from '../../metadata/metadata-fields.js'
const props=defineProps({sourceId:String}),emit=defineEmits(['close'])
const l=useLibrary(),source=ref(null),target=ref(null),rows=ref([]),search=ref(''),searching=ref(false),candidatePage=ref(0),candidateTotal=ref(0),loading=ref(false),busy=ref(false),error=ref(''),choice=ref(''),metadataChoice=ref(''),metadataConflicts=ref([])
const manualSearchOpen=ref(false)
const tab=ref('album'),visited=ref(['album']),albumPanel=ref(null),peoplePanel=ref(null),cachePanel=ref(null)
const tabs=[{id:'album',label:'专辑与曲目'},{id:'person',label:'人物'},{id:'cache',label:'缓存'}]
const subBusy=computed(()=>!!(albumPanel.value?.busy||albumPanel.value?.loading||peoplePanel.value?.busy||peoplePanel.value?.loading||cachePanel.value?.busy||cachePanel.value?.loading))
const subDialogOpen=computed(()=>!!albumPanel.value?.hasDialog)
function setTab(v){if(busy.value||loading.value||subBusy.value||subDialogOpen.value)return;tab.value=v;if(!visited.value.includes(v)){visited.value=[...visited.value,v];if(v==='person')peoplePanel.value?.refresh();else if(v==='cache')cachePanel.value?.refresh();return}if(v==='album')albumPanel.value?.refresh();else if(v==='person')peoplePanel.value?.refresh();else if(v==='cache')cachePanel.value?.refresh()}
function refreshTab(){if(subBusy.value||loading.value)return;if(tab.value==='album')albumPanel.value?.refresh();else if(tab.value==='person')peoplePanel.value?.refresh();else if(tab.value==='cache')cachePanel.value?.refresh()}
const limit=100;let serial=0,controller
const conflict=computed(()=>source.value?.offset_ms!=null&&target.value?.offset_ms!=null&&source.value.offset_ms!==target.value.offset_ms)
const metadataLabels=Object.fromEntries(trackFields.map(f=>[f.key,f.label])),albumLabels=Object.fromEntries(albumFields.map(f=>[f.key,f.label]))
const mergePlan=ref(null),albumChoice=ref(''),albumMetadataChoice=ref(''),albumIdentifierChoices=ref({})
const albumPlan=computed(()=>mergePlan.value?.album_plan)
const needsAlbumChoice=computed(()=>albumPlan.value?.has_data&&!albumPlan.value.remaining&&!albumChoice.value)
const mergeBlocked=computed(()=>needsAlbumChoice.value||(albumChoice.value==='merge'&&albumPlan.value?.conflicts.length&&!albumMetadataChoice.value)||(albumChoice.value==='merge'&&albumPlan.value?.identifier_conflicts?.some(k=>!albumIdentifierChoices.value[k])))
function resetMergePlan(){mergePlan.value=null;albumChoice.value='';albumMetadataChoice.value='';albumIdentifierChoices.value={}}
const albumValue=(data,key)=>{const value=data.meta[key];return (Array.isArray(value)?value.join('、'):value)||'—'}
const identifierValue=value=>JSON.stringify(value)
const conflictNames=t=>metadataConflicts.value.map(key=>metadataLabels[key]+': '+(formatTrackValue(t?.saved_track_meta?.meta?.[key])||'—')).join(' · ')
const endpoint=id=>'/tracks/'+encodeURIComponent(id)+'/merge'
async function request(fn){
  controller?.abort();controller=new AbortController();const signal=controller.signal,n=++serial
  loading.value=true;error.value=''
  try{await fn(signal,()=>n===serial&&!signal.aborted)}catch(e){if(n===serial&&!signal.aborted)error.value=e.message}finally{if(n===serial)loading.value=false}
}
function autoTrackTarget(s,candidates,sameFile=false){
  if(sameFile&&candidates.length===1)return candidates[0]
  const sameAlbum=t=>{
    const album=String(s.album||'').normalize('NFKC').trim().toLocaleLowerCase()
    const candidate=String(t.album||'').normalize('NFKC').trim().toLocaleLowerCase()
    const artist=String(s.albumartist||'').normalize('NFKC').trim().toLocaleLowerCase()
    const candidateArtist=String(t.albumartist||'').normalize('NFKC').trim().toLocaleLowerCase()
    return !!album&&album===candidate&&(!artist||!candidateArtist||artist===candidateArtist)
  }
  const positioned=candidates.filter(t=>s.disc!=null&&s.track!=null&&t.disc===s.disc&&t.track===s.track)
  const sameAlbumPosition=positioned.filter(sameAlbum)
  if(sameAlbumPosition.length===1)return sameAlbumPosition[0]
  if(candidates.length===1&&sameAlbum(candidates[0])){
    const t=candidates[0],conflict=(s.disc!=null&&t.disc!=null&&s.disc!==t.disc)||(s.track!=null&&t.track!=null&&s.track!==t.track)
    if(!conflict)return t
  }
  return null
}
async function openSource(id){
  source.value=null;target.value=null;search.value='';searching.value=false;manualSearchOpen.value=false;candidatePage.value=0;choice.value='';metadataChoice.value='';metadataConflicts.value=[];resetMergePlan()
  let automatic=null
  await request(async(signal,valid)=>{
    const preview=await api(endpoint(id),'GET',undefined,signal)
    if(!valid())return
    source.value=preview.source;rows.value=[]
    const sameFile=!!preview.same_file_targets?.length
    const related=sameFile?preview.same_file_targets:await api('/tracks/'+encodeURIComponent(id)+'/related','GET',undefined,signal)
    if(!valid())return
    const s=source.value,score=t=>Number(t.album===s.album)*4+Number(t.albumartist===s.albumartist)*2+Number(t.disc===s.disc&&t.track===s.track)*4+Number(t.codec===s.codec&&t.bits===s.bits&&t.rate===s.rate)
    rows.value=related.slice().sort((a,b)=>score(b)-score(a));
    automatic=autoTrackTarget(s,rows.value,sameFile)
  })
  if(automatic&&source.value)await select(automatic.id)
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
function backToMaintenance(){
  if(busy.value||loading.value||props.sourceId)return
  source.value=null;target.value=null;rows.value=[];search.value='';searching.value=false;manualSearchOpen.value=false;choice.value='';metadataChoice.value='';metadataConflicts.value=[];error.value='';resetMergePlan()
}
async function merge(){
  if(busy.value||loading.value||!source.value||!target.value||(conflict.value&&!choice.value)||(metadataConflicts.value.length&&!metadataChoice.value)||mergeBlocked.value)return
  busy.value=true;error.value=''
  try{await api(endpoint(source.value.id),'POST',{target:target.value.id,offsets:[source.value.offset_ms,target.value.offset_ms],offset_choice:choice.value||null,metadata_preview:[source.value.saved_track_meta,target.value.saved_track_meta],metadata_choice:metadataChoice.value||null,signature:mergePlan.value?.signature,album_choice:albumChoice.value||null,album_metadata_choice:albumMetadataChoice.value||null,album_identifier_choices:albumIdentifierChoices.value})}
  catch(e){error.value=e.message;busy.value=false;return}
  const mergedId=source.value.id
  try{await l.refresh()}catch(e){l.fail(e)}
  l.notify('曲目记录已合并');busy.value=false
  if(props.sourceId)emit('close')
  else{backToMaintenance();albumPanel.value?.trackMerged(mergedId);await albumPanel.value?.refresh()}
}
onMounted(()=>props.sourceId?openSource(props.sourceId):null)
onBeforeUnmount(()=>{serial++;controller?.abort()})
</script>
<template>
  <UiDialog :model-value="true" :title="source||sourceId?'合并记录':'音乐库维护'" :dialog-class="source||sourceId?'track-merge-dialog merge-detail-dialog':tab==='cache'?'track-merge-dialog merge-cache-dialog':tab==='album'?'track-merge-dialog merge-album-dialog':'track-merge-dialog merge-index-dialog'" :busy="busy||subBusy||subDialogOpen" @update:model-value="emit('close')">
    <template v-if="!source&&!sourceId" #header-actions><button class="icon-btn" title="刷新" aria-label="刷新" :disabled="loading||subBusy||subDialogOpen" @click="refreshTab"><RefreshCw class="ic"/></button></template>
    <div class="merge-body">
      <template v-if="!sourceId">
        <UiTabs v-show="!source" class="maintenance-tabs" id-prefix="library-maintenance" label="音乐库维护" :items="tabs" :model-value="tab" :disabled="loading||busy||subBusy||subDialogOpen" @update:model-value="setTab"/>
        <AlbumMaintenance v-if="visited.includes('album')" v-show="tab==='album'&&!source" id="library-maintenance-panel-album" role="tabpanel" aria-labelledby="library-maintenance-tab-album" ref="albumPanel" @merge-track="openSource"/>
        <PeopleMaintenance v-if="visited.includes('person')" v-show="tab==='person'&&!source" id="library-maintenance-panel-person" role="tabpanel" aria-labelledby="library-maintenance-tab-person" ref="peoplePanel"/>
        <MediaCacheMaintenance v-if="visited.includes('cache')" v-show="tab==='cache'&&!source" id="library-maintenance-panel-cache" role="tabpanel" aria-labelledby="library-maintenance-tab-cache" ref="cachePanel"/>
      </template>
      <p v-if="sourceId&&!source&&loading" class="muted small" role="status">正在读取曲目…</p>
      <template v-if="source">
        <button v-if="!sourceId" class="btn merge-back" :disabled="busy||loading" @click="backToMaintenance"><ArrowLeft class="ic"/>返回专辑与曲目</button>
        <div class="merge-compare">
          <div v-for="(t,i) in [source,target]" :key="i" class="merge-card" :class="{'merge-target':i===1&&t}">
            <div class="merge-card-label"><span>{{i?'保留曲目':'失效曲目'}}</span><Check v-if="i&&t" class="ic"/></div>
            <template v-if="t">
              <div class="merge-identity"><Cover class="merge-cover" :cover="t.cover"/><div><strong>{{t.title}}</strong><small>{{t.artist}}</small><small>{{t.album}}</small></div></div>
              <dl><dt>音源 / 规格</dt><dd>{{t.source}} · {{quality(t)}}</dd><dt>时长 / 曲序</dt><dd>{{time(t.duration)}} · {{t.disc||1}}-{{t.track||0}}</dd><dt>音乐库</dt><dd>{{t.library_name}}</dd><dt class="merge-path-label">路径</dt><dd class="merge-path">{{t.rel}}</dd><dt>收藏 / 播放</dt><dd>{{t.favorite?'已收藏':'未收藏'}} · {{t.plays}} 次</dd><dt>歌单</dt><dd>{{t.playlists.map(p=>p.name).join('、')||'—'}}</dd><dt>歌词偏移</dt><dd>{{t.offset_ms==null?'—':t.offset_ms+' ms'}}</dd><template v-for="(label,key) in metadataLabels" :key="key"><template v-if="t.track_meta?.meta?.[key]"><dt>{{label}}</dt><dd>{{formatTrackValue(t.track_meta.meta[key])||'—'}}</dd></template></template></dl>
            </template>
            <div v-else class="merge-placeholder"><Music2 class="ic"/>选择下方的可用曲目</div>
          </div>
        </div>
        <div v-if="rows.length" class="merge-list"><button v-for="t in rows" :key="t.id" class="merge-row" :class="{selected:target?.id===t.id}" :aria-pressed="target?.id===t.id" :disabled="busy||loading" @click="select(t.id)"><Cover class="merge-art" :cover="t.cover"/><span class="merge-row-text"><strong>{{t.title}}</strong><small>{{t.artist}} · {{t.album}} · {{t.source}} · {{quality(t)}} · {{t.disc||1}}-{{t.track||0}}</small><small :title="t.rel">{{t.rel}}</small></span><Check v-if="target?.id===t.id" class="ic merge-check"/><ArrowRight v-else class="ic merge-arrow"/></button></div>
        <p v-else-if="!loading&&!error" class="empty-state">没有自动匹配候选</p>
        <details class="merge-manual-search" :open="manualSearchOpen" @toggle="manualSearchOpen=$event.target.open">
          <summary>手动搜索其他可用曲目</summary>
          <form class="merge-search" @submit.prevent="find()"><input v-model="search" class="field" placeholder="搜索其他可用曲目" aria-label="搜索其他可用曲目" :disabled="busy"><button class="btn" :disabled="loading||busy"><Search class="ic"/>搜索</button><button v-if="searching" type="button" class="btn" :disabled="busy||loading" @click="openSource(source.id)">同名版本</button></form>
          <UiPagination v-if="searching&&candidateTotal>limit" class="merge-pages" :page="candidatePage+1" :pages="Math.ceil(candidateTotal/limit)" :disabled="loading||busy" @change="find($event-1)"/>
        </details>
        <div v-if="conflict" class="merge-offset"><strong>选择保留的歌词偏移</strong><label><input v-model="choice" type="radio" value="source" :disabled="busy">失效曲目 · {{source.offset_ms}} ms</label><label><input v-model="choice" type="radio" value="target" :disabled="busy">保留曲目 · {{target.offset_ms}} ms</label></div>
        <div v-if="metadataConflicts.length" class="merge-offset"><strong>选择保留的冲突元数据</strong><label><input v-model="metadataChoice" type="radio" value="source" :disabled="busy">失效曲目 · {{conflictNames(source)}}</label><label><input v-model="metadataChoice" type="radio" value="target" :disabled="busy">保留曲目 · {{conflictNames(target)}}</label></div>
        <section v-if="albumPlan?.has_data" class="merge-album-plan">
          <strong>专辑资料 · {{source.album}} → {{target.album}}</strong>
          <p class="muted small">旧专辑有 {{Object.keys(albumPlan.source.meta).length}} 项元数据、{{Object.keys(albumPlan.source.identifiers||{}).length}} 个商品关联{{albumPlan.source.favorite?'及专辑收藏':''}}。</p>
          <p v-if="albumPlan.remaining" class="muted small">旧专辑还有 {{albumPlan.remaining}} 首曲目，保留原专辑资料。</p>
          <p v-if="albumPlan.has_hidden_conflict" class="error-text small">存在未启用字段的资料冲突，无法无损合并。</p>
          <template v-if="!albumPlan.remaining&&!albumPlan.has_hidden_conflict">
            <div class="merge-offset"><label v-if="albumPlan.can_remove!==false"><input v-model="albumChoice" type="radio" value="remove" :disabled="busy">移除旧专辑资料及收藏</label><label v-if="albumPlan.can_merge"><input v-model="albumChoice" type="radio" value="merge" :disabled="busy">确认同一专辑，合并资料及收藏</label></div>
            <div v-if="albumChoice==='merge'&&albumPlan.conflicts.length" class="merge-offset"><strong>选择保留的冲突专辑元数据</strong><label v-for="side in ['source','target']" :key="side"><input v-model="albumMetadataChoice" type="radio" :value="side" :disabled="busy">{{side==='source'?'旧专辑':'目标专辑'}} · {{albumPlan.conflicts.map(k=>albumLabels[k]+': '+albumValue(albumPlan[side],k)).join(' · ')}}</label></div>
            <div v-if="albumChoice==='merge'&&albumPlan.identifier_conflicts?.length" class="merge-identifier-conflicts"><strong>选择保留的冲突商品关联</strong><div v-for="provider in albumPlan.identifier_conflicts" :key="provider" class="merge-identifier-conflict"><strong>{{provider}}</strong><label><input v-model="albumIdentifierChoices[provider]" type="radio" value="source" :disabled="busy">旧专辑 · {{identifierValue(albumPlan.source.identifiers[provider])}}</label><label><input v-model="albumIdentifierChoices[provider]" type="radio" value="target" :disabled="busy">目标专辑 · {{identifierValue(albumPlan.target.identifiers[provider])}}</label></div></div>
          </template>
          <details><summary>专辑资料明细</summary><div v-for="side in ['source','target']" :key="side" class="merge-album-values"><strong>{{side==='source'?'旧专辑':'目标专辑'}}</strong><div v-for="(v,k) in albumPlan[side].meta" :key="k" class="small">{{albumLabels[k]||k}}：{{albumValue(albumPlan[side],k)}} · {{albumPlan[side].sources[k]}}</div><div v-for="(v,k) in albumPlan[side].identifiers" :key="'id-'+k" class="small">商品关联 · {{k}}：{{identifierValue(v)}}</div></div></details>
        </section>
      </template>
      <p v-if="loading" class="muted small" role="status">正在加载…</p><p v-if="error" class="error-text small" role="alert">{{error}}</p>
      <p v-if="target" class="muted small">将收藏、歌单、播放记录、歌词偏移及曲目元数据合并至目标曲目，移除失效记录。原文件重新入库时将作为独立曲目。</p>
    </div>
    <template #footer><template v-if="!source&&!sourceId&&tab==='person'"><button class="btn" :disabled="subBusy||peoplePanel?.loading||!peoplePanel?.canClean" @click="peoplePanel.preview(null)">一键清除</button><button class="btn" :disabled="subBusy||peoplePanel?.loading||!peoplePanel?.selectedCount" @click="peoplePanel.removeSelected()">移除所选</button></template><template v-if="!source&&!sourceId&&tab==='cache'"><button class="btn" :disabled="subBusy||cachePanel?.loading||!cachePanel?.canCleanSelected" @click="cachePanel.clean(false)">清理所选</button><button class="btn primary" :disabled="subBusy||cachePanel?.loading||!cachePanel?.canClean" @click="cachePanel.clean(true)">全部清理</button></template><button class="btn" :disabled="busy||subBusy||subDialogOpen" @click="emit('close')">{{source?'取消':'关闭'}}</button><button v-if="source" class="btn primary" :disabled="busy||loading||!target||(conflict&&!choice)||(metadataConflicts.length&&!metadataChoice)||mergeBlocked" @click="merge">{{busy?'合并中…':'合并记录'}}</button></template>
  </UiDialog>
</template>
<style scoped>
/* More specific than the shared dialog rules, independent of CSS load order. */
:global(.ui-dialog.track-merge-dialog){width:min(1080px,calc(100vw - 32px));max-height:calc(100dvh - 32px);overflow:hidden}
:global(.ui-dialog.merge-cache-dialog){width:min(720px,calc(100vw - 32px))}
:global(.ui-dialog.merge-album-dialog){width:min(900px,calc(100vw - 32px))}
:global(.ui-dialog.merge-index-dialog){height:min(880px,calc(100dvh - 48px))}
:global(.ui-dialog.track-merge-dialog .ui-dialog-inner){display:flex;flex-direction:column;max-height:calc(100dvh - 34px);min-height:0;gap:14px}
:global(.ui-dialog.merge-index-dialog .ui-dialog-inner){height:100%;max-height:100%}
:global(.ui-dialog.track-merge-dialog .ui-dialog-head),:global(.ui-dialog.track-merge-dialog .ui-dialog-footer){flex:none}
:global(.ui-dialog.track-merge-dialog .ui-dialog-content){display:flex;flex:1 1 auto;min-height:0;overflow:auto;scrollbar-width:thin;scrollbar-color:var(--line2) transparent}
.merge-body{display:flex;flex-direction:column;gap:12px;min-width:0;width:100%;min-height:0}.merge-body .merge-search{display:flex;gap:8px;align-items:center;flex:none}.merge-search .field{flex:1;min-width:0}.merge-search .btn{flex:none}.merge-list{display:flex;flex-direction:column;gap:2px;flex:none;min-height:0;max-height:min(320px,36dvh);overflow:auto;scrollbar-width:thin;scrollbar-color:var(--line2) transparent;border:1px solid var(--line);border-radius:9px;padding:4px}
:global(.merge-index-dialog .merge-list){flex:1 1 auto;max-height:none}
.merge-row{display:flex;gap:10px;align-items:center;text-align:left;padding:7px;border:1px solid transparent;border-radius:6px;background:none;color:var(--text);width:100%;min-width:0;cursor:pointer;flex:none}.merge-row:hover,.merge-row.selected{background:var(--surface2);border-color:var(--line2)}.merge-row.selected{border-color:var(--accent)}.merge-art{width:42px;height:42px;flex:none;border-radius:5px}.merge-row-text{flex:1;min-width:0;display:grid;gap:3px}.merge-row-text strong,.merge-row-text small{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.merge-row-text strong{font-size:13px}.merge-row-text small{font-size:11px;color:var(--muted)}.merge-arrow,.merge-check{flex:none;color:var(--muted);width:15px}.merge-check{color:var(--accent)}.merge-pages{display:flex;align-items:center;justify-content:flex-end;gap:12px;color:var(--muted);font-size:12px;flex:none}.merge-total{margin-right:auto}.merge-back{align-self:flex-start}.merge-compare{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;flex:none}.merge-card{border:1px solid var(--line);border-radius:10px;padding:12px;min-width:0;display:grid;align-content:start;gap:10px}.merge-card.merge-target{border-color:var(--accent)}.merge-card-label{display:flex;justify-content:space-between;align-items:center;font-size:12px;color:var(--muted)}.merge-target .merge-card-label{color:var(--accent)}.merge-card-label .ic{width:16px;height:16px}.merge-identity{display:flex;gap:10px;align-items:center;min-width:0}.merge-cover{width:58px;height:58px;flex:none;border-radius:6px}.merge-identity>div{display:grid;gap:4px;min-width:0;overflow-wrap:anywhere}.merge-identity strong{font-size:14px}.merge-identity small{color:var(--muted);font-size:12px}.merge-card dl{display:grid;grid-template-columns:auto minmax(0,1fr);gap:7px 12px;font-size:12px;margin:0}.merge-card dt{color:var(--muted)}.merge-card dd{margin:0;overflow-wrap:anywhere}.merge-card .merge-path-label,.merge-card .merge-path{grid-column:1/-1}.merge-path{font-size:11px;color:var(--muted);line-height:1.45}.merge-placeholder{display:grid;place-content:center;justify-items:center;gap:8px;color:var(--muted);font-size:12px;min-height:100px;height:100%}.merge-placeholder .ic{width:25px;height:25px}.merge-offset{display:flex;flex-wrap:wrap;align-items:center;gap:8px 14px;font-size:12px}.merge-offset label{display:flex;gap:5px;align-items:center}.merge-body p{margin:0}.merge-manual-search{flex:none;font-size:12px}.merge-manual-search summary{cursor:pointer;color:var(--muted)}.merge-manual-search .merge-search{margin-top:8px}@media(max-width:640px){.merge-compare{grid-template-columns:1fr}.merge-card{padding:10px}.merge-body .merge-search{flex-wrap:wrap}.merge-row .pill{font-size:10px}.merge-pages{gap:6px;flex-wrap:wrap}.merge-row{gap:7px;padding:6px}.merge-art{width:36px;height:36px}}
.maintenance-tabs{flex:none;border-bottom:1px solid var(--line)}.merge-album-plan{display:grid;gap:8px;border:1px solid var(--line);border-radius:9px;padding:10px;overflow-wrap:anywhere}.merge-album-values{display:grid;gap:4px;padding:6px 0}
.merge-identifier-conflicts{display:grid;gap:8px;font-size:12px}.merge-identifier-conflict{display:grid;gap:6px;border:1px solid var(--line);border-radius:8px;padding:8px}.merge-identifier-conflict label{display:flex;gap:6px;align-items:flex-start;overflow-wrap:anywhere}
</style>
